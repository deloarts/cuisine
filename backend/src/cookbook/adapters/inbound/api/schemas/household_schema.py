from datetime import datetime
from uuid import UUID

from pydantic import Field

from src.cookbook.adapters.inbound.api.schemas.common_schema import PersonRef
from src.platform.adapters.inbound.api.schemas.base import RequestSchema
from src.platform.adapters.inbound.api.schemas.base import ResponseSchema


class HouseholdRequest(RequestSchema):
    name: str = Field(min_length=1, max_length=128)


class HouseholdUpdateRequest(RequestSchema):
    """Changes only the fields that are sent."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    members_as_dinner_guests: bool | None = None


class InviteRequest(RequestSchema):
    user_id: UUID


class SentInvitationResponse(ResponseSchema):
    id: UUID
    invitee: PersonRef | None
    inviter: PersonRef | None
    created: datetime


class HouseholdResponse(ResponseSchema):
    id: UUID
    name: str
    # Every member, the viewer included.
    members: list[PersonRef]
    # Whether the recipe browser starts with the other members as dinner
    # guests.
    members_as_dinner_guests: bool
    invitations: list[SentInvitationResponse]
    # The household's default shopping list.
    shopping_list_id: UUID | None
    created: datetime


class MyHouseholdResponse(ResponseSchema):
    household: HouseholdResponse | None


class HouseholdRef(ResponseSchema):
    id: UUID
    name: str


class ReceivedInvitationResponse(ResponseSchema):
    id: UUID
    household: HouseholdRef
    inviter: PersonRef | None
    created: datetime


class HouseholdMembershipResponse(ResponseSchema):
    """What administrators see: who belongs to which household."""

    id: UUID
    name: str
    members: list[PersonRef]
