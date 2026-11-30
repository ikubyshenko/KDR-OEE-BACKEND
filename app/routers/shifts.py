"""Эндпоинты смен: список, OEE, остановки."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from app.deps import get_data_root
from app.schemas import OeeResponse, ShiftInfo, StopInfo
from oee import compute_oee
from fastapi import APIRouter, HTTPException
from app.deps import find_shift_dir, read_csv, parse_dt, iter_shift_dirs
from app.schemas import DowntimeCategory, DowntimeSummary, ProductionPoint, CompareRow
from app.store import store
from hybrid import classify_hybrid
from app.schemas import TimelineSegment

router = APIRouter(prefix="/api/shifts", tags=["shifts"])


def _iter_shift_dirs() -> list[Path]:
    return sorted(p.parent for p in get_data_root().rglob("shifts.csv"))


def _find_shift_dir(shift_id: str) -> Path:
    for d in _iter_shift_dirs():
        text = (d / "shifts.csv").read_text(encoding="utf-8-sig")
        for line in text.splitlines()[1:]:
            if not line.strip():
                continue
            parts = line.split(",")
            if len(parts) >= 2 and parts[1] == shift_id:
                return d
    raise HTTPException(404, f"Смена {shift_id} не найдена")


@router.get("", response_model=list[ShiftInfo])
def list_shifts() -> list[ShiftInfo]:
    """Все смены, найденные под data/."""
    out: list[ShiftInfo] = []
    for d in _iter_shift_dirs():
        text = (d / "shifts.csv").read_text(encoding="utf-8-sig")
        for line in text.splitlines()[1:]:
            if not line.strip():
                continue
            parts = line.split(",")
            if len(parts) < 3:
                continue
            out.append(ShiftInfo(
                machine_id=parts[0], shift_id=parts[1], product=parts[2],
            ))
    return out


@router.get("/{shift_id}/oee", response_model=OeeResponse)
def get_oee(shift_id: str) -> OeeResponse:
    d = _find_shift_dir(shift_id)
    # Найти machine_id по shift_id
    text = (d / "shifts.csv").read_text(encoding="utf-8-sig")
    machine_id = None
    for line in text.splitlines()[1:]:
        parts = line.split(",")
        if len(parts) >= 2 and parts[1] == shift_id:
            machine_id = parts[0]
            break
    if machine_id is None:
        raise HTTPException(404, f"Смена {shift_id} не найдена")
    try:
        r = compute_oee(d, machine_id, shift_id)
    except Exception as e:
        raise HTTPException(500, f"Ошибка расчёта OEE: {e}")
    return OeeResponse(**r.to_dict())


@router.get("/{shift_id}/stops", response_model=list[StopInfo])
def list_stops(shift_id: str) -> list[StopInfo]:
    """Все STOP-остановки с уже выполненным AI-анализом."""
    d = _find_shift_dir(shift_id)
    machine_id = None
    for line in (d / "shifts.csv").read_text(encoding="utf-8-sig").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) >= 2 and parts[1] == shift_id:
            machine_id = parts[0]
            break
    if machine_id is None:
        raise HTTPException(404, f"Смена {shift_id} не найдена")

    import csv
    def read(name: str) -> list[dict]:
        with (d / name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    states = [s for s in read("states.csv")
              if s["machine_id"] == machine_id and s["shift_id"] == shift_id]
    messages = [m for m in read("messages.csv")
                if m["machine_id"] == machine_id and m["shift_id"] == shift_id]
    notes = [n for n in read("notes.csv")
             if n["machine_id"] == machine_id and n["shift_id"] == shift_id]

    def parse(s: str) -> datetime:
        return datetime.fromisoformat(s.strip().lstrip("\ufeff"))

    out: list[StopInfo] = []
    for s in states:
        if s["state"] != "STOP":
            continue
        start = parse(s["start"])
        end = parse(s["end"])
        dur = int((end - start).total_seconds() // 60)
        msgs = [m for m in messages if start <= parse(m["time"]) < end]
        nts = [n for n in notes
               if parse(n["start"]) < end and start < parse(n["end"])]
        out.append(StopInfo(
            stop_id=s["record_id"],
            start=start.strftime("%H:%M"),
            end=end.strftime("%H:%M"),
            duration_min=dur,
            message=msgs[0]["message"] if msgs else None,
            note=nts[0]["comment"] if nts else None,
            evidence_ids=[r["record_id"] for r in (*msgs, *nts)],
        ))
    return out
#ikubyshenko
#Добавил /downtime-summary
@router.get("/{shift_id}/downtime-summary", response_model=DowntimeSummary)
def downtime_summary(shift_id: str) -> DowntimeSummary:
    """
    Минуты по категориям причин.

    Для каждой STOP-остановки берётся:
      - confirmed_category (если мастер подтвердил),
      - иначе suggested_category из AI.
    Исходные CSV не меняются. Сумма минут всегда равна stop_min.
    """
    d = find_shift_dir(shift_id)
    shifts = read_csv(d / "shifts.csv")
    shift = next((s for s in shifts if s["shift_id"] == shift_id), None)
    if shift is None:
        raise HTTPException(404, f"Смена {shift_id} не найдена")

    mid, sid = shift["machine_id"], shift_id
    states = [s for s in read_csv(d / "states.csv")
              if s["machine_id"] == mid and s["shift_id"] == sid]
    messages = [m for m in read_csv(d / "messages.csv")
                if m["machine_id"] == mid and m["shift_id"] == sid]
    notes = [n for n in read_csv(d / "notes.csv")
             if n["machine_id"] == mid and n["shift_id"] == sid]

    buckets: dict[str, dict] = {
        "Поломка": {"minutes": 0, "stops": []},
        "Переналадка": {"minutes": 0, "stops": []},
        "Ожидание сырья": {"minutes": 0, "stops": []},
        "Иное": {"minutes": 0, "stops": []},
    }

    total = 0
    for s in states:
        if s["state"] != "STOP":
            continue
        start = parse_dt(s["start"])
        end = parse_dt(s["end"])
        dur = int((end - start).total_seconds() // 60)
        total += dur

        msgs = [m for m in messages if start <= parse_dt(m["time"]) < end]
        nts = [n for n in notes
               if parse_dt(n["start"]) < end and start < parse_dt(n["end"])]
        msg_text = msgs[0]["message"] if msgs else None
        note_text = nts[0]["comment"] if nts else None
        ev_ids = [r["record_id"] for r in (*msgs, *nts)]

        decided = store.get(s["record_id"])
        if decided is not None:
            cat = decided.category
        else:
            cat = classify_hybrid(msg_text, note_text, ev_ids).category

        buckets[cat]["minutes"] += dur
        buckets[cat]["stops"].append(s["record_id"])

    return DowntimeSummary(
        shift_id=shift_id,
        total_min=total,
        by_category=[
            DowntimeCategory(category=c, minutes=v["minutes"], stops=v["stops"])
            for c, v in buckets.items()
        ],
    )

@router.get("/{shift_id}/timeline", response_model=list[TimelineSegment])
def get_timeline(shift_id: str) -> list[TimelineSegment]:
    d = find_shift_dir(shift_id)
    shifts = read_csv(d / "shifts.csv")
    shift = next(s for s in shifts if s["shift_id"] == shift_id)
    mid, sid = shift["machine_id"], shift_id
    states = [s for s in read_csv(d / "states.csv")
              if s["machine_id"] == mid and s["shift_id"] == sid]
    out: list[TimelineSegment] = []
    for s in states:
        start = parse_dt(s["start"])
        end = parse_dt(s["end"])
        out.append(TimelineSegment(
            record_id=s["record_id"],
            state=s["state"],
            start=start.strftime("%H:%M"),
            end=end.strftime("%H:%M"),
            duration_min=int((end - start).total_seconds() // 60),
        ))
    return out

@router.get("/{shift_id}/production-curve", response_model=list[ProductionPoint])
def production_curve(shift_id: str) -> list[ProductionPoint]:
    """Накопленный выпуск по времени + целевая линия (линейный план)."""
    d = find_shift_dir(shift_id)
    shifts = read_csv(d / "shifts.csv")
    shift = next(s for s in shifts if s["shift_id"] == shift_id)
    mid, sid = shift["machine_id"], shift_id
    cycles_path = d / "cycles.csv"
    if not cycles_path.exists():
        return []
    cycles = [c for c in read_csv(cycles_path)
              if c["machine_id"] == mid and c["shift_id"] == sid]
    shift_start = parse_dt(shift["start"])
    shift_end = parse_dt(shift["end"])
    total_seconds = (shift_end - shift_start).total_seconds()
    target = int(shift["target_good"])
    out: list[ProductionPoint] = []
    cumulative = 0
    for c in sorted(cycles, key=lambda x: x["end"]):
        end = parse_dt(c["end"])
        cumulative += int(c["produced"])
        elapsed = (end - shift_start).total_seconds()
        out.append(ProductionPoint(
            t_min=round(elapsed / 60, 2),
            produced=cumulative,
            target_line=round(target * elapsed / total_seconds, 1),
        ))
    return out

@router.get("/compare", response_model=list[CompareRow])
def compare_shifts() -> list[CompareRow]:
    """OEE по всем найденным сменам — для bar-chart на главной."""
    out: list[CompareRow] = []
    for d in iter_shift_dirs():
        for row in read_csv(d / "shifts.csv"):
            try:
                r = compute_oee(d, row["machine_id"], row["shift_id"])
            except Exception:
                continue
            out.append(CompareRow(
                shift_id=r.shift_id,
                machine_id=r.machine_id,
                product=r.product,
                oee=r.oee,
                availability=r.availability,
                performance=r.performance,
                quality=r.quality,
            ))
    return out

