"""
Расчёт OEE по данным смены.

Формулы из KDR_OEE_Hackathon.pdf §5:
  Availability = Run Time / Planned Production Time
  Performance  = (Ideal Cycle Time × Total Count) / Run Time
  Quality      = Good Count / Total Count
  OEE          = Availability × Performance × Quality

Идеальное время на изделие = ideal_cycle_s / active_cavities
(в S01: 30 / 2 = 15 с → Performance = 90%).

Инварианты (карта проекта §4.3, §5):
  * planned_breaks не вычитаются повторно: planned_seconds уже учитывает перерыв.
  * Длительность STOP считается по границам states.csv, а не по заметкам.
  * NO_SIGNAL не относится ни к работе, ни к остановке — покрытие показываем отдельно.
  * quality.scope: whole_shift → produced/rejected из quality.csv целиком;
    observed_cycles_only → качество считается только по наблюдённым циклам,
    это помечается в результате.
  * cycles.csv не суммируется с quality.csv как два независимых источника выпуска.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional


# ---------- Парсинг ----------

def _parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.strip().lstrip("\ufeff"))


def _read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---------- Результат ----------

@dataclass
class OeeResult:
    machine_id: str
    shift_id: str
    product: str

    # Время, минуты
    planned_min: float
    stop_min: float
    run_min: float
    break_min: float            # справочно, в planned_min уже учтён
    no_signal_min: float        # справочно, не входит в stop_min

    # Выпуск, штуки
    produced: int               # общий выпуск
    rejected: int
    good: int                   # produced − rejected
    target_good: int
    shortfall: int              # target_good − good (может быть отрицательным)

    # Показатели, доли 0..1
    availability: float
    performance: float
    quality: float
    oee: float

    # Служебное
    quality_scope: str          # whole_shift | observed_cycles_only
    coverage_pct: float         # (run + stop) / planned * 100
    ideal_time_per_unit_s: float
    theoretical_max: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


# ---------- Основной расчёт ----------

def compute_oee(
    data_dir: Path,
    machine_id: Optional[str] = None,
    shift_id: Optional[str] = None,
) -> OeeResult:
    shifts = _read_csv(data_dir / "shifts.csv")
    if not shifts:
        raise ValueError(f"{data_dir}: shifts.csv пуст")

    if machine_id is None and shift_id is None:
        shift = shifts[0]
    else:
        shift = next(
            (s for s in shifts
             if (machine_id is None or s["machine_id"] == machine_id)
             and (shift_id is None or s["shift_id"] == shift_id)),
            None,
        )
        if shift is None:
            raise ValueError(
                f"{data_dir}: нет смены {machine_id}/{shift_id}"
            )

    machine_id = shift["machine_id"]
    shift_id = shift["shift_id"]

    def filt(rows: Iterable[dict]) -> list[dict]:
        return [r for r in rows
                if r["machine_id"] == machine_id and r["shift_id"] == shift_id]

    states = filt(_read_csv(data_dir / "states.csv"))
    breaks = filt(_read_csv(data_dir / "planned_breaks.csv"))
    quality_rows = filt(_read_csv(data_dir / "quality.csv"))

    if not quality_rows:
        raise ValueError(
            f"{data_dir}: quality.csv без строки для {machine_id}/{shift_id}"
        )
    quality_row = quality_rows[0]

    # ----- Время -----
    planned_seconds = float(shift["planned_seconds"])
    planned_min = planned_seconds / 60.0

    stop_min = 0.0
    no_signal_min = 0.0
    for s in states:
        dur = (_parse_dt(s["end"]) - _parse_dt(s["start"])).total_seconds() / 60.0
        if s["state"] == "STOP":
            stop_min += dur
        elif s["state"] == "NO_SIGNAL":
            no_signal_min += dur
        # RUN и BREAK не влияют на stop_min; BREAK уже учтён в planned_seconds

    break_min = 0.0
    for b in breaks:
        break_min += (_parse_dt(b["end"]) - _parse_dt(b["start"])).total_seconds() / 60.0

    run_min = planned_min - stop_min
    if run_min < 0:
        run_min = 0.0

    # ----- Выпуск и качество -----
    produced = int(quality_row["produced"])
    rejected = int(quality_row["rejected"])
    good = produced - rejected
    target_good = int(shift["target_good"])
    shortfall = target_good - good

    quality_scope = quality_row.get("scope", "whole_shift")

    # ----- Идеальное время на изделие -----
    ideal_cycle_s = float(shift["ideal_cycle_s"])
    active_cavities = float(shift["active_cavities"]) or 1.0
    ideal_time_per_unit_s = ideal_cycle_s / active_cavities

    # ----- Показатели -----
    # Availability: run / planned
    availability = (run_min * 60.0) / planned_seconds if planned_seconds > 0 else 0.0

    # Performance: (ideal_time_per_unit_s × produced) / run_time_s
    run_seconds = run_min * 60.0
    performance = (
        (ideal_time_per_unit_s * produced) / run_seconds
        if run_seconds > 0 else 0.0
    )

    # Quality: good / produced
    quality = good / produced if produced > 0 else 0.0

    oee = availability * performance * quality

    # ----- Покрытие данными -----
    observed_min = run_min + stop_min
    coverage_pct = (observed_min / planned_min * 100.0) if planned_min > 0 else 0.0

    return OeeResult(
        machine_id=machine_id,
        shift_id=shift_id,
        product=shift["product"],
        planned_min=round(planned_min, 2),
        stop_min=round(stop_min, 2),
        run_min=round(run_min, 2),
        break_min=round(break_min, 2),
        no_signal_min=round(no_signal_min, 2),
        produced=produced,
        rejected=rejected,
        good=good,
        target_good=target_good,
        shortfall=shortfall,
        availability=round(availability, 4),
        performance=round(performance, 4),
        quality=round(quality, 4),
        oee=round(oee, 4),
        quality_scope=quality_scope,
        coverage_pct=round(coverage_pct, 2),
        ideal_time_per_unit_s=round(ideal_time_per_unit_s, 2),
    )