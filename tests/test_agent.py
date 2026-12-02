from nexus import cli


def test_agent_auto_and_safe_arguments(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/codex" if name == "codex" else None)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True)
    calls = []
    monkeypatch.setattr(cli.subprocess, "call", lambda args, cwd: calls.append((args, cwd)) or 0)
    assert cli.launch_agent("implemente $(comando)") == 0
    assert calls[0][0][-2:] == ["--", "implemente $(comando)"]
    assert calls[0][1] == tmp_path
    assert "workspace-write" in calls[0][0]


def test_agent_claude_and_missing_terminal(monkeypatch):
    import pytest
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/claude" if name == "claude" else None)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False)
    with pytest.raises(ValueError, match="terminal interativo"):
        cli.launch_agent("corrija", "claude")
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True)
    calls = []
    monkeypatch.setattr(cli, "get_api_key", lambda provider: "test-key")
    monkeypatch.setattr(cli.subprocess, "call", lambda args, cwd, env: calls.append((args, env)) or 0)
    assert cli.launch_agent("corrija", "claude") == 0
    assert calls[0][0][-2:] == ["--", "corrija"]
    assert calls[0][1]["ANTHROPIC_API_KEY"] == "test-key"
    assert "default" in calls[0][0]
