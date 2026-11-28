"""
First-start seeding of the cookbook's reference data: the units, ingredient
categories, tags, base ingredients with their families and the equipment in
src/bootstrap/data/
(reference_data.py), in both content languages.

One rule for every kind, on every start: a key is inserted once, and never
again. Each inserted key is remembered in `seeded_keys` with the values the
seed wrote (its merge base), so a row an administrator deleted stays
deleted. Existing rows take later seed updates field by field where nobody
edited the field (`seed_merge.py`); edited fields keep the edit and are
listed for an administrator to accept. Everything happens in one transaction.

A new key that finds a row without a seed key holding one of its names (a
unit with the key as its code, any other kind by a name, plural or alias,
compared as `names.name_key` does) adopts that row instead of inserting its
own: the key is written on the row and remembered with the seed's values as
base, so the row is seeded from then on and nothing it holds changes
silently. An active row is preferred to a draft and a draft to an archived
row. An adopted draft, which an agent or an import created and nobody
reviewed, is promoted to the seed's entry (`SeedMerge.promote`); an archived
ingredient stays archived. Rows adopted before adoption wrote the key take it
back: a remembered key that no row carries adopts a matching row created
before the key was remembered, while one created later stays unseeded.

An inserted row gets the deterministic public id of its kind and key
(`seed_ids.seeded_public_id`), the same on every instance. An adopted row,
and a row seeded before ids were deterministic, keeps the public id it has:
recipe mentions, revision snapshots and variations name catalogue entries by
public id, so rewriting one would break them. Matching across instances
therefore goes by seed key first, never by public id alone.
"""

from collections.abc import Callable
from collections.abc import Iterable
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.bootstrap.reference_data import CategoryData
from src.bootstrap.reference_data import EquipmentData
from src.bootstrap.reference_data import FamilyData
from src.bootstrap.reference_data import IngredientData
from src.bootstrap.reference_data import ReferenceData
from src.bootstrap.reference_data import TagData
from src.bootstrap.reference_data import load_reference_data
from src.bootstrap.seed_merge import INGREDIENT_LOCALE
from src.bootstrap.seed_merge import SeedMerge
from src.bootstrap.seed_merge import nutrition_source_of
from src.bootstrap.seed_merge import seed_fields
from src.cookbook.adapters.outbound.persistence.models.resource_models import SeededKeyModel
from src.cookbook.adapters.outbound.persistence.repositories.equipment_repository import (
    SqlAlchemyEquipmentRepository,
)
from src.cookbook.adapters.outbound.persistence.repositories.ingredient_repository import (
    SqlAlchemyIngredientRepository,
)
from src.cookbook.adapters.outbound.persistence.repositories.resource_repositories import (
    SqlAlchemyIngredientCategoryRepository,
)
from src.cookbook.adapters.outbound.persistence.repositories.resource_repositories import (
    SqlAlchemyIngredientFamilyRepository,
)
from src.cookbook.adapters.outbound.persistence.repositories.resource_repositories import (
    SqlAlchemyTagRepository,
)
from src.cookbook.adapters.outbound.persistence.repositories.resource_repositories import (
    SqlAlchemyUnitRepository,
)
from src.cookbook.domain.entities.equipment import Equipment
from src.cookbook.domain.entities.ingredient import Ingredient
from src.cookbook.domain.entities.ingredient import UnitConversion
from src.cookbook.domain.entities.resources import IngredientCategory
from src.cookbook.domain.entities.resources import IngredientFamily
from src.cookbook.domain.entities.resources import Tag
from src.cookbook.domain.entities.resources import Unit
from src.cookbook.domain.services.names import name_key
from src.cookbook.domain.services.seed_ids import seeded_public_id
from src.cookbook.domain.value_objects.enums import Allergen
from src.cookbook.domain.value_objects.enums import DietMarker
from src.cookbook.domain.value_objects.enums import EquipmentKind
from src.cookbook.domain.value_objects.enums import IngredientStatus
from src.cookbook.domain.value_objects.enums import TagKind
from src.cookbook.domain.value_objects.enums import UnitKind
from src.cookbook.domain.value_objects.nutrients import EXTENDED_KEYS
from src.cookbook.domain.value_objects.nutrition import NUTRIENTS
from src.cookbook.domain.value_objects.nutrition import Nutrition
from src.cookbook.domain.value_objects.texts import IngredientText
from src.cookbook.domain.value_objects.texts import NameText
from src.cookbook.domain.value_objects.texts import UnitText
from src.cookbook.ports.outbound.repositories.equipment_repository import EquipmentQuery
from src.platform.adapters.outbound.persistence.session import SessionLocal
from src.platform.adapters.outbound.persistence.unit_of_work import SqlAlchemyUnitOfWork
from src.platform.infrastructure.logging.logger import log
from src.platform.ports.outbound.unit_of_work import ConstraintViolationError
from src.shared_kernel.domain.services.clock import now_utc

