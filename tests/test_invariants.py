"""
Инвариант: классификация не должна менять длительность STOP и OEE.
Проверяем, что классификатор — чистая функция от свидетельств.
"""
from rule_based_classifier import classify_stop


def test_classification_is_pure_function():
    args = dict(
        message="Зафиксировано падение давления в контуре",
        note="Устранили течь, после проверки запустились.",
        evidence_ids=["S01-A0", "S01-N0"],
    )
    r1 = classify_stop(**args)
    r2 = classify_stop(**args)
    assert r1.to_dict() == r2.to_dict()


def test_classifier_does_not_touch_stop_duration():
    # Классификатор вообще не принимает длительность — проверяем контракт.
    import inspect
    sig = inspect.signature(classify_stop)
    assert "duration" not in sig.parameters
    assert "state" not in sig.parameters