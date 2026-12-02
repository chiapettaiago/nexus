import tomllib

import pytest
from typer.testing import CliRunner

from nexus import cli
from nexus import config as appconfig

runner = CliRunner()


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("NEXUS_UPDATE", raising=False)
    return tmp_path


def test_dumps_roundtrip_with_special_chars():
    data = {"models": [{"id": 'x"y\\z', "provider": "openai", "context_window": 10, "quality": 0.5,
                        "capabilities": {"coding"}, "input_price": 1.5}],
            "budget": {"session_usd": 5.0}, "update": {"mode": "off"}}
    back = tomllib.loads(appconfig.dumps(data))
    assert back["models"][0]["id"] == 'x"y\\z' and back["models"][0]["capabilities"] == ["coding"]
    assert back["budget"] == {"session_usd": 5.0} and back["update"]["mode"] == "off"


def test_models_add_remove_and_backup(isolated):
    args = ["models", "add", "m1", "--provider", "openai", "--context-window", "128000",
            "--input-price", "1", "--output-price", "2"]
    assert runner.invoke(cli.app, args).exit_code == 0
    assert runner.invoke(cli.app, args).exit_code == 0  # repetir substitui, não duplica
    path = appconfig.config_path()
    assert len(tomllib.loads(path.read_text())["models"]) == 1
    assert path.with_suffix(".toml.bak").exists() and oct(path.stat().st_mode & 0o777) == "0o600"
    out = runner.invoke(cli.app, ["models", "list"]).output
    assert "openai/m1" in out and "1.0/2.0" in out
    assert runner.invoke(cli.app, ["models", "remove", "m1"]).exit_code == 0
    assert runner.invoke(cli.app, ["models", "remove", "m1"]).exit_code == 1


def test_models_add_validation():
    bad = runner.invoke(cli.app, ["models", "add", "m", "--provider", "xxx", "--context-window", "10"])
    assert bad.exit_code == 1 and not appconfig.config_path().exists()


def test_config_set_unset_and_effects():
    assert runner.invoke(cli.app, ["config", "set", "budget.session_usd", "5"]).exit_code == 0
    assert runner.invoke(cli.app, ["config", "set", "update.mode", "NOTIFY"]).exit_code == 0
    assert cli.load_budget().session_usd == 5 and cli.update_mode() == "notify"
    for bad in (["budget.session_usd", "0"], ["budget.session_usd", "abc"], ["update.mode", "x"], ["foo.bar", "1"]):
        assert runner.invoke(cli.app, ["config", "set", *bad]).exit_code == 1
    assert "budget.session_usd = 5.0" in runner.invoke(cli.app, ["config", "show"]).output
    assert runner.invoke(cli.app, ["config", "unset", "budget.session_usd"]).exit_code == 0
    assert cli.load_budget().session_usd is None


def test_auth_login_stdin_and_env(monkeypatch):
    saved = {}
    monkeypatch.setattr(cli, "set_key", lambda provider, key: saved.update({provider: key}))
    r = runner.invoke(cli.app, ["auth", "login", "openai", "--stdin"], input="sk-teste\n")
    assert r.exit_code == 0 and saved == {"openai": "sk-teste"} and "sk-teste" not in r.output
    monkeypatch.setenv("MINHA_CHAVE", "ant-teste")
    assert runner.invoke(cli.app, ["auth", "login", "anthropic", "--from-env", "MINHA_CHAVE"]).exit_code == 0
    assert saved["anthropic"] == "ant-teste"
    assert runner.invoke(cli.app, ["auth", "login", "openai", "--from-env", "NAO_EXISTE"]).exit_code == 1
    assert runner.invoke(cli.app, ["auth", "login", "openai", "--stdin"], input="\n").exit_code == 1
    assert runner.invoke(cli.app, ["auth", "login", "openai", "--stdin", "--from-env", "X"]).exit_code != 0
