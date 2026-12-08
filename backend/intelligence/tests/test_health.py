from fastapi.testclient import TestClient

from intelligence.app import app


def test_health_reports_ok_and_version():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert isinstance(body["version"], str)
    assert isinstance(body["components"], dict)
