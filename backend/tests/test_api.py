"""Smoke tests for Phase 1 FastAPI endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_and_indices_list():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    indices = client.get("/api/indices")
    assert indices.status_code == 200
    ids = {item["id"] for item in indices.json()}
    assert ids == {"apex-india-largecap-30", "thematic-tech-15", "balanced-dividend-12"}


def test_audit_and_auto_trim_endpoints():
    audit_res = client.get("/api/indices/apex-india-largecap-30/audit")
    assert audit_res.status_code == 200
    assert audit_res.json()["breach_count"] >= 2

    trim_res = client.post("/api/indices/apex-india-largecap-30/auto-trim", json={})
    assert trim_res.status_code == 200
    data = trim_res.json()
    assert data["converged"] is True
    assert data["breaches_after"] == 0


def test_rebalance_and_corporate_action_and_risk_endpoints():
    reb = client.post(
        "/api/indices/apex-india-largecap-30/rebalance",
        json={"excluded_sectors": ["IT Services"]},
    )
    assert reb.status_code == 200
    assert reb.json()["deletions_count"] >= 4

    ca_preview = client.post("/api/corporate-actions/ca-icici-kotak-merger/preview")
    assert ca_preview.status_code == 200
    assert ca_preview.json()["continuity_delta"] < 1e-6

    risk = client.get("/api/indices/thematic-tech-15/risk")
    assert risk.status_code == 200
    assert risk.json()["hhi_score"] > 0
    assert len(risk.json()["equity_curve"]) == 52


def test_unknown_index_returns_404():
    res = client.get("/api/indices/does-not-exist")
    assert res.status_code == 404
