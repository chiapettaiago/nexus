"""Verificação e instalação de atualizações a partir do repositório Git de origem da instalação."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

PACKAGE = "nexus-agent-cli"
EXTRAS = "[openai,anthropic]"
CHECK_INTERVAL = 24 * 3600
GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes"}


@dataclass(frozen=True)
class Origin:
    url: str
    commit: str
    pinned: bool  # instalado com --ref: o usuário fixou uma versão


def installed_origin() -> Origin | None:
    """Lê o registro do pip (direct_url.json). None se não veio de um repositório Git."""
    try:
        raw = metadata.distribution(PACKAGE).read_text("direct_url.json")
        data = json.loads(raw) if raw else {}
    except (metadata.PackageNotFoundError, ValueError):
        return None
    vcs = data.get("vcs_info") or {}
    url = data.get("url", "")
    if vcs.get("vcs") != "git" or not vcs.get("commit_id") or not url:
        return None
    return Origin(url=url, commit=vcs["commit_id"], pinned=bool(vcs.get("requested_revision")))


def remote_head(url: str, timeout: int = 10) -> str | None:
    """Commit atual do HEAD remoto, sem baixar o repositório; None em qualquer falha."""
    try:
        out = subprocess.run(["git", "ls-remote", url, "HEAD"], capture_output=True, text=True,
                             timeout=timeout, check=False, env=GIT_ENV).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return None
    return out[0] if out and re.fullmatch(r"[0-9a-f]{40}", out[0]) else None


def state_path() -> Path:
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "nexus" / "update.json"


def due(now: float | None = None) -> bool:
    try:
        last = json.loads(state_path().read_text())["last_check"]
    except (OSError, ValueError, KeyError, TypeError):
        return True
    return (now or time.time()) - float(last) >= CHECK_INTERVAL


def mark_checked() -> None:
    path = state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_text(json.dumps({"last_check": time.time()}))
    except OSError:
        pass


def available(origin: Origin | None = None) -> tuple[Origin, str] | None:
    """(origem, novo commit) se houver atualização; None se estiver em dia, fixado ou sem rede."""
    origin = origin or installed_origin()
    if origin is None or origin.pinned:
        return None
    head = remote_head(origin.url)
    return (origin, head) if head and head != origin.commit else None


def install(origin: Origin, commit: str, timeout: int = 600) -> bool:
    """Instala o commit exato no ambiente atual. A versão do pacote não muda entre commits, então o pip
    precisa de --force-reinstall (só do pacote); um segundo passo completa dependências novas."""
    spec = f"{PACKAGE}{EXTRAS} @ git+{origin.url}@{commit}"
    py = [sys.executable, "-m", "pip", "install", "--quiet"]
    attempts = [[py + ["--force-reinstall", "--no-deps", spec], py + ["--upgrade", spec]]]
    if uv := shutil.which("uv"):
        uvpip = [uv, "pip", "install", "--quiet", "--python", sys.executable]
        attempts.append([uvpip + ["--reinstall-package", PACKAGE, "--upgrade", spec]])
    for steps in attempts:
        try:
            if all(subprocess.run(argv, capture_output=True, timeout=timeout, check=False,
                                  env=GIT_ENV).returncode == 0 for argv in steps):
                return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False
