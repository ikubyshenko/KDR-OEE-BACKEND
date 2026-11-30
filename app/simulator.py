"""
Эмулятор смены: строит хронологию событий S01 и воспроизводит её
с ускорением по запросу клиента (pull-модель, без фоновых потоков).
"""
from __future__ import annotations

import csv
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Optional


# ---------- Парсинг ----------

def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.strip().lstrip("\ufeff"))


# ---------- Модели ----------

@dataclass
class SimEvent:
    t_sim_s: float          # секунд от начала смены (симулированное время)
    wall_time: str          # ISO-таймстамп исходного события
    event_type: str         # state | cycle
    payload: dict

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SimulationRun:
    id: str
    shift_id: str
    machine_id: str
    speed: float
    status: str             # created | running | stopped | finished
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    shift_start: Optional[datetime] = None
    shift_end: Optional[datetime] = None
    timeline: list[SimEvent] = field(default_factory=list)


# ---------- Построение хронологии ----------

def build_timeline(
    data_dir: Path, machine_id: str, shift_id: str,
) -> tuple[datetime, datetime, list[SimEvent]]:
    """
    Собрать хронологию событий смены:
      * states.csv → RUN/STOP/BREAK/NO_SIGNAL как события state
      * cycles.csv → каждый завершённый цикл как событие cycle

    Возвращает (shift_start, shift_end, events), отсортированные по t_sim_s.
    """
    shifts = _read_csv(data_dir / "shifts.csv")
    shift = next(
        (s for s in shifts
         if s["machine_id"] == machine_id and s["shift_id"] == shift_id),
        None,
    )
    if shift is None:
        raise ValueError(f"Смена {machine_id}/{shift_id} не найдена в {data_dir}")

    shift_start = _parse_dt(shift["start"])
    shift_end = _parse_dt(shift["end"])

    def t_of(dt: datetime) -> float:
        return (dt - shift_start).total_seconds()

    events: list[SimEvent] = []

    # states
    for s in _read_csv(data_dir / "states.csv"):
        if s["machine_id"] != machine_id or s["shift_id"] != shift_id:
            continue
        start = _parse_dt(s["start"])
        end = _parse_dt(s["end"])
        events.append(SimEvent(
            t_sim_s=t_of(start),
            wall_time=s["start"],
            event_type="state",
            payload={
                "record_id": s["record_id"],
                "state": s["state"],
                "start": s["start"],
                "end": s["end"],
                "duration_s": int((end - start).total_seconds()),
            },
        ))

    # cycles
    cycles_path = data_dir / "cycles.csv"
    if cycles_path.exists():
        for c in _read_csv(cycles_path):
            if c["machine_id"] != machine_id or c["shift_id"] != shift_id:
                continue
            end = _parse_dt(c["end"])
            events.append(SimEvent(
                t_sim_s=t_of(end),
                wall_time=c["end"],
                event_type="cycle",
                payload={
                    "cycle_no": int(c["cycle_no"]),
                    "produced": int(c["produced"]),
                    "duration_s": int(c["duration_s"]),
                },
            ))

    events.sort(key=lambda e: e.t_sim_s)
    return shift_start, shift_end, events


# ---------- Хранилище ----------

class SimulationStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._runs: dict[str, SimulationRun] = {}

    def create(self, shift_id: str, machine_id: str, speed: float,
               shift_start: datetime, shift_end: datetime,
               timeline: list[SimEvent]) -> SimulationRun:
        with self._lock:
            run = SimulationRun(
                id=str(uuid.uuid4()),
                shift_id=shift_id,
                machine_id=machine_id,
                speed=speed,
                status="created",
                shift_start=shift_start,
                shift_end=shift_end,
                timeline=timeline,
            )
            self._runs[run.id] = run
            return run

    def get(self, sim_id: str) -> Optional[SimulationRun]:
        return self._runs.get(sim_id)

    def reset(self) -> None:
        with self._lock:
            self._runs.clear()


store = SimulationStore()