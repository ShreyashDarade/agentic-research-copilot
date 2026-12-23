"""Use cases: connect a provider with an API key, choose its model, disconnect it."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from research_copilot.database.models.providers import LlmConnection
from research_copilot.database.session import SessionDependency
from research_copilot.llm.encryption import decrypt_api_key, encrypt_api_key
from research_copilot.llm.factory import list_usable_models
from research_copilot.llm.providers import ProviderName


class ProviderNotConnectedError(Exception):
    """No API key is stored for the provider."""


class ModelNotAvailableError(Exception):
    """The API key cannot use the requested model."""


class LlmConnectionService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_connections(self) -> dict[ProviderName, LlmConnection]:
        rows = await self._session.scalars(select(LlmConnection))
        return {ProviderName(row.provider): row for row in rows}

    async def get_connection(self, provider: ProviderName) -> LlmConnection:
        connection = await self._session.get(LlmConnection, provider.value)
        if connection is None:
            raise ProviderNotConnectedError(f"Add an API key for {provider.value} first.")
        return connection

    async def get_default_connection(self) -> LlmConnection | None:
        connection: LlmConnection | None = await self._session.scalar(
            select(LlmConnection).where(LlmConnection.is_default)
        )
        return connection

    async def save_api_key(self, provider: ProviderName, api_key: str) -> list[str]:
        """Check the key by listing its models, store it encrypted and return the models."""
        models = await list_usable_models(provider, api_key)
        connection = await self._session.get(LlmConnection, provider.value)
        if connection is None:
            connection = LlmConnection(provider=provider.value)
            self._session.add(connection)
        connection.encrypted_api_key = encrypt_api_key(api_key)
        connection.api_key_hint = api_key[-4:]
        if connection.selected_model not in models:
            connection.selected_model = None
            connection.is_default = False
        await self._session.commit()
        return models

    async def list_models(self, provider: ProviderName) -> list[str]:
        connection = await self.get_connection(provider)
        return await list_usable_models(provider, decrypt_api_key(connection.encrypted_api_key))

    async def select_model(self, provider: ProviderName, model: str) -> LlmConnection:
        """Choose the provider's model. The first model chosen becomes the default."""
        connection = await self.get_connection(provider)
        if model not in await self.list_models(provider):
            raise ModelNotAvailableError(f"This API key cannot use {model} for research.")
        connection.selected_model = model
        if await self.get_default_connection() is None:
            connection.is_default = True
        await self._session.commit()
        return connection

    async def make_default(self, provider: ProviderName) -> LlmConnection:
        connection = await self.get_connection(provider)
        if connection.selected_model is None:
            raise ModelNotAvailableError("Choose a model before making this the default.")
        await self._session.execute(update(LlmConnection).values(is_default=False))
        connection.is_default = True
        await self._session.commit()
        return connection

    async def disconnect(self, provider: ProviderName) -> None:
        await self._session.delete(await self.get_connection(provider))
        await self._session.commit()


def get_llm_connection_service(session: SessionDependency) -> LlmConnectionService:
    return LlmConnectionService(session)


LlmConnectionServiceDependency = Annotated[
    LlmConnectionService, Depends(get_llm_connection_service)
]
