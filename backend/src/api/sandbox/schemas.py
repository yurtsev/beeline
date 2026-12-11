from datetime import date

from pydantic import BaseModel, Field


class StartSandbox(BaseModel):
    example_slug: str | None = Field(default=None, max_length=80)
    planning_date: date | None = None


class SandboxStarted(BaseModel):
    workspace_id: str


class ExampleInfo(BaseModel):
    slug: str
    title: str
    description: str
    planning_date: str
