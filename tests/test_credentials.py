from typer.testing import CliRunner

from nexus import credentials
from nexus.cli import app


class FakeVault:
    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, value):
        self.values[service, username] = value

    def delete_password(self, service, username):
        del self.values[service, username]


def test_login_status_logout(monkeypatch):
    vault = FakeVault()
    monkeypatch.setattr(credentials, "backend", lambda: vault)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    runner = CliRunner()
    result = runner.invoke(app, ["auth", "login", "openai"], input="secret-test-value\n")
    assert result.exit_code == 0
    assert "secret-test-value" not in result.output
    assert credentials.get_api_key("openai") == "secret-test-value"
    assert "chave no cofre" in runner.invoke(app, ["auth", "status"]).output
    assert runner.invoke(app, ["auth", "logout", "openai"]).exit_code == 0
    assert credentials.get_stored_key("openai") is None


def test_environment_precedes_vault(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "environment-value")
    monkeypatch.setattr(credentials, "get_stored_key", lambda _: "vault-value")
    assert credentials.get_api_key("openai") == "environment-value"


def test_unavailable_vault_fails_without_leaking(monkeypatch):
    def unavailable():
        raise credentials.CredentialError()
    monkeypatch.setattr(credentials, "backend", unavailable)
    result = CliRunner().invoke(app, ["auth", "login", "anthropic"], input="secret-test-value\n")
    assert result.exit_code == 1
    assert "secret-test-value" not in result.output
    assert "indisponível" in result.output
