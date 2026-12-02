from nexus.core import Model, Store, classify, route


def test_classification():
    assert classify("Corrija este bug").category == "bugfix"
    assert classify("Implemente a função").requires_file_access


def test_routing_unknown_cost_is_not_free():
    models = [Model(id="unknown", provider="mock", context_window=1000, cost=None),
              Model(id="cheap", provider="mock", context_window=1000, cost=0)]
    assert route("oi", models, "eco").model.id == "cheap"


def test_context_filter():
    import pytest
    with pytest.raises(ValueError):
        route("long text", [Model(id="tiny", provider="mock", context_window=1)])


def test_sessions(tmp_path):
    store = Store(tmp_path / "test.db")
    session = store.create("/workspace")
    store.add(session, "user", "olá")
    assert store.messages(session) == [{"role": "user", "content": "olá"}]
    assert store.delete(session)
    assert store.messages(session) == []
    store.close()


def test_code_text_uses_coding_specialty():
    assert classify("Gere um exemplo de código em Python").category == "code_generation"
    assert not classify("Gere um exemplo de código em Python").requires_file_access
    models = [Model(id="general", provider="mock", context_window=1000),
              Model(id="code", provider="mock", context_window=1000, capabilities={"coding"})]
    assert route("Gere um exemplo de código em Python", models).model.id == "code"
