"""The translatable text of each cookbook record, one dataclass per kind.
A record keeps them in a dict keyed by content locale."""

from dataclasses import dataclass


@dataclass(frozen=True)
class NameText:
    """Tags and ingredient categories."""

    name: str


@dataclass(frozen=True)
class UnitText:
    """A unit's names in one locale. An empty abbreviation means the unit has
    no short form, so an amount is followed by its singular or plural name.
    An abbreviation that only repeats the singular name is stored as empty,
    since it would hide the plural ("2 Zehe" instead of "2 Zehen")."""

    name: str
    plural_name: str
    abbreviation: str

    def __post_init__(self) -> None:
        if self.abbreviation.strip() == self.name.strip():
            object.__setattr__(self, "abbreviation", "")


@dataclass(frozen=True)
class IngredientText:
    name: str
    plural_name: str


@dataclass(frozen=True)
class RecipeText:
    title: str
    description: str = ""
    tips: str = ""


@dataclass(frozen=True)
class StepText:
    text: str


@dataclass(frozen=True)
class NoteText:
    """The note of a step ingredient, such as "finely chopped"."""

    note: str
