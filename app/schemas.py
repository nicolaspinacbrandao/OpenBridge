from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class GitHubTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=500)

    @field_validator("token")
    @classmethod
    def trim_token(cls, value: str) -> str:
        return value.strip()


class AnalyzeRequest(BaseModel):
    repository_url: str = Field(min_length=10, max_length=500)
    github_token: str | None = Field(default=None, max_length=500)

    @field_validator("repository_url")
    @classmethod
    def trim_repository_url(cls, value: str) -> str:
        return value.strip()

    @field_validator("github_token")
    @classmethod
    def trim_github_token(cls, value: str | None) -> str | None:
        return value.strip() if value else None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    snapshot_id: str = Field(min_length=8, max_length=100)
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)

    @field_validator("messages")
    @classmethod
    def validate_last_message(cls, value: list[ChatMessage]) -> list[ChatMessage]:
        if value[-1].role != "user":
            raise ValueError("A última mensagem precisa ser do usuário.")
        return value


class FixPlanRequest(BaseModel):
    snapshot_id: str = Field(min_length=8, max_length=100)
    instructions: str = Field(min_length=8, max_length=4000)

    @field_validator("instructions")
    @classmethod
    def trim_instructions(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 8:
            raise ValueError("Descreva o problema e o resultado esperado.")
        return value


class CreatePullRequestRequest(BaseModel):
    plan_id: str = Field(min_length=16, max_length=100)
    github_token: str | None = Field(default=None, max_length=500)


class WorkspacePlanRequest(BaseModel):
    snapshot_id: str = Field(min_length=8, max_length=100)
    instructions: str = Field(min_length=8, max_length=5000)


class WorkspacePublishRequest(BaseModel):
    plan_id: str = Field(min_length=16, max_length=100)
