import json

from typer.testing import CliRunner

from nexus import cli
from nexus.core import Completion, Model


def test_multi_selects_each_stage_and_passes_previous_results(monkeypatch):
    models = [Model(id="fast", provider="mock", context_window=100000, quality=0.4, latency=0),
              Model(id="quality", provider="mock", context_window=100000, quality=1, latency=1)]
    monkeypatch.setattr(cli, "catalog", lambda: models)
    calls = []
    def complete(self, model, messages, on_text=None):
        calls.append((model, messages[0]["content"]))
        return Completion(text=f"resposta-{len(calls)}")
    monkeypatch.setattr(cli.MockProvider, "complete", complete)
    result = CliRunner().invoke(cli.app, ["run", "tarefa", "--mode", "multi", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert [item[0] for item in calls] == ["fast", "quality", "quality"]
    assert "resposta-1" in calls[1][1] and "resposta-2" in calls[2][1]
    assert [stage["stage"] for stage in data["stages"]] == ["planejamento", "elaboração", "revisão"]


def test_multi_rejects_fixed_provider():
    result = CliRunner().invoke(cli.app, ["run", "tarefa", "--mode", "multi", "--provider", "mock"])
    assert result.exit_code != 0
