"""Request and response bodies of the LLM provider API."""

from pydantic import BaseModel, Field, SecretStr

from research_copilot.llm.providers import ProviderName


class SaveApiKeyRequest(BaseModel):
    api_key: SecretStr = Field(min_length=8, max_length=500)


class SelectModelRequest(BaseModel):
    model: str = Field(min_length=1, max_length=200)


class ModelListResponse(BaseModel):
    provider: ProviderName
    models: list[str]


class ProviderResponse(BaseModel):
    provider: ProviderName
    label: str
    api_key_url: str
    connected: bool
    api_key_hint: str | None
    selected_model: str | None
    is_default: bool
