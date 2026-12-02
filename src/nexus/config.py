"""Leitura e escrita de models.toml pela linha de comando (sem dependência extra de TOML)."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import tomllib
from pathlib import Path
from typing import Any

SETTINGS = {  # chaves aceitas por `nexus config set`: tipo
    "budget.session_usd": float,
    "budget.request_usd": float,
    "update.mode": str,
}
UPDATE_MODES = {"auto", "notify", "off"}


def config_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "nexus" / "models.toml"


def load() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return {}
    with path.open("rb") as file:
        return tomllib.load(file)


def _value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)  # escapes compatíveis com TOML
    if isinstance(v, (list, set, tuple)):
        return "[" + ", ".join(_value(i) for i in sorted(v, key=str)) + "]"
    raise TypeError(f"Tipo não suportado: {type(v).__name__}")


def dumps(data: dict[str, Any]) -> str:
    """Serializa models (lista de tabelas) e tabelas simples ([budget], [update])."""
    parts: list[str] = []
    for model in data.get("models", []):
        parts.append("[[models]]\n" + "".join(f"{k} = {_value(v)}\n" for k, v in model.items() if v is not None))
    for table, values in data.items():
        if table != "models" and isinstance(values, dict) and values:
            parts.append(f"[{table}]\n" + "".join(f"{k} = {_value(v)}\n" for k, v in values.items()))
    return "\n".join(parts)


def save(data: dict[str, Any]) -> None:
    """Grava de forma atômica, com permissão restrita e cópia .bak do arquivo anterior.
    Comentários do arquivo original não são preservados."""
    path = config_path()
    text = dumps(data)
    tomllib.loads(text)  # nunca grava um arquivo que não consiga reler
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        shutil.copy2(path, path.with_suffix(".toml.bak"))
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".models-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def set_setting(data: dict[str, Any], key: str, raw: str) -> None:
    if key not in SETTINGS:
        raise ValueError(f"Chave desconhecida. Use: {', '.join(SETTINGS)}")
    table, name = key.split(".")
    if SETTINGS[key] is float:
        value: Any = float(raw)
        if value <= 0:
            raise ValueError("O valor deve ser maior que zero (use 'config unset' para remover o limite)")
    else:
        value = raw.lower()
        if value not in UPDATE_MODES:
            raise ValueError("update.mode deve ser auto, notify ou off")
    data.setdefault(table, {})[name] = value


def unset_setting(data: dict[str, Any], key: str) -> bool:
    if key not in SETTINGS:
        raise ValueError(f"Chave desconhecida. Use: {', '.join(SETTINGS)}")
    table, name = key.split(".")
    removed = data.get(table, {}).pop(name, None) is not None
    if table in data and not data[table]:
        del data[table]
    return removed
