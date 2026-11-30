"""
Проверка OEE на контрольных значениях S01 из карты проекта §5.6.
Допуск: ±0.01 п.п. = ±0.0001 в долях.
"""
from pathlib import Path

import pytest

from oee import compute_oee

DATA = Path(__file__).resolve().parent.parent / "data" / "basic" / "S01"
TOL = 0.0001


@pytest.fixture(scope="module")
def s01():
    return compute_oee(DATA, "TPA-01", "S01")


def test_plan_and_counts(s01):
    assert s01.target_good == 1500
    assert s01.produced == 1440
    assert s01.rejected == 72
    assert s01.good == 1368
    assert s01.shortfall == 132


def test_time(s01):
    assert s01.planned_min == pytest.approx(450.0, abs=0.01)
    assert s01.stop_min == pytest.approx(50.0, abs=0.01)
    assert s01.run_min == pytest.approx(400.0, abs=0.01)
    # planned_breaks не вычитается повторно
    assert s01.planned_min == pytest.approx(27000 / 60, abs=0.01)


def test_indicators(s01):
    assert s01.availability == pytest.approx(0.8889, abs=TOL)
    assert s01.performance == pytest.approx(0.9000, abs=TOL)
    assert s01.quality == pytest.approx(0.9500, abs=TOL)
    assert s01.oee == pytest.approx(0.7600, abs=TOL)


def test_ideal_time_per_unit(s01):
    # ideal_cycle_s / active_cavities = 30 / 2 = 15
    assert s01.ideal_time_per_unit_s == pytest.approx(15.0, abs=0.01)


def test_quality_scope(s01):
    assert s01.quality_scope == "whole_shift"


def test_oee_is_product(s01):
    # Инвариант: OEE = A × P × Q (с точностью до округления)
    assert s01.oee == pytest.approx(
        s01.availability * s01.performance * s01.quality, abs=TOL
    )


def test_stop_min_from_states(s01):
    # STOP: 09:40–10:10 (30) + 14:00–14:20 (20) = 50
    assert s01.stop_min == pytest.approx(50.0, abs=0.01)