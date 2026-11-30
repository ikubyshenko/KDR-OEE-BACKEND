"""
Гибридный классификатор: правило в приоритете, ML — как дополнение.

Правило даёт объяснимость и корректно работает на S01 без обучения.
ML подключается, когда правило не уверено, но модель доступна.
"""
from __future__ import annotations

import pathlib
from typing import List, Optional

from rule_based_classifier import (
    ClassificationResult,
    classify_stop,
)

_MODEL_PATH = pathlib.Path(__file__).parent / "model.joblib"


def _try_load_model():
    if not _MODEL_PATH.exists():
        return None
    try:
        import joblib
        return joblib.load(_MODEL_PATH)
    except Exception:
        return None


_MODEL = _try_load_model()


def get_default_classifier():
    """Вернуть функцию классификации, замкнутую на загруженную модель."""
    return lambda message, note, evidence_ids=None: classify_hybrid(
        message, note, evidence_ids, model=_MODEL
    )


def classify_hybrid(
    message: Optional[str],
    note: Optional[str],
    evidence_ids: Optional[List[str]] = None,
    *,
    model=None,
    rule_confidence_threshold: float = 0.6,
) -> ClassificationResult:
    """
    1) Если правило уверенно — вернуть его (объяснимо).
    2) Иначе, если есть ML-модель — вернуть её предсказание (method="ml_hybrid").
    3) Иначе — вернуть правило как есть (возможно, с низкой уверенностью).
    """
    rule = classify_stop(message, note, evidence_ids)

    if rule.confidence is not None and rule.confidence >= rule_confidence_threshold:
        return rule

    mdl = model if model is not None else _MODEL
    if mdl is None:
        return rule

    text = " ".join(filter(None, [(message or "").strip(),
                                  (note or "").strip()]))
    if not text:
        return rule

    try:
        pred = str(mdl.predict([text])[0])
        proba = float(max(mdl.predict_proba([text])[0]))
    except Exception:
        return rule

    return ClassificationResult(
        category=pred,
        confidence=round(proba, 2),
        explanation=(
            f"ML-модель (обучена на синтетике) предложила «{pred}»; "
            f"правило было неуверенным. Свидетельства: "
            f"{', '.join(evidence_ids or []) or 'нет'}."
        ),
        evidence_ids=list(evidence_ids or []),
        method="ml_hybrid",
    )