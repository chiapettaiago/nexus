import json
import subprocess
import time
from types import SimpleNamespace

from nexus import cli
from nexus import update as up

SHA_A, SHA_B = "a" * 40, "b" * 40
ORIGIN = up.Origin(url="https://github.com/o/r.git", commit=SHA_A, pinned=False)


def fake_dist(monkeypatch, direct_url):
    dist = SimpleNamespace(read_text=lambda name: json.dumps(direct_url) if direct_url is not None else None)
    monkeypatch.setattr(up.metadata, "distribution", lambda name: dist)


def test_installed_origin(monkeypatch):
    fake_dist(monkeypatch, {"url": "https://github.com/o/r.git", "vcs_info": {"vcs": "git", "commit_id": SHA_A}})
    assert up.installed_origin() == ORIGIN
    fake_dist(monkeypatch, {"url": "https://github.com/o/r.git",
                            "vcs_info": {"vcs": "git", "commit_id": SHA_A, "requested_revision": "v1"}})
    assert up.installed_origin().pinned
    fake_dist(monkeypatch, {"url": "file:///srv/nexus", "dir_info": {"editable": True}})
    assert up.installed_origin() is None
    fake_dist(monkeypatch, None)
    assert up.installed_origin() is None


def test_remote_head_and_available(monkeypatch):
    run = lambda out: (lambda *a, **k: SimpleNamespace(stdout=out))
    monkeypatch.setattr(up.subprocess, "run", run(f"{SHA_B}\tHEAD\n"))
    assert up.remote_head(ORIGIN.url) == SHA_B and up.available(ORIGIN) == (ORIGIN, SHA_B)
    monkeypatch.setattr(up.subprocess, "run", run(f"{SHA_A}\tHEAD\n"))
    assert up.available(ORIGIN) is None  # em dia
    monkeypatch.setattr(up.subprocess, "run", run("lixo"))
    assert up.remote_head(ORIGIN.url) is None

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("git", 1)
    monkeypatch.setattr(up.subprocess, "run", boom)
    assert up.available(ORIGIN) is None  # sem rede nunca derruba
    assert up.available(up.Origin(ORIGIN.url, SHA_A, True)) is None  # fixado


def test_throttle(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert up.due()
    up.mark_checked()
    assert not up.due() and up.due(time.time() + up.CHECK_INTERVAL + 1)


def test_install_pins_commit(monkeypatch):
    calls = []
    monkeypatch.setattr(up.subprocess, "run", lambda argv, **k: calls.append(argv) or SimpleNamespace(returncode=1 if len(calls) == 1 else 0))
    monkeypatch.setattr(up.shutil, "which", lambda n: "/bin/uv")
    assert up.install(ORIGIN, SHA_B)  # pip falha, uv funciona
    assert "--force-reinstall" in calls[0] and f"@{SHA_B}" in calls[0][-1] and calls[1][0] == "/bin/uv"
    calls.clear()
    monkeypatch.setattr(up.subprocess, "run", lambda argv, **k: calls.append(argv) or SimpleNamespace(returncode=0))
    assert up.install(ORIGIN, SHA_B) and len(calls) == 2  # reinstala o pacote e completa dependências


def test_update_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("NEXUS_UPDATE", raising=False)
    assert cli.update_mode() == "auto"
    (tmp_path / "nexus").mkdir()
    (tmp_path / "nexus" / "models.toml").write_text('[update]\nmode = "notify"\n')
    assert cli.update_mode() == "notify"
    monkeypatch.setenv("NEXUS_UPDATE", "off")
    assert cli.update_mode() == "off"
    monkeypatch.setenv("NEXUS_UPDATE", "xx")
    assert cli.update_mode() == "auto"


def test_auto_update_flow(monkeypatch):
    monkeypatch.delenv("NEXUS_UPDATED", raising=False)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(cli.updater, "due", lambda: True)
    monkeypatch.setattr(cli.updater, "mark_checked", lambda: None)
    monkeypatch.setattr(cli.updater, "available", lambda: (ORIGIN, SHA_B))
    installed, execs = [], []
    monkeypatch.setattr(cli.updater, "install", lambda o, c: installed.append(c) or True)
    monkeypatch.setattr(cli.os, "execv", lambda *a: execs.append(a))
    monkeypatch.setattr(cli, "update_mode", lambda: "notify")
    cli.auto_update()
    assert not installed  # notify só avisa
    monkeypatch.setattr(cli, "update_mode", lambda: "auto")
    cli.auto_update()
    assert installed == [SHA_B] and execs and execs[0][1][1:3] == ["-m", "nexus"]
    # falha na instalação: segue sem reiniciar
    execs.clear()
    monkeypatch.setattr(cli.updater, "install", lambda o, c: False)
    cli.auto_update()
    assert not execs
    # já reiniciado ou sem terminal: nada acontece
    monkeypatch.setenv("NEXUS_UPDATED", "1")
    installed.clear()
    cli.auto_update()
    monkeypatch.setattr(cli, "update_mode", lambda: "off")
    assert not installed and not execs
