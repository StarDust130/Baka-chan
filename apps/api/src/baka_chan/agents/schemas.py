from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$"
    ),
]
Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=32_000, pattern=r"^[^\x00]+$"
    ),
]
Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,119}$")]


class DefinitionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class StructuredField(DefinitionModel):
    key: Key
    description: Name
    type: Annotated[
        str, StringConstraints(pattern=r"^(string|integer|number|boolean)$")
    ]
    required: bool = True


class AgentDefinition(DefinitionModel):
    name: Name
    company_name: Name | None = None
    objective: Name | None = None
    instructions: Text
    description: Name | None = None
    role: Name | None = None
    personality: Name | None = None
    greeting: Text | None = None
    conversation_guidance: Text | None = None
    timezone: Name = "UTC"
    gender: Name | None = None
    language: Annotated[
        str,
        StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$", max_length=35),
    ] = "en"
    model_provider: Key | None = None
    model: Key | None = None
    voice: Name | None = None
    knowledge_revision: Key | None = None
    allowed_tools: list[Key] = Field(default_factory=list, max_length=32)
    structured_fields: list[StructuredField] = Field(
        default_factory=list, max_length=64
    )
    policy_key: Key | None = None
    completion_conditions: list[Name] = Field(default_factory=list, max_length=32)
    max_session_seconds: int = Field(default=300, ge=1, le=3600)

    @model_validator(mode="after")
    def validate_definition(self) -> "AgentDefinition":
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Use a valid IANA timezone") from exc
        if (self.model_provider is None) != (self.model is None) or (
            self.voice is not None and self.model is None
        ):
            raise ValueError(
                "Set model_provider and model together before assigning a voice"
            )
        if len(set(self.allowed_tools)) != len(self.allowed_tools):
            raise ValueError("Tool names must be unique")
        if len({field.key for field in self.structured_fields}) != len(
            self.structured_fields
        ):
            raise ValueError("Structured field keys must be unique")
        return self


class DraftUpdate(DefinitionModel):
    expected_revision: int = Field(ge=1, le=2_147_483_647)
    definition: AgentDefinition


class PublishRequest(DefinitionModel):
    expected_revision: int = Field(ge=1, le=2_147_483_647)


class AgentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    draft: AgentDefinition
    draft_revision: int
    created_at: datetime
    updated_at: datetime


class VersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_id: UUID
    version: int
    definition: AgentDefinition
    created_at: datetime
