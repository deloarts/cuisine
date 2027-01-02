"""How many batches of a sub-recipe a line needs: by yield across units of
one kind, by servings without a weight or volume, and one batch for a weight
or volume the yield cannot measure. The needs, the nutrition and the shopping
lines all follow it."""

import pytest

from src.cookbook.domain.entities.recipe import StepIngredient
from src.cookbook.domain.entities.resources import Unit
from src.cookbook.domain.services.recipe_derivation import derive
from src.cookbook.domain.services.recipe_derivation import shopping_lines
from src.cookbook.domain.services.sub_recipes import sub_recipe_factor
from src.cookbook.domain.value_objects.enums import UnitKind
from tests.unit.test_declared_ingredients import FLOUR
from tests.unit.test_declared_ingredients import INGREDIENTS
from tests.unit.test_declared_ingredients import KG
from tests.unit.test_declared_ingredients import ML
from tests.unit.test_declared_ingredients import NOW
from tests.unit.test_declared_ingredients import PIECE
from tests.unit.test_declared_ingredients import UNITS
from tests.unit.test_declared_ingredients import G
from tests.unit.test_declared_ingredients import _line
from tests.unit.test_declared_ingredients import _recipe

PINCH = Unit(id=6, code="pinch", kind=UnitKind.OTHER, to_base=None, created=NOW)
ALL_UNITS = {**UNITS, PINCH.id: PINCH}


@pytest.mark.parametrize(
    ("amount", "unit", "yield_amount", "yield_unit", "batches"),
    [
        (400, G, None, None, 1.0),
        (400, ML, None, None, 1.0),
        (400, G, 800, G, 0.5),
        (400, G, 0.8, KG, 0.5),
        (1.6, KG, 800, G, 2.0),
        (400, G, 500, ML, 1.0),
        (2, None, None, None, 0.5),
        (2, None, 800, G, 0.5),
        (2, PIECE, None, None, 0.5),
        (2, PINCH, None, None, 0.5),
        (3, PIECE, 12, PIECE, 0.25),
        (None, G, 800, G, 1.0),
    ],
)
def test_batches_of_a_line(
    amount: float | None,
    unit: Unit | None,
    yield_amount: float | None,
    yield_unit: Unit | None,
    batches: float,
) -> None:
    dough = _recipe([_line(FLOUR, 400, G)], id_=2, servings=4)
    dough.yield_amount = yield_amount
    dough.yield_unit_id = yield_unit.id if yield_unit else None
    line = StepIngredient(sub_recipe_id=dough.id, amount=amount, unit_id=unit.id if unit else None)
    assert sub_recipe_factor(line, dough, ALL_UNITS) == pytest.approx(batches)


def test_a_weight_without_a_yield_needs_one_batch_everywhere() -> None:
    dough = _recipe([_line(FLOUR, 400, G)], id_=2, servings=4)
    tree = {dough.id: dough}
    filled = _recipe(
        [StepIngredient(sub_recipe_id=dough.id, amount=400, unit_id=G.id)],
        declared=[StepIngredient(sub_recipe_id=dough.id, amount=4)],
        servings=4,
    )
    derived = derive(filled, INGREDIENTS, UNITS, recipes=tree)
    assert [n.batches for n in derived.needs] == [1.0]
    assert derived.nutrition_total.kcal == pytest.approx(1400)
    bought = shopping_lines(filled, INGREDIENTS, UNITS, tree, 1.0)
    assert [(line.amount, line.unit_id, path) for line, path in bought] == [(400, G.id, (2,))]


def test_steps_in_units_of_one_kind_add_up_to_one_need() -> None:
    dough = _recipe([_line(FLOUR, 400, G)], id_=2, servings=4)
    steps = [
        [StepIngredient(sub_recipe_id=dough.id, amount=300, unit_id=G.id)],
        [StepIngredient(sub_recipe_id=dough.id, amount=0.1, unit_id=KG.id)],
    ]
    without = derive(_recipe(*steps), INGREDIENTS, UNITS, recipes={dough.id: dough})
    assert [(n.amount, n.unit_id, n.batches) for n in without.needs] == [(400, G.id, 1.0)]
    dough.yield_amount, dough.yield_unit_id = 800, G.id
    measured = derive(_recipe(*steps), INGREDIENTS, UNITS, recipes={dough.id: dough})
    assert [(n.amount, n.unit_id, n.batches) for n in measured.needs] == [(400, G.id, 0.5)]
