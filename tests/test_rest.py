from __future__ import annotations

from starlette.testclient import TestClient

from crawler_mcp import server


class DummyCrawler:
    def __init__(self, *, branch_cd: str) -> None:
        self.branch_cd = branch_cd

    def get_events(self, *, force_refresh: bool = False) -> dict:
        return {
            "branchCd": self.branch_cd,
            "force_refresh": force_refresh,
            "News": [],
            "Appreciation": [],
            "Event": [],
        }


def test_rest_get_events(monkeypatch) -> None:
    monkeypatch.setattr(server, "HyundaiEventCrawler", DummyCrawler)

    with TestClient(server.create_app()) as client:
        response = client.get("/api/events?force_refresh=true")

    assert response.status_code == 200
    assert response.json()["force_refresh"] is True


def test_rest_post_events(monkeypatch) -> None:
    monkeypatch.setattr(server, "HyundaiEventCrawler", DummyCrawler)

    with TestClient(server.create_app()) as client:
        response = client.post("/api/events", json={"force_refresh": False})

    assert response.status_code == 200
    assert response.json()["force_refresh"] is False


def test_health() -> None:
    with TestClient(server.create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
