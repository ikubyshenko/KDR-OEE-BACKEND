"""Smoke-тесты API на контрольных значениях S01."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_shifts():
    r = client.get("/api/shifts")
    assert r.status_code == 200
    ids = [s["shift_id"] for s in r.json()]
    for sid in ("S01", "S02", "S10"):
        assert sid in ids


def test_oee_s01_control_values():
    r = client.get("/api/shifts/S01/oee")
    assert r.status_code == 200
    d = r.json()
    assert d["machine_id"] == "TPA-01"
    assert d["target_good"] == 1500
    assert d["produced"] == 1440
    assert d["rejected"] == 72
    assert d["good"] == 1368
    assert d["shortfall"] == 132
    assert d["planned_min"] == 450.0
    assert d["stop_min"] == 50.0
    assert d["run_min"] == 400.0
    assert abs(d["availability"] - 0.8889) <= 0.0001
    assert abs(d["performance"] - 0.9000) <= 0.0001
    assert abs(d["quality"] - 0.9500) <= 0.0001
    assert abs(d["oee"] - 0.7600) <= 0.0001


def test_stops_s01_evidence():
    r = client.get("/api/shifts/S01/stops")
    assert r.status_code == 200
    stops = {s["stop_id"]: s for s in r.json()}
    assert "S01-D0" in stops and "S01-D2" in stops
    assert stops["S01-D0"]["evidence_ids"] == ["S01-A0", "S01-N0"]
    assert stops["S01-D2"]["evidence_ids"] == ["S01-A2", "S01-N2"]


def test_oee_s10_no_signal():
    r = client.get("/api/shifts/S10/oee")
    assert r.status_code == 200
    d = r.json()
    assert d["no_signal_min"] == 100.0
    assert d["quality_scope"] == "observed_cycles_only"


def test_unknown_shift_404():
    r = client.get("/api/shifts/S99/oee")
    assert r.status_code == 404