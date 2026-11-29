from actuator import app as actuator_app
from actuator.auth import token_ok
from fastapi.testclient import TestClient

TOKEN = "a" * 64


def test_health_reports_missing_token(monkeypatch):
    monkeypatch.delenv("ACTUATOR_TOKEN", raising=False)
    r = TestClient(actuator_app.app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "service": "actuator", "token_configured": False}


def test_no_configured_token_refuses_everyone(monkeypatch):
    monkeypatch.delenv("ACTUATOR_TOKEN", raising=False)
    r = TestClient(actuator_app.app).get("/whoami", headers={"Authorization": "Bearer "})
    assert r.status_code == 401


def test_short_token_counts_as_not_configured(monkeypatch):
    monkeypatch.setenv("ACTUATOR_TOKEN", "short")
    r = TestClient(actuator_app.app).get("/whoami", headers={"Authorization": "Bearer short"})
    assert r.status_code == 401


def test_right_token_passes_wrong_token_fails(monkeypatch):
    monkeypatch.setenv("ACTUATOR_TOKEN", TOKEN)
    client = TestClient(actuator_app.app)
    assert client.get("/whoami", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200
    assert client.get("/whoami", headers={"Authorization": "Bearer " + "b" * 64}).status_code == 401
    assert client.get("/whoami").status_code == 401


def test_token_ok_rejects_other_schemes():
    assert not token_ok(f"Basic {TOKEN}", TOKEN)
    assert not token_ok(TOKEN, TOKEN)
    assert token_ok(f"bearer {TOKEN}", TOKEN)
