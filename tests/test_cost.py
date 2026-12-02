import sqlite3

import pytest

from nexus import cli
from nexus.agent import Permissions, run_agent
from nexus.core import Budget, Completion, Model, Step, Store, ToolCall, Usage, estimate_cost
from nexus.tools import default_tools

PRICED = Model(id="m", provider="anthropic", context_window=1000, input_price=3.0,
               output_price=15.0, cached_input_price=0.3)


def test_estimate_cost():
    usage = Usage(input_tokens=1_000_000, output_tokens=100_000, cached_input_tokens=400_000)
    # 600k*3 + 400k*0.3 + 100k*15 = 1.8 + 0.12 + 1.5 USD
    assert estimate_cost(PRICED, usage) == pytest.approx(3.42)
    assert estimate_cost(PRICED, None) is None
    assert estimate_cost(PRICED.model_copy(update={"input_price": None}), usage) is None
    no_cache = PRICED.model_copy(update={"cached_input_price": None})
    assert estimate_cost(no_cache, usage) == pytest.approx(4.5)  # cache sem preço usa o de entrada


def test_budget_validation():
    with pytest.raises(ValueError):
        Budget(session_usd=0)
    assert Budget().session_usd is None


def test_store_cost_and_migration(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript("CREATE TABLE sessions (id TEXT PRIMARY KEY, workspace TEXT NOT NULL, created REAL NOT NULL);"
                     "CREATE TABLE usage_records (id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER, cached_input_tokens INTEGER);")
    db.commit()
    db.close()
    store = Store(path)  # banco antigo sem a coluna cost
    session = store.create("/w")
    store.add_usage(session, Usage(input_tokens=1, output_tokens=1), 0.5)
    store.add_usage(session, Usage(input_tokens=1, output_tokens=1), None)
    assert store.cost_summary(session) == (0.5, 1)
    store.close()


class Scripted:
    def __init__(self, steps):
        self.steps = list(steps)

    def step(self, model, system, messages, tools, on_text=None):
        return self.steps.pop(0)


def test_run_agent_stops_on_limit(tmp_path):
    big = Usage(input_tokens=1_000_000, output_tokens=0, cached_input_tokens=0)  # US$ 3
    provider = Scripted([Step(tool_calls=[ToolCall(id="1", name="list")], usage=big),
                         Step(text="nunca chega aqui")])
    limit = lambda used: "limite" if (estimate_cost(PRICED, used) or 0) >= 1 else None
    new, _ = run_agent(provider, "m", tmp_path, [], "x", default_tools(), Permissions(lambda t, d: "once"), limit=limit)
    assert new[-1]["role"] == "assistant" and "Interrompido: limite" in new[-1]["text"]
    assert new[-2]["role"] == "tool"  # histórico válido: toda chamada tem resultado


def test_agent_turn_enforces_session_budget(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "catalog", lambda: [PRICED])
    store = Store(tmp_path / "s.db")
    session = store.create(str(tmp_path))
    store.add_usage(session, Usage(input_tokens=1, output_tokens=1), 2.0)
    called = []
    monkeypatch.setattr(cli, "run_agent", lambda *a, **k: called.append(1))
    cli.agent_turn("oi", session, store, "auto", None, None, Permissions(lambda t, d: "once"), Budget(session_usd=1.0))
    assert not called  # esgotado: nem chama o modelo

    class P:
        def step(self, *a, **k):
            return Step(text="ok", usage=Usage(input_tokens=1_000_000, output_tokens=0, cached_input_tokens=0))

    monkeypatch.setattr(cli, "run_agent", run_agent)
    monkeypatch.setitem(cli.ADAPTERS, "anthropic", P)
    cli.agent_turn("oi", session, store, "auto", None, None, Permissions(lambda t, d: "once"), Budget(session_usd=100))
    assert store.cost_summary(session)[0] == pytest.approx(5.0)  # 2 + 3
    store.close()


def test_load_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert cli.load_budget() == Budget()
    (tmp_path / "nexus").mkdir()
    (tmp_path / "nexus" / "models.toml").write_text("[budget]\nsession_usd = 5\nrequest_usd = 0.5\n")
    assert cli.load_budget() == Budget(session_usd=5, request_usd=0.5)
    assert Completion(text="x")  # usa o import
