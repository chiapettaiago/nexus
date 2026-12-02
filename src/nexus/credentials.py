"""Acesso a credenciais sem persistência em texto puro no Nexus."""
from __future__ import annotations

import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

VARIABLES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
SERVICE = "nexus-cli"
# Exige implementações do sistema conhecidas; não aceita backends de arquivo ou fail.
SAFE_BACKENDS = {
    "keyring.backends.SecretService.Keyring",
    "keyring.backends.macOS.Keyring",
    "keyring.backends.Windows.WinVaultKeyring",
}


class CredentialError(Exception):
    """O cofre do sistema não está disponível ou falhou."""


def backend():
    try:
        selected = keyring.get_keyring()
        cls = type(selected)
        if f"{cls.__module__}.{cls.__name__}" not in SAFE_BACKENDS:
            raise CredentialError("Cofre seguro indisponível")
        return selected
    except KeyringError as exc:
        raise CredentialError("Cofre seguro indisponível") from exc


def get_stored_key(provider: str) -> str | None:
    try:
        return backend().get_password(SERVICE, provider)
    except KeyringError as exc:
        raise CredentialError("Erro ao ler o cofre") from exc


def get_api_key(provider: str) -> str | None:
    value = os.environ.get(VARIABLES[provider])
    if value:
        return value
    return get_stored_key(provider)


def set_key(provider: str, value: str) -> None:
    try:
        backend().set_password(SERVICE, provider, value)
    except KeyringError as exc:
        raise CredentialError("Erro ao gravar no cofre") from exc


def delete_key(provider: str) -> bool:
    selected = backend()
    try:
        if selected.get_password(SERVICE, provider) is None:
            return False
        selected.delete_password(SERVICE, provider)
        return True
    except (KeyringError, PasswordDeleteError) as exc:
        raise CredentialError("Erro ao remover do cofre") from exc
