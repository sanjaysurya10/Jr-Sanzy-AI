"""Fernet encryption for OAuth tokens and the OAuth state (SEC-5)."""

from cryptography.fernet import Fernet, InvalidToken


class DecryptionError(Exception):
    """The value was not made with this key, was altered, or has expired."""


class TokenCipher:
    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key)

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, value: str, *, max_age_seconds: int | None = None) -> str:
        try:
            return self._fernet.decrypt(value.encode(), ttl=max_age_seconds).decode()
        except InvalidToken as exc:
            raise DecryptionError from exc
