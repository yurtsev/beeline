from pydantic import BaseModel, Field


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class LoginResult(BaseModel):
    ok: bool


class SessionInfo(BaseModel):
    enabled: bool
    username: str | None
    workspace_id: str | None
    simulation_at: str | None
    example_slug: str | None
