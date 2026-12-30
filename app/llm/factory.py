"""Create chat models and list the models that can run the research workflow."""

import asyncio
import re

import anthropic
import openai
from cashews import cache
from google.genai import errors as google_errors
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from app.llm.providers import PROVIDERS, ProviderName

_DATED_SNAPSHOT = re.compile(r"-\d{4}-?\d{2}-?\d{2}$")


class ProviderRequestError(Exception):
    """The provider rejected the API key or could not be reached."""


def create_chat_model(provider: ProviderName, model: str, api_key: str) -> BaseChatModel:
    chat_model: BaseChatModel = init_chat_model(
        model,
        model_provider=PROVIDERS[provider].langchain_name,
        api_key=api_key,
        timeout=180,
        max_retries=3,
    )
    return chat_model


@cache(ttl="10m", key="models:{provider}:{api_key:hash(sha256)}")
async def list_usable_models(provider: ProviderName, api_key: str) -> list[str]:
    """Return the key's models that support tools and structured output."""
    label = PROVIDERS[provider].label
    try:
        model_ids = await PROVIDERS[provider].list_model_ids(api_key)
    except (anthropic.APIStatusError, openai.APIStatusError) as error:
        if error.status_code in (401, 403):
            raise ProviderRequestError(f"{label} rejected this API key.") from error
        raise ProviderRequestError(f"{label} answered with HTTP {error.status_code}.") from error
    except google_errors.APIError as error:
        if error.code in (400, 401, 403):
            raise ProviderRequestError(f"{label} rejected this API key.") from error
        raise ProviderRequestError(f"{label} answered with HTTP {error.code}.") from error
    except (anthropic.APIConnectionError, openai.APIConnectionError) as error:
        raise ProviderRequestError(f"{label} could not be reached.") from error
    return await asyncio.to_thread(_keep_usable_models, provider, model_ids, api_key)


def _keep_usable_models(provider: ProviderName, model_ids: list[str], api_key: str) -> list[str]:
    available = set(model_ids)
    usable = []
    for model_id in sorted(available, reverse=True):
        # Hide "gpt-5.5-2026-04-23" when "gpt-5.5" is also offered.
        if _DATED_SNAPSHOT.sub("", model_id) in available - {model_id}:
            continue
        # LangChain ships a capability profile for each model. Models without one (image,
        # audio, embedding and moderation models) cannot run the workflow.
        profile = create_chat_model(provider, model_id, api_key).profile or {}
        if profile.get("tool_calling") and profile.get("structured_output"):
            usable.append(model_id)
    return usable
 