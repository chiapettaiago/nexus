import json

import pytest
from typer.testing import CliRunner

from nexus import cli
from nexus.core import Completion, Model
from nexus.development import apply_proposal, parse_proposal, read_files, run_test


def test_apply_and_stale_changes(tmp_path):
    target = tmp_path / "app.py"
    target.write_text("old\n")
    original = read_files(tmp_path, ["app.py"])
    proposal = parse_proposal(json.dumps({"summary": "change", "changes": [{"path": "app.py", "content": "new\n"}]}), original)
    target.write_text("user edit\n")
    with pytest.raises(ValueError):
        apply_proposal(tmp_path, proposal, original)
    assert target.read_text() == "user edit\n"
    target.write_text("old\n")
    apply_proposal(tmp_path, proposal, original)
    assert target.read_text() == "new\n"


def test_paths_and_ignore(tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    (tmp_path / ".nexusignore").write_text("secret.txt\n")
    (tmp_path / "link").symlink_to(tmp_path / "secret.txt")
    for name in ["../outside", ".env", "link", "secret.txt", ".git/config"]:
        with pytest.raises(ValueError):
            read_files(tmp_path, [name])


def test_proposal_restricts_files(tmp_path):
    allowed = read_files(tmp_path, ["new.py"])
    with pytest.raises(ValueError):
        parse_proposal('{"summary":"x","changes":[{"path":"other.py","content":"x"}]}', allowed)


def test_develop_approval_flow(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "app.py").write_text("old\n")
    monkeypatch.setattr(cli, "select", lambda *args: cli.route("x", [Model(id="test", provider="openai", context_window=100000)], "max"))
    answers = iter([Completion(text="plano"), Completion(text='{"summary":"novo","changes":[{"path":"app.py","content":"new\\n"}]}')])
    def fake_complete(*args, **kwargs):
        return next(answers), None
    monkeypatch.setattr(cli, "complete", fake_complete)
    result = CliRunner().invoke(cli.app, ["develop", "tarefa", "--file", "app.py"], input="y\ny\ny\nn\n")
    assert result.exit_code == 0, result.output
    assert (tmp_path / "app.py").read_text() == "new\n"
    assert "Diff previsto" in result.output


def test_command_is_argv_and_rejects_sudo(tmp_path):
    with pytest.raises(ValueError):
        run_test(tmp_path, ["sudo", "true"])
