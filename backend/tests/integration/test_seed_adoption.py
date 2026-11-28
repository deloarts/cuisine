"""Seed adoption: a seed key that finds a row of its name takes that row
instead of inserting its own, writes its key on it and promotes a draft
into the seed's entry, for ingredients, equipment and the resources alike."""

from dataclasses import replace
from datetime import timedelta
from typing import Any

import httpx
import pytest

from src.bootstrap import cookbook_seed
from src.bootstrap import reference_router
from src.bootstrap.cookbook_seed import ensure_reference_data
from src.bootstrap.reference_data import ReferenceData
from src.bootstrap.reference_data import load_reference_data
from src.bootstrap.seed_merge import seed_fields
from src.cookbook.adapters.outbound.persistence.models.resource_models import SeededKeyModel
from src.cookbook.adapters.outbound.persistence.repositories.ingredient_repository import (
    SqlAlchemyIngredientRepository,
)
from src.cookbook.domain.entities.ingredient import Ingredient
from src.cookbook.domain.value_objects.enums import IngredientStatus
from src.platform.adapters.outbound.persistence.session import SessionLocal
from src.shared_kernel.domain.services.clock import now_utc
from tests.integration.conftest import CSRF
from tests.integration.conftest import LoginSystem
from tests.integration.conftest import MakeUser
from tests.integration.cookbook_helpers import WEB
from tests.integration.cookbook_helpers import make_ingredient
from tests.integration.test_mcp import call
from tests.integration.test_nutrients_and_seasons import agent_token


def _use(monkeypatch: pytest.MonkeyPatch, data: ReferenceData) -> None:
    monkeypatch.setattr(cookbook_seed, "load_reference_data", lambda: data)
    monkeypatch.setattr(reference_router, "load_reference_data", lambda: data)


def _base() -> ReferenceData:
    """The real units, categories and tags with celeriac as the only
    ingredient, the potato family whose German name is a potato's name too
    and no equipment, to keep the tests fast."""
    data = load_reference_data()
    return replace(
        data,
        families=[f for f in data.families if f.key == "potatoes"],
        equipment=[],
        ingredients=[replace(data.ingredient("celeriac"), family=None)],
    )


def _with_potato(data: ReferenceData) -> ReferenceData:
    potato = load_reference_data().ingredient("potato")
    return replace(data, ingredients=[*data.ingredients, potato])


async def _seeded_ingredient(key: str) -> Ingredient | None:
    async with SessionLocal() as db:
        return (await SqlAlchemyIngredientRepository(db).by_seed_keys([key])).get(key)


async def _agent_draft(
    admin: httpx.AsyncClient, make_user: MakeUser, login_system: LoginSystem, step: dict[str, Any]
) -> Any:
    """Creates a recipe draft through the agent tools, which signs the
    client in as the agent's owner, then signs the administrator back in."""
    token = await agent_token(make_user, admin)
    result = await call(
        admin,
        token,
        "create_recipe_draft",
        {"original_locale": "de-AT", "title": "Gröstl", "steps": [{"text": "Braten.", **step}]},
    )
    assert result["isError"] is False, result
    await login_system(admin)
    return result["structuredContent"]


