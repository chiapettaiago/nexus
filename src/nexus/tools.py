"""Ferramentas nativas do agente (estilo opencode), confinadas ao workspace."""
from __future__ import annotations

import difflib
import fnmatch
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pathspec

from nexus.development import BLOCKED_DIRS

MAX_OUTPUT = 30_000
MAX_READ_BYTES = 2_000_000
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
SENSITIVE_NAMES = {"credentials", "credentials.json", "id_rsa", "id_ed25519"}


class ToolError(Exception):
    """Erro devolvido ao modelo como resultado da ferramenta, para que ele se corrija."""


def truncate(text: str, limit: int = MAX_OUTPUT) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [saída truncada: {len(text) - limit} caracteres omitidos]"


def resolve(root: Path, name: str) -> Path:
    """Resolve um caminho dentro do workspace, bloqueando segredos e fugas por link simbólico."""
    candidate = Path(name or ".")
    target = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if not target.is_relative_to(root):
        raise ToolError("Caminho fora do workspace")
    rel = target.relative_to(root)
    if any(p in BLOCKED_DIRS or p.startswith(".env") for p in rel.parts):
        raise ToolError("Caminho sensível ou bloqueado")
    if rel.name.lower() in SENSITIVE_NAMES or rel.suffix.lower() in SENSITIVE_SUFFIXES:
        raise ToolError("Arquivo sensível bloqueado")
    return target


def ignore_spec(root: Path) -> pathspec.PathSpec:
    lines: list[str] = []
    for name in (".gitignore", ".nexusignore"):
        f = root / name
        if f.is_file() and not f.is_symlink():
            lines += f.read_text(encoding="utf-8", errors="ignore").splitlines()
    return pathspec.PathSpec.from_lines("gitwildmatch", lines)


def walk(root: Path, base: Path) -> list[Path]:
    """Arquivos sob base, ignorando diretórios bloqueados e o que o .gitignore exclui."""
    spec = ignore_spec(root)
    found: list[Path] = []
    stack = [base]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir())
        except OSError:
            continue
        for entry in entries:
            rel = entry.relative_to(root).as_posix()
            if entry.name in BLOCKED_DIRS or entry.name.startswith(".env") or entry.is_symlink():
                continue
            if entry.is_dir():
                if not spec.match_file(rel + "/"):
                    stack.append(entry)
            elif not spec.match_file(rel) and entry.suffix.lower() not in SENSITIVE_SUFFIXES:
                found.append(entry)
    return sorted(found)


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[[Path, dict[str, Any]], str]
    permission: str | None = None  # None = sempre permitido; "edit" ou "bash" exigem aprovação
    preview: Callable[[Path, dict[str, Any]], str] | None = None
    label: Callable[[dict[str, Any]], str] = field(default=lambda a: "")