UNIT, CATEGORY, TAG, FAMILY, INGREDIENT = "unit", "category", "tag", "family", "ingredient"
EQUIPMENT = "equipment"
# Adopting prefers an active row, then a draft, then an archived one.
_RANK = {"active": 0, "draft": 1, "archived": 2}


def _keys(texts: Iterable[str | None]) -> set[str]:
    return {name_key(t) for t in texts if t and t.strip()}


def _row_keys(row: Any) -> set[str]:
    """The name keys of a row's names, plurals and aliases."""
    texts: list[str | None] = []
    for text in row.translations.values():
        texts.extend((text.name, getattr(text, "plural_name", None)))
    for aliases in getattr(row, "aliases", {}).values():
        texts.extend(aliases)
    return _keys(texts)


def _status(row: Any) -> str | None:
    status = getattr(row, "status", None)
    return str(status.value) if status is not None else None


def _preference(row: Any) -> tuple[int, datetime, int]:
    return (_RANK.get(_status(row) or "active", 0), row.created, row.id or 0)


def _ingredient_keys(data: IngredientData) -> set[str]:
    names = [n for pair in data.names.values() for n in pair]
    return _keys([*names, *(a for aliases in data.aliases.values() for a in aliases)])


def _equipment_keys(data: EquipmentData) -> set[str]:
    aliases = (a for names in data.aliases.values() for a in names)
    return _keys([*data.names.values(), *aliases])


def _named_keys(data: CategoryData | FamilyData | TagData) -> set[str]:
    return _keys(data.names.values())


