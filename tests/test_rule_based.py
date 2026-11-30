"""Проверка на контрольных примерах S01 из карты проекта."""
from rule_based_classifier import classify_stop


def test_s01_d0_is_failure():
    r = classify_stop(
        message="Зафиксировано падение давления в контуре",
        note="Устранили течь, после проверки запустились.",
        evidence_ids=["S01-A0", "S01-N0"],
    )
    assert r.category == "Поломка"
    assert r.confidence is not None and r.confidence >= 0.5
    assert set(r.evidence_ids) == {"S01-A0", "S01-N0"}
    assert "S01-A0" in r.explanation and "S01-N0" in r.explanation
    assert r.method == "rule_based"


def test_s01_d2_is_material_wait():
    r = classify_stop(
        message="Нижний уровень в бункере",
        note="Гранулу подвезли только к концу остановки.",
        evidence_ids=["S01-A2", "S01-N2"],
    )
    assert r.category == "Ожидание сырья"
    assert r.confidence is not None and r.confidence >= 0.5
    assert set(r.evidence_ids) == {"S01-A2", "S01-N2"}


def test_no_evidence_returns_other_without_confidence():
    r = classify_stop(message=None, note=None, evidence_ids=[])
    assert r.category == "Иное"
    assert r.confidence is None
    assert r.method == "fallback_no_evidence"


def test_no_pattern_match_is_not_confident():
    r = classify_stop(message="что-то произошло", note=None, evidence_ids=["X"])
    assert r.category == "Иное"
    assert r.confidence == 0.0
    assert r.method == "rule_based_no_match"