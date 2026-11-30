"""Эндпоинты остановок: детали, AI-анализ, решение мастера."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.auth import require_role
from app.deps import find_stop
from app.schemas import (
    AnalyzeResponse, DecisionRequest, DecisionResponse, StopInfo,
)
from app.store import store
from hybrid import classify_hybrid

router = APIRouter(prefix="/api/stops", tags=["stops"])

VALID_CATEGORIES = ["Поломка", "Переналадка", "Ожидание сырья", "Иное"]
_CANON = {c.casefold(): c for c in VALID_CATEGORIES}


def normalize_category(raw: str) -> str | None:
    return _CANON.get(raw.strip().casefold())


def _collect_evidence(info: dict) -> tuple[str | None, str | None, list[str]]:
    msg = info["messages"][0]["message"] if info["messages"] else None
    note = info["notes"][0]["comment"] if info["notes"] else None
    ids = [r["record_id"] for r in (*info["messages"], *info["notes"])]
    return msg, note, ids


def _run_analysis(stop_id: str):
    info = find_stop(stop_id)
    msg, note, ids = _collect_evidence(info)
    result = classify_hybrid(msg, note, ids)
    return info, result


def _to_analyze_response(stop_id: str, result) -> AnalyzeResponse:
    method = result.method
    version = "rule_v1" if method.startswith("rule") else "tfidf_v1"
    decided = store.get(stop_id)
    return AnalyzeResponse(
        event_id=stop_id,
        suggested_category=result.category,
        explanation=result.explanation,
        evidence_ids=result.evidence_ids,
        confidence=result.confidence,
        model_version=version,
        review_status="pending",
        confirmed_category=decided.category if decided else None,
        method=method,
    )


@router.get("/{stop_id}", response_model=StopInfo)
def get_stop(stop_id: str) -> StopInfo:
    info = find_stop(stop_id)
    msg, note, ids = _collect_evidence(info)
    return StopInfo(
        stop_id=stop_id,
        start=info["start"].strftime("%H:%M"),
        end=info["end"].strftime("%H:%M"),
        duration_min=info["duration_min"],
        message=msg,
        note=note,
        evidence_ids=ids,
    )


@router.post("/{stop_id}/analyze", response_model=AnalyzeResponse)
def analyze(stop_id: str) -> AnalyzeResponse:
    _, result = _run_analysis(stop_id)
    return _to_analyze_response(stop_id, result)


@router.post("/{stop_id}/decision", response_model=DecisionResponse)
async def decide(
    stop_id: str,
    req: DecisionRequest,
    user: dict = Depends(require_role("master", "admin")),
) -> DecisionResponse:
    canonical = normalize_category(req.category)
    if canonical is None:
        raise HTTPException(
            422,
            f"Недопустимая категория {req.category!r}; "
            f"ожидается одна из {VALID_CATEGORIES} (регистр не важен)",
        )

    _, result = _run_analysis(stop_id)
    suggested = result.category
    prev = store.get(stop_id)
    store.save(
        stop_id,
        category=canonical,
        comment=req.comment,
        user=user["username"],
    )
    changed = prev is None or prev.category != canonical
    return DecisionResponse(
        stop_id=stop_id,
        suggested_category=suggested,
        confirmed_category=canonical,
        method=result.method,
        changed=changed,
    )