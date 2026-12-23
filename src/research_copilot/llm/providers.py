"""The supported LLM providers and how each one lists the models an API key can use."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum

import anthropic
import openai
from google import genai


class ProviderName(StrEnum):
    anthropic = "anthropic"
    openai = "openai"
    google = "google"


async def _list_anthropic_models(api_key: str) -> list[str]:
    async with anthropic.AsyncAnthropic(api_key=api_key) as client:
        return [model.id async for model in client.models.list()]


async def _list_openai_models(api_key: str) -> list[str]:
    async with openai.AsyncOpenAI(api_key=api_key) as client:
        return [model.id async for model in client.models.list()]


async def _list_google_models(api_key: str) -> list[str]:
    async with genai.Client(api_key=api_key).aio as client:
        return [
            (model.name or "").removeprefix("models/") async for model in await client.models.list()
        ]


@dataclass(frozen=True)
class Provider:
    name: ProviderName
    label: str
    langchain_name: str
    api_key_url: str
    list_model_ids: Callable[[str], Awaitable[list[str]]]


PROVIDERS: dict[ProviderName, Provider] = {
    provider.name: provider
    for provider in (
        Provider(
            name=ProviderName.anthropic,
            label="Anthropic Claude",
            langchain_name="anthropic",
            api_key_url="https://platform.claude.com/settings/keys",
            list_model_ids=_list_anthropic_models,
        ),
        Provider(
            name=ProviderName.openai,
            label="OpenAI",
            langchain_name="openai",
            api_key_url="https://platform.openai.com/api-keys",
            list_model_ids=_list_openai_models,
        ),
        Provider(
            name=ProviderName.google,
            label="Google Gemini",
            langchain_name="google_genai",
            api_key_url="https://aistudio.google.com/apikey",
            list_model_ids=_list_google_models,
        ),
    )
}
