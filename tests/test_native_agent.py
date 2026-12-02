from pathlib import Path

import pytest

from nexus.agent import Permissions, build_system, run_agent
from nexus.core import Step, ToolCall, Usage
from nexus.tools import ToolError, default_tools, resolve


class Scripted:
    """Provedor falso que devolve passos pré-definidos e registra o que recebeu."""

    def __init__(self, steps):
        self.steps, self.seen = list(steps), []

    def step(self, model, system, messages, tools, on_text=None):
        self.seen.append(list(messages))
        return self.steps.pop(0)


def call(i, name, **args):
    return ToolCall(id=f"c{i}", name=name, args=args)


def test_agent_reads_edits_and_runs(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    provider = Scripted([
        Step(tool_calls=[call(1, "read", path="a.py")], usage=Usage(input_tokens=5, output_tokens=1)),
        Step(tool_calls=[call(2, "edit", path="a.py", old_string="x = 1", new_string="x = 2")],
             usage=Usage(input_tokens=6, output_tokens=1)),
        Step(tool_calls=[call(3, "bash", command="cat a.py")]),
        Step(text="pronto", usage=Usage(input_tokens=7, output_tokens=2)),
    ])
    asked = []
    perms = Permissions(lambda t, d: asked.append(t.name) or "always")
    new, usage = run_agent(provider, "m", tmp_path, [], "mude x", default_tools(), perms)
    assert (tmp_path / "a.py").read_text() == "x = 2\n"
    assert asked == ["edit", "bash"]
    assert new[-1]["text"] == "pronto" and usage.input_tokens == 18
    assert "x = 2" in new[-2]["results"][0]["content"]


def test_permission_denied_then_always(tmp_path):
    provider = Scripted([Step(tool_calls=[call(1, "write", path="n.txt", content="a")]),
                         Step(tool_calls=[call(2, "write", path="m.txt", content="b")]),
                         Step(tool_calls=[call(3, "write", path="o.txt", content="c")]), Step(text="ok")])
    answers = iter(["deny", "always"])
    asked = []
    perms = Permissions(lambda t, d: asked.append(1) or next(answers))
    new, _ = run_agent(provider, "m", tmp_path, [], "x", default_tools(), perms)
    assert not (tmp_path / "n.txt").exists() and new[2]["results"][0]["error"]
    assert (tmp_path / "m.txt").exists() and (tmp_path / "o.txt").exists()
    assert len(asked) == 2  # a terceira escrita não perguntou: "always" vale para a sessão


def test_mode_all_and_edits(tmp_path):
    tools = default_tools()
    perms = Permissions(lambda t, d: "deny", "edits")
    assert perms.allowed(tools["write"], "") and not perms.allowed(tools["bash"], "")
    assert Permissions(lambda t, d: "deny", "all").allowed(tools["bash"], "")
    with pytest.raises(ValueError):
        Permissions(lambda t, d: "deny", "x")


def test_tool_errors_returned_to_model(tmp_path):
    (tmp_path / "a.txt").write_text("a a")
    provider = Scripted([Step(tool_calls=[call(1, "edit", path="a.txt", old_string="a", new_string="b"),
                                          call(2, "read", path="../etc/passwd"),
                                          call(3, "nope"), call(4, "read")]), Step(text="fim")])
    new, _ = run_agent(provider, "m", tmp_path, [], "x", default_tools(), Permissions(lambda t, d: "once", "all"))
    results = new[1]["results"] if new[1]["role"] == "tool" else new[2]["results"]
    assert all(r["error"] for r in results)
    assert (tmp_path / "a.txt").read_text() == "a a"


def test_step_limit(tmp_path):
    provider = Scripted([Step(tool_calls=[call(i, "list")]) for i in range(5)])
    new, _ = run_agent(provider, "m", tmp_path, [], "x", default_tools(), Permissions(lambda t, d: "once"), max_steps=3)
    assert "Limite" in new[-1]["text"]


def test_confinement_and_search(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.py").write_text("def foo():\n    return 1\n")
    (tmp_path / ".gitignore").write_text("build/\n")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "o.py").write_text("def foo(): pass\n")
    (tmp_path / ".env").write_text("SECRET=1")
    t = default_tools()
    assert "src/m.py:1" in t["grep"].run(tmp_path, {"pattern": "def foo"}) and "build" not in t["grep"].run(tmp_path, {"pattern": "def foo"})
    assert t["glob"].run(tmp_path, {"pattern": "**/*.py"}) == "src/m.py"
    for bad in ("../x", ".env", "/etc/passwd"):
        with pytest.raises(ToolError):
            resolve(tmp_path.resolve(), bad)
    (tmp_path / "ln").symlink_to("/etc")
    with pytest.raises(ToolError):
        resolve(tmp_path.resolve(), "ln/passwd")


def test_system_includes_project_instructions(tmp_path):
    (tmp_path / "AGENTS.md").write_text("Use tabs.")
    assert "Use tabs." in build_system(Path(tmp_path))


def test_ai_classification_picks_model(monkeypatch):
    from nexus import cli
    from nexus.core import Completion, Model
    models = [Model(id="small", provider="anthropic", context_window=100000, quality=0.3, latency=0.1, cost=0.1),
              Model(id="big", provider="openai", context_window=100000, quality=0.95, latency=0.8, cost=0.9)]
    monkeypatch.setattr(cli, "catalog", lambda: models)
    answers = {}

    class Judge:
        def complete(self, model, messages, on_text=None):
            answers["judge"] = model
            return Completion(text=answers["json"])

    monkeypatch.setitem(cli.ADAPTERS, "anthropic", Judge)
    answers["json"] = '```json\n{"category":"implementation","complexity":"very_high","reason":"x"}\n```'
    assert cli.ai_route("refatore tudo", "auto", None, None).model.id == "big"
    assert answers["judge"] == "small"  # o modelo mais rápido faz a classificação
    answers["json"] = '{"category":"conversation","complexity":"trivial","reason":"x"}'
    assert cli.ai_route("oi", "auto", None, None).model.id == "small"
    answers["json"] = "lixo"
    assert cli.ai_route("x", "auto", None, None).model.id in {"small", "big"}  # fallback local
    assert cli.ai_route("x", "auto", None, "big").model.id == "big"  # --model fixa, sem classificar
