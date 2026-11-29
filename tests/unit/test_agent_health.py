from fastapi.testclient import TestClient

from nightshift_agent import server


def test_health_offline_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("NIGHTSHIFT_LLM", raising=False)
    r = TestClient(server.app).get("/health")
    assert r.status_code == 200
    assert r.json()["llm"] == "offline"


def test_forced_offline_wins_over_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("NIGHTSHIFT_LLM", "offline")
    assert server.llm_mode() == "offline"


def test_key_turns_configured_provider_on(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("NIGHTSHIFT_LLM", raising=False)
    assert server.llm_mode() in {"anthropic", "openai"}
