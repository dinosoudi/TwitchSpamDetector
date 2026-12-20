from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Identifier = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=r"^[^\x00]+$")
]


class SimulatedMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: Identifier
    twitch_user_id: Identifier
    username: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")
    message_content: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")


class MessageAcceptedResponse(BaseModel):
    message_id: str
    session_id: UUID
    status: Literal["QUEUED", "DUPLICATE"]
