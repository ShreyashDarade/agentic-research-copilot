"""Encrypt provider API keys before they reach the database."""

from cryptography.fernet import Fernet

from research_copilot.core.config import get_settings


def encrypt_api_key(api_key: str) -> str:
    return _fernet().encrypt(api_key.encode()).decode()


def decrypt_api_key(encrypted_api_key: str) -> str:
    return _fernet().decrypt(encrypted_api_key.encode()).decode()


def _fernet() -> Fernet:
    return Fernet(get_settings().encryption_key.get_secret_value())
