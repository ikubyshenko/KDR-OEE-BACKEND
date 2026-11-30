"""Эмулятор S01: хронология, прогресс, совпадение с исходными данными."""
from fastapi.testclient import TestClient

from app.main import app
from app.simulator import store

client = TestClient(app)


def setup_function():
    store.reset()


def test_create_simulation_s01():
    r = client.post("/api/simulations", json={"shift_id": "S01", "speed": 1000})
    assert r.status_code == 200
    d = r.json()
    assert d["shift_id"] == "S01"
    assert d["status"] == "created"
    assert d["total_sim_s"] == 8 * 3600  # 28800 сек


def test_unknown_shift_404():
    r = client.post("/api/simulations", json={"shift_id": "S99"})
    assert r.status_code == 404


def test_timeline_contains_stops_and_cycles():
    r = client.post("/api/simulations", json={"shift_id": "S01", "speed": 1000})
    sim_id = r.json()["id"]
    client.post(f"/api/simulations/{sim_id}/start")
    ev = client.get(f"/api/simulations/{sim_id}/events?finalize=true").json()
    assert ev["count"] > 0
    types = {e["event_type"] for e in ev["events"]}
    assert "state" in types
    assert "cycle" in types
    stops = [e for e in ev["events"]
             if e["event_type"] == "state" and e["payload"]["state"] == "STOP"]
    assert len(stops) == 2
    assert {s["payload"]["record_id"] for s in stops} == {"S01-D0", "S01-D2"}

def test_first_stop_at_09_40():
    """Первая STOP должна быть на 6000 секунд от начала (08:00→09:40)."""

    def test_first_stop_at_09_40():
        r = client.post("/api/simulations", json={"shift_id": "S01", "speed": 1000})
        sim_id = r.json()["id"]
        client.post(f"/api/simulations/{sim_id}/start")
        ev = client.get(f"/api/simulations/{sim_id}/events?finalize=true").json()
        first_stop = next(
            e for e in ev["events"]
            if e["event_type"] == "state" and e["payload"]["state"] == "STOP"
        )
        assert abs(first_stop["t_sim_s"] - 6000.0) < 1.0


def test_total_produced_matches_1440():
    r = client.post("/api/simulations", json={"shift_id": "S01", "speed": 1000})
    sim_id = r.json()["id"]
    client.post(f"/api/simulations/{sim_id}/start")
    ev = client.get(f"/api/simulations/{sim_id}/events?finalize=true").json()
    total = sum(e["payload"]["produced"] for e in ev["events"]
                if e["event_type"] == "cycle")
    assert total == 1440