class _Seeder:
    def __init__(self, db: AsyncSession, data: ReferenceData) -> None:
        self._db = db
        self._data = data
        self._units = SqlAlchemyUnitRepository(db)
        self._categories = SqlAlchemyIngredientCategoryRepository(db)
        self._tags = SqlAlchemyTagRepository(db)
        self._families = SqlAlchemyIngredientFamilyRepository(db)
        self._ingredients = SqlAlchemyIngredientRepository(db)
        self._equipment = SqlAlchemyEquipmentRepository(db)
        # When each remembered key was first seeded or adopted.
        self._seeded: dict[tuple[str, str], datetime] = {}
        # Adopted drafts, promoted once every kind is seeded.
        self.drafts: list[tuple[str, str]] = []
        self.added = 0
        self.adopted = 0

    async def load_seeded(self) -> None:
        rows = await self._db.execute(
            select(SeededKeyModel.kind, SeededKeyModel.key, SeededKeyModel.seeded_at)
        )
        self._seeded = {(kind, key): at for kind, key, at in rows.all()}

    def _remember(self, kind: str, key: str, data: Any) -> None:
        """Remembers the key with the seed's values as the merge base, also
        for an adopted row, so nothing it holds changes silently."""
        now = now_utc()
        self._db.add(
            SeededKeyModel(kind=kind, key=key, seeded_at=now, base=seed_fields(kind, data))
        )
        self._seeded[(kind, key)] = now

    def _due(self, kind: str, key: str) -> bool:
        return (kind, key) not in self._seeded

    def _repo(self, kind: str) -> Any:
        return {
            UNIT: self._units,
            CATEGORY: self._categories,
            TAG: self._tags,
            FAMILY: self._families,
            INGREDIENT: self._ingredients,
            EQUIPMENT: self._equipment,
        }[kind]

    async def _sort_out(
        self,
        kind: str,
        entries: Sequence[Any],
        present: set[str],
        unseeded: Sequence[Any],
        row_keys: Callable[[Any], set[str]],
        data_keys: Callable[[Any], set[str]],
        taken: set[str],
    ) -> tuple[list[Any], dict[str, int]]:
        """Adopts a row for every entry it can and returns the entries to
        insert and the ids of the adopted rows by key.

        A key never seeded adopts the preferred row without a seed key that
        shares one of its names. A remembered key that no row carries takes
        back the row it adopted before adoption wrote the key, one created
        before the key was remembered; otherwise its row was deleted and
        stays deleted. A key whose names only rows of other keys hold is
        remembered without a row. Adopted drafts are promoted afterwards."""
        pool = list(unseeded)
        insert: list[Any] = []
        adopted: dict[str, int] = {}
        for data in entries:
            key = data.key
            due = self._due(kind, key)
            if key in present:
                if due:
                    self._remember(kind, key, data)
                continue
            wanted = data_keys(data)
            since = None if due else self._seeded[(kind, key)]
            matches = [
                r for r in pool if row_keys(r) & wanted and (since is None or r.created <= since)
            ]
            row = min(matches, key=_preference, default=None)
            if row is not None:
                pool.remove(row)
                await self._repo(kind).adopt_seed_key(row.id, key)
                adopted[key] = row.id
                self.adopted += 1
                if due:
                    self._remember(kind, key, data)
                if _status(row) == "draft":
                    self.drafts.append((kind, key))
            elif due and wanted & taken:
                log.warning("The seed %s %s names an entry another key holds.", kind, key)
                self._remember(kind, key, data)
            elif due:
                insert.append(data)
        return insert, adopted

    async def units(self) -> dict[str, int]:
        existing = await self._units.list_all()
        insert, adopted = await self._sort_out(
            UNIT,
            self._data.units,
            {u.seed_key for u in existing if u.seed_key},
            [u for u in existing if not u.seed_key],
            lambda u: {u.code},
            lambda d: {d.key},
            {u.code for u in existing},
        )
        by_key = {u.seed_key: u.id for u in existing if u.seed_key} | adopted
        by_code = {u.code: u.id for u in existing}
        order = {d.key: i for i, d in enumerate(self._data.units)}
        for data in insert:
            unit = await self._units.save(
                Unit(
                    public_id=seeded_public_id(UNIT, data.key),
                    code=data.key,
                    kind=UnitKind(data.kind),
                    to_base=data.to_base,
                    created=now_utc(),
                    sort_order=order[data.key],
                    translations={locale: UnitText(*n) for locale, n in data.names.items()},
                    seed_key=data.key,
                )
            )
            by_key[data.key] = unit.id
            self._remember(UNIT, data.key, data)
            self.added += 1
        return {**by_code, **by_key}

    async def categories(self) -> dict[str, int]:
        existing = await self._categories.list_all()
        insert, adopted = await self._sort_out(
            CATEGORY,
            self._data.categories,
            {c.seed_key for c in existing if c.seed_key},
            [c for c in existing if not c.seed_key],
            _row_keys,
            _named_keys,
            set().union(*(_row_keys(c) for c in existing)),
        )
        resolved = {c.seed_key: c.id for c in existing if c.seed_key} | adopted
        # A key whose row is gone still names a category of the same name.
        for data in self._data.categories:
            match = next((c for c in existing if _row_keys(c) & _named_keys(data)), None)
            if data.key not in resolved and match is not None:
                resolved[data.key] = match.id
        order = {d.key: i for i, d in enumerate(self._data.categories)}
        for data in insert:
            category = await self._categories.save(
                IngredientCategory(
                    public_id=seeded_public_id(CATEGORY, data.key),
                    created=now_utc(),
                    sort_order=order[data.key],
                    translations={locale: NameText(n) for locale, n in data.names.items()},
                    seed_key=data.key,
                )
            )
            resolved[data.key] = category.id
            self._remember(CATEGORY, data.key, data)
            self.added += 1
        return resolved

    async def tags(self) -> None:
        existing = await self._tags.list_all()
        insert, _ = await self._sort_out(
            TAG,
            self._data.tags,
            {t.seed_key for t in existing if t.seed_key},
            [t for t in existing if not t.seed_key],
            _row_keys,
            _named_keys,
            set().union(*(_row_keys(t) for t in existing)),
        )
        for data in insert:
            await self._tags.save(
                Tag(
                    public_id=seeded_public_id(TAG, data.key),
                    kind=TagKind(data.kind),
                    created=now_utc(),
                    color=data.color,
                    translations={locale: NameText(n) for locale, n in data.names.items()},
                    seed_key=data.key,
                )
            )
            self._remember(TAG, data.key, data)
            self.added += 1

    async def equipment(self) -> None:
        existing = await self._equipment.find(EquipmentQuery())
        insert, _ = await self._sort_out(
            EQUIPMENT,
            self._data.equipment,
            {e.seed_key for e in existing if e.seed_key},
            [e for e in existing if not e.seed_key],
            _row_keys,
            _equipment_keys,
            set().union(*(_row_keys(e) for e in existing)),
        )
        for data in insert:
            now = now_utc()
            await self._equipment.save(
                Equipment(
                    public_id=seeded_public_id(EQUIPMENT, data.key),
                    kind=EquipmentKind(data.kind),
                    created=now,
                    changed=now,
                    translations={locale: NameText(n) for locale, n in data.names.items()},
                    aliases={locale: list(n) for locale, n in data.aliases.items()},
                    icon=data.icon,
                    basic=data.basic,
                    seed_key=data.key,
                )
            )
            self._remember(EQUIPMENT, data.key, data)
            self.added += 1

    async def families(self) -> dict[str, int]:
        existing = await self._families.list_all()
        insert, adopted = await self._sort_out(
            FAMILY,
            self._data.families,
            {f.seed_key for f in existing if f.seed_key},
            [f for f in existing if not f.seed_key],
            _row_keys,
            _named_keys,
            set().union(*(_row_keys(f) for f in existing)),
        )
        resolved = {f.seed_key: f.id for f in existing if f.seed_key} | adopted
        # A key whose row is gone still names a family of the same name.
        for data in self._data.families:
            match = next((f for f in existing if _row_keys(f) & _named_keys(data)), None)
            if data.key not in resolved and match is not None:
                resolved[data.key] = match.id
        for data in insert:
            family = await self._families.save(
                IngredientFamily(
                    public_id=seeded_public_id(FAMILY, data.key),
                    created=now_utc(),
                    translations={locale: NameText(n) for locale, n in data.names.items()},
                    seed_key=data.key,
                )
            )
            resolved[data.key] = family.id
            self._remember(FAMILY, data.key, data)
            self.added += 1
        return resolved

    async def ingredients(
        self, units: dict[str, int], categories: dict[str, int], families: dict[str, int]
    ) -> None:
        existing = await self._ingredients.find_seeded_or_named()
        entries = [
            i
            for i in self._data.ingredients
            if self._due(INGREDIENT, i.key) or i.key not in existing.keys
        ]
        if not entries:
            return
        insert, _ = await self._sort_out(
            INGREDIENT,
            entries,
            existing.keys,
            await self._ingredients.unseeded(),
            _row_keys,
            _ingredient_keys,
            existing.names,
        )
        allergens = {a.value for a in Allergen}
        markers = {m.value for m in DietMarker}
        now = now_utc()
        for data in insert:
            await self._ingredients.save(
                Ingredient(
                    public_id=seeded_public_id(INGREDIENT, data.key),
                    owner_id=None,
                    original_locale=INGREDIENT_LOCALE,
                    created=now,
                    changed=now,
                    translations={
                        locale: IngredientText(name=n[0], plural_name=n[1])
                        for locale, n in data.names.items()
                    },
                    category_id=categories.get(data.category),
                    family_id=families.get(data.family) if data.family else None,
                    # An alias someone already uses elsewhere stays theirs.
                    aliases={
                        locale: [a for a in names if name_key(a) not in existing.names]
                        for locale, names in data.aliases.items()
                    },
                    nutrition=Nutrition(**{n: data.nutrition.get(n) for n in NUTRIENTS}),
                    extended_nutrition={
                        k: v for k, v in data.extended_nutrition.items() if k in EXTENDED_KEYS
                    },
                    season_months=list(data.season_months),
                    density_g_per_ml=data.density_g_per_ml,
                    conversions=[
                        UnitConversion(units[unit], grams)
                        for unit, grams in data.conversions.items()
                        if unit in units
                    ],
                    allergens=[Allergen(a) for a in data.allergens if a in allergens],
                    diet_markers=[DietMarker(m) for m in data.diet_markers if m in markers],
                    status=IngredientStatus.ACTIVE,
                    nutrition_source=nutrition_source_of(data),
                    usda_fdc_id=data.usda_fdc_id,
                    seed_key=data.key,
                )
            )
            self._remember(INGREDIENT, data.key, data)
            self.added += 1


