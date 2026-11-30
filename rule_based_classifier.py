"""
Прозрачный rule-based классификатор причин остановок ТПА.

Опирается только на доступные свидетельства: сообщение контроллера
и заметку мастера. Возвращает категорию, объяснение и использованные
record_id. Не меняет длительность STOP и производственные показатели.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import List, Optional


CATEGORIES = ["Поломка", "Переналадка", "Ожидание сырья", "Иное"]

# (regex, weight, category). Веса суммируются по категориям.
# Паттерны регистронезависимы (флаг re.IGNORECASE), текст нормализуется
# через lower() дополнительно — на случай нестандартных локалей.
PATTERNS: list[tuple[str, int, str]] = [
    # --- Поломка ---
    (r"падени[ея]\s+давлени", 3, "Поломка"),
    (r"\bтечь\b|\bтеч[еь]\b|утечк", 2, "Поломка"),
    (r"устранил|ремонт|заменил|неисправн|поломк", 2, "Поломка"),
    (r"ошибк|авари|сбой|отказ", 2, "Поломка"),
    (r"гидравлик|пневматик|насос|клапан|привод", 2, "Поломка"),
    (r"перегрев|температур", 1, "Поломка"),
    (r"датчик", 1, "Поломка"),
    (r"защита\s+гидронасос|сработала\s+защита", 3, "Поломка"),

    # --- Ожидание сырья ---
    (r"бункер|гранул|сырь|материал", 3, "Ожидание сырья"),
    (r"подвез|подвоз|поставк|ожидани", 2, "Ожидание сырья"),
    (r"нижн\w*\s+уровень", 3, "Ожидание сырья"),
    (r"нет\s+подачи", 3, "Ожидание сырья"),
    (r"склад", 1, "Ожидание сырья"),

    # --- Переналадка ---
    (r"переналадк|наладк|наладчик", 3, "Переналадка"),
    (r"смен[аы]\s+пресс-форм|замен[аы]\s+форм|пресс-форм", 3, "Переналадка"),
    (r"настрои|юстировк|калибровк", 1, "Переналадка"),
    (r"режим\s+настройк|поставили\s+другую\s+форму|другую\s+форму|первый\s+отлив", 3, "Переналадка"),


    # --- Иное ---
    (r"планов\w*\s+останов", 2, "Иное"),
    (r"уборк|чистк|санитарн", 2, "Иное"),
    (r"обед|перерыв|инструктаж|собрани", 2, "Иное"),
    (r"пересчитывали\s+тару|по\s+просьбе\s+отк|\bотк\b", 2, "Иное"),
    (r"остановлен\s+с\s+панели|с\s+панели", 1, "Иное"),
    (r"автоматический\s+цикл\s+прерван|цикл\s+прерван", 1, "Иное"),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), w, c) for p, w, c in PATTERNS]


@dataclass
class ClassificationResult:
    category: str
    confidence: Optional[float]
    explanation: str
    evidence_ids: List[str] = field(default_factory=list)
    method: str = "rule_based"

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize(text: Optional[str]) -> str:
    return (text or "").strip().lower()


def classify_stop(
    message: Optional[str],
    note: Optional[str],
    evidence_ids: Optional[List[str]] = None,
) -> ClassificationResult:
    """
    Классифицировать одну остановку по доступным свидетельствам.

    :param message: текст сообщения контроллера (может быть None)
    :param note: текст заметки мастера (может быть None)
    :param evidence_ids: record_id использованных свидетельств
    :return: ClassificationResult
    """
    evidence_ids = list(evidence_ids or [])
    text = " ".join(filter(None, [_normalize(message), _normalize(note)]))

    if not text:
        return ClassificationResult(
            category="Иное",
            confidence=None,
            explanation="Нет сообщения контроллера и заметки мастера — "
                        "недостаточно данных для уверенной классификации.",
            evidence_ids=evidence_ids,
            method="fallback_no_evidence",
        )

    scores = {c: 0 for c in CATEGORIES}
    hits: list[tuple[str, str, int]] = []
    for regex, weight, cat in _COMPILED:
        if regex.search(text):
            scores[cat] += weight
            hits.append((regex.pattern, cat, weight))

    total = sum(scores.values())
    if total == 0:
        return ClassificationResult(
            category="Иное",
            confidence=0.0,
            explanation="Свидетельства не совпали ни с одним известным паттерном; "
                        "требуется уточнение мастером.",
            evidence_ids=evidence_ids,
            method="rule_based_no_match",
        )

    best_cat = max(scores, key=scores.get)
    confidence = round(scores[best_cat] / total, 2)
    matched = [h[0] for h in hits if h[1] == best_cat]

    explanation = (
        f"Категория «{best_cat}» предложена по совпадению паттернов: "
        f"{', '.join(matched)}. "
        f"Использованы свидетельства: {', '.join(evidence_ids) or 'нет'}."
    )
    return ClassificationResult(
        category=best_cat,
        confidence=confidence,
        explanation=explanation,
        evidence_ids=evidence_ids,
        method="rule_based",
    )