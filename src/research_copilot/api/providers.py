"""JSON API: add an API key, list its models, choose one."""

from fastapi import APIRouter, status

from research_copilot.database.models.providers import LlmConnection
from research_copilot.llm.providers import PROVIDERS, ProviderName
from research_copilot.schemas.providers import (
    ModelListResponse,
    ProviderResponse,
    SaveApiKeyRequest,
    SelectModelRequest,
)
from research_copilot.services.providers import LlmConnectionServiceDependency

router = APIRouter(prefix="/api/llm-providers", tags=["LLM providers"])


def describe_provider(provider: ProviderName, connection: LlmConnection | None) -> ProviderResponse:
    return ProviderResponse(
        provider=provider,
        label=PROVIDERS[provider].label,
        api_key_url=PROVIDERS[provider].api_key_url,
        connected=connection is not None,
        api_key_hint=connection.api_key_hint if connection else None,
        selected_model=connection.selected_model if connection else None,
        is_default=connection.is_default if connection else False,
    )


@router.get("")
async def list_providers(service: LlmConnectionServiceDependency) -> list[ProviderResponse]:
    connections = await service.list_connections()
    return [describe_provider(provider, connections.get(provider)) for provider in PROVIDERS]


@router.put("/{provider}/api-key")
async def save_api_key(
    provider: ProviderName, body: SaveApiKeyRequest, service: LlmConnectionServiceDependency
) -> ModelListResponse:
    """Check the key with the provider, store it encrypted and return the models it can use."""
    models = await service.save_api_key(provider, body.api_key.get_secret_value().strip())
    return ModelListResponse(provider=provider, models=models)


@router.delete("/{provider}/api-key", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(provider: ProviderName, service: LlmConnectionServiceDependency) -> None:
    await service.disconnect(provider)


@router.get("/{provider}/models")
async def list_models(
    provider: ProviderName, service: LlmConnectionServiceDependency
) -> ModelListResponse:
    return ModelListResponse(provider=provider, models=await service.list_models(provider))


@router.put("/{provider}/model")
async def select_model(
    provider: ProviderName, body: SelectModelRequest, service: LlmConnectionServiceDependency
) -> ProviderResponse:
    return describe_provider(provider, await service.select_model(provider, body.model))


@router.put("/{provider}/default")
async def make_default(
    provider: ProviderName, service: LlmConnectionServiceDependency
) -> ProviderResponse:
    return describe_provider(provider, await service.make_default(provider))