def _schema(props: dict[str, dict[str, Any]], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _read(root: Path, a: dict[str, Any]) -> str:
    target = resolve(root, a["path"])
    if target.is_dir():
        return _list(root, {"path": a["path"]})
    if not target.is_file():
        raise ToolError(f"Arquivo não encontrado: {a['path']}")
    if target.stat().st_size > MAX_READ_BYTES:
        raise ToolError("Arquivo grande demais")
    raw = target.read_bytes()
    if b"\0" in raw:
        raise ToolError("Arquivo binário")
    lines = raw.decode("utf-8", errors="replace").splitlines()
    start = max(1, int(a.get("offset") or 1))
    limit = max(1, int(a.get("limit") or 2000))
    chunk = lines[start - 1:start - 1 + limit]
    body = "\n".join(f"{start + i:>6}\t{line[:2000]}" for i, line in enumerate(chunk))
    tail = f"\n[... {len(lines) - start - len(chunk) + 1} linhas restantes; use offset]" if start - 1 + limit < len(lines) else ""
    return truncate(body + tail) or "(arquivo vazio)"


def _list(root: Path, a: dict[str, Any]) -> str:
    target = resolve(root, a.get("path") or ".")
    if not target.is_dir():
        raise ToolError("Não é um diretório")
    items = [f"{p.name}/" if p.is_dir() else p.name for p in sorted(target.iterdir())
             if p.name not in BLOCKED_DIRS and not p.name.startswith(".env")]
    return "\n".join(items[:500]) or "(vazio)"


def _glob(root: Path, a: dict[str, Any]) -> str:
    base = resolve(root, a.get("path") or ".")
    pattern = a["pattern"]
    matches = [p.relative_to(root).as_posix() for p in walk(root, base)
               if fnmatch.fnmatch(p.relative_to(base).as_posix(), pattern)
               or fnmatch.fnmatch(p.name, pattern)
               or p.relative_to(base).match(pattern)]
    return "\n".join(matches[:200]) + (f"\n[{len(matches) - 200} resultados omitidos]" if len(matches) > 200 else "") \
        if matches else "Nenhum arquivo encontrado."


def _grep(root: Path, a: dict[str, Any]) -> str:
    try:
        rx = re.compile(a["pattern"])
    except re.error as exc:
        raise ToolError(f"Regex inválida: {exc}") from None
    base = resolve(root, a.get("path") or ".")
    include = a.get("include")
    files = [base] if base.is_file() else walk(root, base)
    out: list[str] = []
    for f in files:
        if include and not fnmatch.fnmatch(f.name, include):
            continue
        try:
            if f.stat().st_size > MAX_READ_BYTES:
                continue
            raw = f.read_bytes()
        except OSError:
            continue
        if b"\0" in raw:
            continue
        for n, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            if rx.search(line):
                out.append(f"{f.relative_to(root).as_posix()}:{n}: {line[:300]}")
                if len(out) >= 100:
                    return "\n".join(out) + "\n[limite de 100 resultados atingido]"
    return "\n".join(out) or "Nenhuma ocorrência."


def _write_preview(root: Path, a: dict[str, Any]) -> str:
    target = resolve(root, a["path"])
    before = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
    return _diff(a["path"], before, a["content"])


def _diff(path: str, before: str, after: str) -> str:
    return "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                         fromfile=path, tofile=path))


def _write(root: Path, a: dict[str, Any]) -> str:
    target = resolve(root, a["path"])
    if target.is_dir():
        raise ToolError("O caminho é um diretório")
    target.parent.mkdir(parents=True, exist_ok=True)
    existed = target.exists()
    target.write_text(a["content"], encoding="utf-8")
    return f"{'Arquivo atualizado' if existed else 'Arquivo criado'}: {a['path']}"


def _edit_apply(root: Path, a: dict[str, Any]) -> tuple[Path, str, str]:
    target = resolve(root, a["path"])
    if not target.is_file():
        raise ToolError(f"Arquivo não encontrado: {a['path']}")
    old, new = a["old_string"], a["new_string"]
    if old == new:
        raise ToolError("old_string e new_string são iguais")
    text = target.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        raise ToolError("old_string não encontrado; leia o arquivo e copie o trecho exatamente")
    if count > 1 and not a.get("replace_all"):
        raise ToolError(f"old_string aparece {count} vezes; inclua mais contexto ou use replace_all")
    return target, text, text.replace(old, new) if a.get("replace_all") else text.replace(old, new, 1)


def _edit_preview(root: Path, a: dict[str, Any]) -> str:
    _, before, after = _edit_apply(root, a)
    return _diff(a["path"], before, after)


def _edit(root: Path, a: dict[str, Any]) -> str:
    target, _, after = _edit_apply(root, a)
    target.write_text(after, encoding="utf-8")
    return f"Edição aplicada em {a['path']}"


def _bash(root: Path, a: dict[str, Any]) -> str:
    command = a["command"]
    if re.match(r"\s*(sudo|su|doas)\b", command):
        raise ToolError("Elevação de privilégios não é permitida")
    timeout = min(int(a.get("timeout") or 120), 600)
    try:
        proc = subprocess.run(command, shell=True, cwd=root, text=True, capture_output=True,
                              timeout=timeout, check=False, stdin=subprocess.DEVNULL, errors="replace")
    except subprocess.TimeoutExpired:
        raise ToolError(f"Comando excedeu o limite de {timeout}s") from None
    out = proc.stdout + (f"\n[stderr]\n{proc.stderr}" if proc.stderr else "")
    return truncate(out.strip() or "(sem saída)") + f"\n[código de saída: {proc.returncode}]"


def default_tools() -> dict[str, Tool]:
    tools = [
        Tool("read", "Lê um arquivo do workspace com números de linha. Use offset/limit para arquivos grandes.",
             _schema({"path": {"type": "string"}, "offset": {"type": "integer", "description": "Linha inicial (1)"},
                      "limit": {"type": "integer", "description": "Máximo de linhas (2000)"}}, ["path"]),
             _read, label=lambda a: a.get("path", "")),
        Tool("list", "Lista o conteúdo de um diretório.",
             _schema({"path": {"type": "string", "description": "Padrão: raiz do workspace"}}, []),
             _list, label=lambda a: a.get("path") or "."),
        Tool("glob", "Encontra arquivos por padrão glob (ex.: **/*.py), respeitando .gitignore.",
             _schema({"pattern": {"type": "string"}, "path": {"type": "string"}}, ["pattern"]),
             _glob, label=lambda a: a.get("pattern", "")),
        Tool("grep", "Busca uma expressão regular no conteúdo dos arquivos, respeitando .gitignore.",
             _schema({"pattern": {"type": "string"}, "path": {"type": "string"},
                      "include": {"type": "string", "description": "Glob do nome do arquivo, ex.: *.py"}}, ["pattern"]),
             _grep, label=lambda a: a.get("pattern", "")),
        Tool("edit", "Substitui texto exato em um arquivo existente. Leia o arquivo antes. old_string deve ser único, salvo replace_all.",
             _schema({"path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"},
                      "replace_all": {"type": "boolean"}}, ["path", "old_string", "new_string"]),
             _edit, "edit", _edit_preview, lambda a: a.get("path", "")),
        Tool("write", "Cria ou sobrescreve um arquivo com o conteúdo completo. Prefira edit para arquivos existentes.",
             _schema({"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
             _write, "edit", _write_preview, lambda a: a.get("path", "")),
        Tool("bash", "Executa um comando de shell no workspace e devolve a saída. Use para testes, git e builds.",
             _schema({"command": {"type": "string"}, "timeout": {"type": "integer", "description": "Segundos (120, máx. 600)"}},
                     ["command"]),
             _bash, "bash", None, lambda a: a.get("command", "")),
    ]
    return {t.name: t for t in tools}