async def ensure_reference_data(*, ingredients: bool = True, equipment: bool | None = None) -> bool:
    """Adds the reference rows whose keys were never seeded. Returns whether
    it added anything. `ingredients=False` leaves out the base ingredients
    and their families, and unless `equipment` says otherwise the equipment
    too, which the test suite uses to keep its catalogue small."""
    data = load_reference_data()
    async with SessionLocal() as db:
        seeder = _Seeder(db, data)
        await seeder.load_seeded()
        units = await seeder.units()
        categories = await seeder.categories()
        await seeder.tags()
        if ingredients:
            # Families come with the base ingredients they group.
            families = await seeder.families()
            await seeder.ingredients(units, categories, families)
        if ingredients if equipment is None else equipment:
            await seeder.equipment()
        await db.flush()
        merge = SeedMerge(db, data)
        for kind, key in seeder.drafts:
            await merge.promote(kind, key)
        updated = await merge.merge()
        try:
            await SqlAlchemyUnitOfWork(db).commit()
        except ConstraintViolationError:
            # Another worker seeded at the same moment.
            return False
    if seeder.added:
        log.info("Seeded %s reference rows.", seeder.added)
    if seeder.adopted:
        log.info("Adopted %s existing rows as reference rows.", seeder.adopted)
    if updated:
        log.info("Applied %s reference data updates.", updated)
    return seeder.added > 0 or seeder.adopted > 0 or updated > 0


async def ensure_cookbook_resources() -> bool:
    """The startup seed: every kind of reference data."""
    return await ensure_reference_data()
