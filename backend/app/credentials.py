"""Secrets stored in the user's operating-system credential store."""
import os

import keyring

SERVICE = os.environ.get("SHIFU_CREDENTIAL_SERVICE", "Content-analytics")


def get_secret(name: str) -> str | None:
    return keyring.get_password(SERVICE, name)


def set_secret(name: str, value: str) -> None:
    if not name.strip() or not value.strip():
        raise ValueError("A credential name and non-empty value are required.")
    keyring.set_password(SERVICE, name, value)


def delete_secret(name: str) -> None:
    if get_secret(name) is not None:
        keyring.delete_password(SERVICE, name)
