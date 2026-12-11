from pydantic import BaseModel, Field


class MapSettings(BaseModel):
    api_key: str
    api_keys: list[str] = Field(default_factory=list)