async def test_an_agent_draft_becomes_the_base_ingredient(
    admin: httpx.AsyncClient,
    make_user: MakeUser,
    login_system: LoginSystem,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = _base()
    _use(monkeypatch, data)
    await ensure_reference_data()
    created = await _agent_draft(
        admin,
        make_user,
        login_system,
        {"ingredients": [{"name": "Erdäpfel", "amount": 500, "unit": "g"}]},
    )
    draft = created["created_ingredients"][0]
    before = (await admin.get(f"{WEB}/ingredients/{draft['id']}")).json()
    assert before["status"] == "draft" and before["owner"] is not None

    _use(monkeypatch, _with_potato(data))
    assert await ensure_reference_data() is True

    after = (await admin.get(f"{WEB}/ingredients/{draft['id']}")).json()
    assert after["status"] == "active"
    assert after["owner"] is None
    assert after["translations"]["en-GB"]["name"] == "potato"
    assert after["translations"]["de-AT"]["name"] == "Erdapfel"
    assert after["nutrition_source"] == "usda"
    assert after["season_months"] == [1, 2, 3, 6, 7, 8, 9, 10, 11, 12]
    # The name the agent used is the seed's plural and stays findable.
    assert after["translations"]["de-AT"]["plural_name"] == "Erdäpfel"
    assert after["aliases"]["de-AT"] == ["Kartoffel", "Kartoffeln"]
    seeded = await _seeded_ingredient("potato")
    assert seeded is not None and str(seeded.public_id) == draft["id"]
    found = (await admin.get(f"{WEB}/ingredients", params={"search": "Erdäpfel"})).json()
    assert [i["id"] for i in found["items"]] == [draft["id"]]
    impact = (await admin.get(f"{WEB}/ingredients/{draft['id']}/deletion-impact")).json()
    assert impact["seeded"] is True
    # The agent's recipe still uses the same row.
    assert impact["recipe_count"] == 1

    assert (await admin.delete(f"{WEB}/ingredients/{draft['id']}", headers=CSRF)).status_code == 409
    assert (await admin.get(f"{WEB}/admin/reference-updates")).json() == []
    assert await ensure_reference_data() is False


async def test_an_agent_draft_becomes_the_base_equipment_item(
    admin: httpx.AsyncClient,
    make_user: MakeUser,
    login_system: LoginSystem,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = _base()
    _use(monkeypatch, data)
    await ensure_reference_data()
    created = await _agent_draft(
        admin, make_user, login_system, {"equipment": [{"name": "Schneerute"}]}
    )
    draft = created["created_equipment"][0]

    whisk = next(e for e in load_reference_data().equipment if e.key == "whisk")
    _use(monkeypatch, replace(data, equipment=[whisk]))
    assert await ensure_reference_data() is True

    items = (await admin.get(f"{WEB}/equipment", params={"locale": "de-AT"})).json()
    assert [i["id"] for i in items] == [draft["id"]]
    item = items[0]
    assert item["status"] == "active" and item["seeded"] is True
    assert item["name"] == "Schneebesen"
    assert {"Schneerute", "Rührbesen"} <= set(item["aliases"]["de-AT"])
    assert (await admin.get(f"{WEB}/equipment", params={"status": "draft"})).json() == []
    assert (await admin.delete(f"{WEB}/equipment/{draft['id']}", headers=CSRF)).status_code == 409


async def test_resources_of_a_seed_name_take_its_key_and_its_updates(
    admin: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    full = _base()
    tag = next(t for t in full.tags if t.key == "breakfast")
    unit = next(u for u in full.units if u.key == "knife_tip")
    category = next(c for c in full.categories if c.key == "vegetables")
    _use(
        monkeypatch,
        replace(
            full,
            tags=[t for t in full.tags if t is not tag],
            units=[u for u in full.units if u is not unit],
            categories=[c for c in full.categories if c is not category],
        ),
    )
    await ensure_reference_data()
    made_tag = await admin.post(
        f"{WEB}/tags",
        headers=CSRF,
        json={
            "kind": tag.kind,
            "color": "#000000",
            "translations": {loc: {"name": n} for loc, n in tag.names.items()},
        },
    )
    assert made_tag.status_code == 201, made_tag.text
    made_unit = await admin.post(
        f"{WEB}/units",
        headers=CSRF,
        json={
            "code": unit.key,
            "kind": unit.kind,
            "translations": {loc: {"name": n[0]} for loc, n in unit.names.items()},
        },
    )
    assert made_unit.status_code == 201, made_unit.text
    made_category = await admin.post(
        f"{WEB}/ingredient-categories",
        headers=CSRF,
        json={"translations": {loc: {"name": n} for loc, n in category.names.items()}},
    )
    assert made_category.status_code == 201, made_category.text

    _use(monkeypatch, _with_potato(full))
    assert await ensure_reference_data() is True

    tags = (await admin.get(f"{WEB}/tags", params={"locale": "en-GB"})).json()
    breakfast = [t for t in tags if t["name"] == tag.names["en-GB"]]
    assert [t["id"] for t in breakfast] == [made_tag.json()["id"]]
    assert breakfast[0]["seeded"] is True
    units = (await admin.get(f"{WEB}/units")).json()
    knife_tip = [u for u in units if u["code"] == unit.key]
    assert [u["id"] for u in knife_tip] == [made_unit.json()["id"]] and knife_tip[0]["seeded"]
    deleted = await admin.delete(f"{WEB}/units/{made_unit.json()['id']}", headers=CSRF)
    assert deleted.status_code == 409
    categories = (await admin.get(f"{WEB}/ingredient-categories")).json()
    vegetables = next(c for c in categories if c["id"] == made_category.json()["id"])
    assert vegetables["seeded"] is True
    potato = await _seeded_ingredient("potato")
    assert potato is not None
    row = (await admin.get(f"{WEB}/ingredients/{potato.public_id}")).json()
    assert row["category"]["id"] == made_category.json()["id"]

    # The adopted tag now follows the seed where nobody edited it, and an
    # edited field waits for an administrator.
    renamed = replace(tag, names={**tag.names, "de-AT": "Zmorgen"}, color="#112233")
    _use(
        monkeypatch,
        replace(_with_potato(full), tags=[renamed if t is tag else t for t in full.tags]),
    )
    assert await ensure_reference_data() is True
    german = (await admin.get(f"{WEB}/tags", params={"locale": "de-AT"})).json()
    assert next(t for t in german if t["id"] == made_tag.json()["id"])["name"] == "Zmorgen"
    updates = (await admin.get(f"{WEB}/admin/reference-updates")).json()
    assert [(u["kind"], u["key"], u["field"], u["current"]) for u in updates] == [
        ("tag", "breakfast", "color", "#000000")
    ]


async def test_an_archived_ingredient_takes_the_key_and_stays_archived(
    admin: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _base()
    _use(monkeypatch, data)
    await ensure_reference_data()
    made = await make_ingredient(admin, "Erdapfel", english="potato")
    async with SessionLocal() as db:
        repo = SqlAlchemyIngredientRepository(db)
        row = await repo.get_by_public_id(made["id"])
        assert row is not None
        row.status = IngredientStatus.ARCHIVED
        await repo.save(row)
        await db.commit()

    _use(monkeypatch, _with_potato(data))
    await ensure_reference_data()

    seeded = await _seeded_ingredient("potato")
    assert seeded is not None and str(seeded.public_id) == made["id"]
    assert seeded.status is IngredientStatus.ARCHIVED
    found = (await admin.get(f"{WEB}/ingredients", params={"search": "Erdapfel"})).json()
    assert found["items"] == []


async def _remember_potato(at_offset: timedelta) -> None:
    potato = load_reference_data().ingredient("potato")
    async with SessionLocal() as db:
        db.add(
            SeededKeyModel(
                kind="ingredient",
                key="potato",
                seeded_at=now_utc() + at_offset,
                base=seed_fields("ingredient", potato),
            )
        )
        await db.commit()


async def test_a_row_adopted_before_keys_were_written_takes_its_key_back(
    admin: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _base()
    _use(monkeypatch, data)
    await ensure_reference_data()
    made = await make_ingredient(admin, "Erdapfel", english="potato")
    # The seed remembered the key when it adopted the row, without writing it.
    await _remember_potato(timedelta(minutes=1))

    _use(monkeypatch, _with_potato(data))
    assert await ensure_reference_data() is True

    seeded = await _seeded_ingredient("potato")
    assert seeded is not None and str(seeded.public_id) == made["id"]
    assert seeded.status is IngredientStatus.ACTIVE


async def test_a_row_created_after_the_key_was_remembered_stays_unseeded(
    admin: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _base()
    _use(monkeypatch, data)
    await ensure_reference_data()
    # The seeded potato was deleted long ago; someone made their own since.
    await _remember_potato(timedelta(days=-30))
    made = await make_ingredient(admin, "Erdapfel", english="potato")

    _use(monkeypatch, _with_potato(data))
    assert await ensure_reference_data() is False

    assert await _seeded_ingredient("potato") is None
    found = (await admin.get(f"{WEB}/ingredients", params={"search": "Erdapfel"})).json()
    assert [i["id"] for i in found["items"]] == [made["id"]]


async def test_a_name_another_key_holds_inserts_nothing(
    admin: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _base()
    _use(monkeypatch, data)
    await ensure_reference_data()
    celeriac = data.ingredient("celeriac")
    twin = replace(celeriac, key="celery_root")
    _use(monkeypatch, replace(data, ingredients=[*data.ingredients, twin]))
    await ensure_reference_data()

    assert await _seeded_ingredient("celery_root") is None
    found = (await admin.get(f"{WEB}/ingredients")).json()
    assert found["total"] == 1
