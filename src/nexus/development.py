"""Preparação e aplicação explícita de alterações limitadas ao workspace."""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import subprocess
from pathlib import Path

import pathspec
from pydantic import BaseModel, ConfigDict, Field

MAX_FILE_BYTES = 200_000
MAX_TOTAL_BYTES = 600_000
BLOCKED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".ssh", ".aws", ".gnupg"}
BLOCKED_NAMES = {".env", ".nexusignore", ".gitignore"}


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1)
    content: str


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str
    changes: list[Change] = Field(min_length=1, max_length=20)


def safe_path(root: Path, name: str) -> Path:
    rel = Path(name)
    if rel.is_absolute() or not rel.parts or any(part in {".", ".."} for part in rel.parts):
        raise ValueError("Caminho deve ser relativo e permanecer no workspace")
    if any(part in BLOCKED_DIRS or part.startswith(".env") for part in rel.parts):
        raise ValueError("Caminho sensível ou bloqueado")
    if rel.name in BLOCKED_NAMES or rel.name.lower() in {"credentials", "credentials.json", "id_rsa", "id_ed25519"} or rel.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}:
        raise ValueError("Arquivo sensível ou de política bloqueado")
    target = root / rel
    for path in [target, *target.parents]:
        if path == root:
            break
        if path.is_symlink():
            raise ValueError("Links simbólicos não são permitidos")
    for parent in [root, *(root / Path(*rel.parts[:i]) for i in range(1, len(rel.parts)))]:
        for ignore_name in (".gitignore", ".nexusignore"):
            ignore = parent / ignore_name
            if ignore.is_symlink():
                raise ValueError("Arquivo de exclusão não pode ser link simbólico")
            if ignore.is_file():
                pattern = pathspec.PathSpec.from_lines("gitwildmatch", ignore.read_text(encoding="utf-8").splitlines())
                relative = (root / rel).relative_to(parent).as_posix()
                if pattern.match_file(relative) or any(pattern.match_file(relative[:index] + "/") for index, char in enumerate(relative) if char == "/"):
                    raise ValueError("Arquivo excluído por política do projeto")
    if not target.resolve().is_relative_to(root):
        raise ValueError("Caminho fora do workspace")
    return target


def read_files(root: Path, names: list[str]) -> dict[str, str | None]:
    root = root.resolve(strict=True)
    if len(names) != len(set(names)) or not names:
        raise ValueError("Informe arquivos distintos")
    result: dict[str, str | None] = {}
    size = 0
    for name in names:
        target = safe_path(root, name)
        if target.exists():
            if not target.is_file() or target.stat().st_size > MAX_FILE_BYTES:
                raise ValueError(f"Arquivo inválido ou grande demais: {name}")
            raw = target.read_bytes()
            size += len(raw)
            if size > MAX_TOTAL_BYTES or b"\0" in raw:
                raise ValueError("Contexto excessivo ou arquivo binário")
            result[name] = raw.decode("utf-8")
        else:
            if not target.parent.is_dir():
                raise ValueError(f"Diretório pai não existe: {name}")
            result[name] = None
    return result


def parse_proposal(text: str, allowed: dict[str, str | None]) -> Proposal:
    proposal = Proposal.model_validate(json.loads(text))
    names = [change.path for change in proposal.changes]
    if len(names) != len(set(names)) or any(name not in allowed for name in names):
        raise ValueError("A proposta contém arquivos não autorizados ou duplicados")
    if sum(len(change.content.encode()) for change in proposal.changes) > MAX_TOTAL_BYTES:
        raise ValueError("Proposta grande demais")
    return proposal


def diff_proposal(proposal: Proposal, original: dict[str, str | None]) -> str:
    parts: list[str] = []
    for change in proposal.changes:
        before = original[change.path]
        parts.extend(difflib.unified_diff((before or "").splitlines(keepends=True),
                                         change.content.splitlines(keepends=True),
                                         fromfile=change.path if before is not None else "/dev/null",
                                         tofile=change.path))
    return "".join(parts)


def digest(value: str | None) -> bytes | None:
    return hashlib.sha256(value.encode()).digest() if value is not None else None


def apply_proposal(root: Path, proposal: Proposal, original: dict[str, str | None]) -> None:
    root = root.resolve(strict=True)
    current = read_files(root, [change.path for change in proposal.changes])
    if any(digest(current[name]) != digest(original[name]) for name in current):
        raise ValueError("Arquivo mudou desde a proposta; nenhuma alteração foi aplicada")
    # Exclusive create for new files and no symlink following on POSIX. Not an OS sandbox.
    for change in proposal.changes:
        target = safe_path(root, change.path)
        flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        flags |= os.O_CREAT | os.O_EXCL if original[change.path] is None else 0
        fd = os.open(target, flags, 0o600)
        with os.fdopen(fd, "r+b") as file:
            before = file.read().decode("utf-8") if original[change.path] is not None else None
            if digest(before) != digest(original[change.path]):
                raise ValueError(f"Arquivo mudou durante a aplicação: {change.path}")
            file.seek(0)
            file.write(change.content.encode("utf-8"))
            file.truncate()


def run_test(root: Path, argv: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    if not argv or Path(argv[0]).name in {"sudo", "su", "doas"}:
        raise ValueError("Comando inválido ou elevação de privilégios recusada")
    return subprocess.run(argv, cwd=root, text=True, capture_output=True, timeout=timeout, check=False)
