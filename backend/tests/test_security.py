from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_password_cross_site_and_limit(monkeypatch):
    monkeypatch.setattr(settings, "app_password", "correct-horse-battery")
    monkeypatch.setattr(settings, "hourly_limit", 1)
    client, auth = TestClient(app), ("any", "correct-horse-battery")
    assert client.get("/api/demo/customers").status_code == 401
    assert client.post("/api/executions/x/approve", auth=("a", "wrong")).status_code == 401
    blocked = client.post("/api/executions/x/approve", auth=auth, headers={"Sec-Fetch-Site": "cross-site"})
    assert blocked.status_code == 403
    assert client.post("/api/chat", auth=auth, json={}).status_code != 429
    assert client.post("/api/chat", auth=auth, json={}).status_code == 429
