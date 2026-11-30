"""
Инвариант из §6.5 карты проекта:
  * после смены категории S01-D0 с «Поломка» на «Иное»:
      - 30 минут переходят в «Иное»,
      - 20 минут остаются в «Ожидание сырья»,
      - суммарный простой остаётся 50 минут,
      - Availability, Performance, Quality, OEE не меняются (OEE = 0.76);
  * исходные CSV не модифицируются.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store


@pytest.fixture(autouse=True)
def clean_store():
    store.reset()
    yield
    store.reset()


client = TestClient(app)


def _summary(shift_id: str) -> dict:
    r = client.get(f"/api/shifts/{shift_id}/downtime-summary")
    assert r.status_code == 200
    d = r.json()
    return {c["category"]: c["minutes"] for c in d["by_category"]}, d["total_min"]


def test_summary_before_decision():
    by_cat, total = _summary("S01")
    assert total == 50
    assert by_cat["Поломка"] == 30
    assert by_cat["Ожидание сырья"] == 20
    assert by_cat["Иное"] == 0
    assert by_cat["Переналадка"] == 0


def test_analyze_s01_d0():
    r = client.post("/api/stops/S01-D0/analyze")
    assert r.status_code == 200
    d = r.json()
    assert d["event_id"] == "S01-D0"
    assert d["suggested_category"] == "Поломка"
    assert d["evidence_ids"] == ["S01-A0", "S01-N0"]
    assert d["confirmed_category"] is None
    assert "S01-A0" in d["explanation"] or "S01-N0" in d["explanation"]


def test_decision_rejects_invalid_category():
    r = client.post("/api/stops/S01-D0/decision",
                    json={"category": "Что-то другое"})
    assert r.status_code == 422


def test_decision_changes_downtime_keeps_oee():
    # До решения
    before_oee = client.get("/api/shifts/S01/oee").json()
    by_cat_before, total_before = _summary("S01")
    assert total_before == 50
    assert by_cat_before["Поломка"] == 30
    assert by_cat_before["Иное"] == 0

    # Меняем категорию S01-D0
    r = client.post("/api/stops/S01-D0/decision",
                    json={"category": "Иное", "comment": "Мастер исправил"})
    assert r.status_code == 200
    d = r.json()
    assert d["suggested_category"] == "Поломка"
    assert d["confirmed_category"] == "Иное"
    assert d["changed"] is True

    # После решения
    by_cat_after, total_after = _summary("S01")
    assert total_after == 50
    assert by_cat_after["Поломка"] == 0
    assert by_cat_after["Иное"] == 30
    assert by_cat_after["Ожидание сырья"] == 20

    # OEE и его компоненты не меняются
    after_oee = client.get("/api/shifts/S01/oee").json()
    for key in ("availability", "performance", "quality", "oee",
                "planned_min", "stop_min", "run_min"):
        assert after_oee[key] == pytest.approx(before_oee[key], abs=1e-9), key


def test_decision_does_not_modify_csv():
    data_dir = Path(__file__).resolve().parent.parent.parent / "data" / "basic" / "S01"
    states = data_dir / "states.csv"
    before = states.read_bytes()

    client.post("/api/stops/S01-D0/decision", json={"category": "Иное"})

    after = states.read_bytes()
    assert before == after, "states.csv не должен изменяться"


def test_get_stop_details():
    r = client.get("/api/stops/S01-D2")
    assert r.status_code == 200
    d = r.json()
    assert d["stop_id"] == "S01-D2"
    assert d["duration_min"] == 20
    assert d["evidence_ids"] == ["S01-A2", "S01-N2"]