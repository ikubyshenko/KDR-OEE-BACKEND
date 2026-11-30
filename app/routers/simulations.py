"""Эмулятор смены: создание запуска, старт/стоп, поток событий."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.deps import find_shift_dir, read_csv
from app.schemas import (
    SimulationCreate, SimulationStatus, SimulationEventList,
)
from app.simulator import SimulationRun, build_timeline, store

router = APIRouter(prefix="/api/simulations", tags=["simulations"])


def _find_shift_row(shift_id: str) -> dict:
    d = find_shift_dir(shift_id)
    for row in read_csv(d / "shifts.csv"):
        if row["shift_id"] == shift_id:
            return {**row, "_data_dir": str(d)}
    raise HTTPException(404, f"Смена {shift_id} не найдена")


def _status(run: SimulationRun) -> SimulationStatus:
    now = datetime.now(timezone.utc)
    simulated_elapsed = 0.0
    if run.started_at:
        end = run.stopped_at or now
        real_elapsed = (end - run.started_at).total_seconds()
        simulated_elapsed = real_elapsed * run.speed

    total_sim = (run.shift_end - run.shift_start).total_seconds()
    progress = min(100.0, simulated_elapsed / total_sim * 100) if total_sim else 0.0

    last_event = None
    for e in run.timeline:
        if e.t_sim_s <= simulated_elapsed:
            last_event = e.to_dict()
        else:
            break

    return SimulationStatus(
        id=run.id,
        shift_id=run.shift_id,
        machine_id=run.machine_id,
        speed=run.speed,
        status=run.status,
        progress_pct=round(progress, 2),
        simulated_elapsed_s=round(simulated_elapsed, 1),
        total_sim_s=round(total_sim, 1),
        last_event=last_event,
    )


@router.post("", response_model=SimulationStatus)
def create_simulation(req: SimulationCreate) -> SimulationStatus:
    row = _find_shift_row(req.shift_id)
    d = row["_data_dir"]
    from pathlib import Path
    try:
        start, end, timeline = build_timeline(
            Path(d), row["machine_id"], row["shift_id"],
        )
    except ValueError as e:
        raise HTTPException(400, str(e))

    run = store.create(
        shift_id=row["shift_id"],
        machine_id=row["machine_id"],
        speed=req.speed,
        shift_start=start,
        shift_end=end,
        timeline=timeline,
    )
    return _status(run)


@router.post("/{sim_id}/start", response_model=SimulationStatus)
def start_simulation(sim_id: str) -> SimulationStatus:
    run = store.get(sim_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")
    if run.status == "running":
        return _status(run)
    if run.status == "finished":
        raise HTTPException(400, "Запуск уже завершён")
    run.status = "running"
    run.started_at = datetime.now(timezone.utc)
    run.stopped_at = None
    return _status(run)


@router.post("/{sim_id}/stop", response_model=SimulationStatus)
def stop_simulation(sim_id: str) -> SimulationStatus:
    run = store.get(sim_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")
    if run.status in ("stopped", "finished"):
        return _status(run)
    run.status = "stopped"
    run.stopped_at = datetime.now(timezone.utc)
    return _status(run)


@router.get("/{sim_id}", response_model=SimulationStatus)
def get_status(sim_id: str) -> SimulationStatus:
    run = store.get(sim_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")
    # Если всё воспроизведено — помечаем finished
    if run.status == "running":
        st = _status(run)
        if st.progress_pct >= 100.0:
            run.status = "finished"
            st.status = "finished"
        return st
    return _status(run)


@router.get("/{sim_id}/events", response_model=SimulationEventList)
def get_events(sim_id: str, finalize: bool = False) -> SimulationEventList:
    run = store.get(sim_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")

    if run.status == "created":
        return SimulationEventList(id=sim_id, events=[], count=0,
                                   simulated_elapsed_s=0.0, status="created")

    now = datetime.now(timezone.utc)
    end = run.stopped_at or now
    real_elapsed = (end - run.started_at).total_seconds() if run.started_at else 0.0
    simulated_elapsed = real_elapsed * run.speed

    if finalize:
        simulated_elapsed = (run.shift_end - run.shift_start).total_seconds()

    events = [e.to_dict() for e in run.timeline if e.t_sim_s <= simulated_elapsed]
    return SimulationEventList(
        id=sim_id,
        events=events,
        count=len(events),
        simulated_elapsed_s=round(simulated_elapsed, 1),
        status=run.status,
    )
#Хотфикс. На х1 000 000 у меня тесты улетали настолько что перелетали через STOP и ЦИКЛЫ

@router.get("/{sim_id}/events", response_model=SimulationEventList)
def get_events(sim_id: str, finalize: bool = False) -> SimulationEventList:
    run = store.get(sim_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")

    if run.status == "created":
        return SimulationEventList(id=sim_id, events=[], count=0,
                                   simulated_elapsed_s=0.0, status="created")

    now = datetime.now(timezone.utc)
    end = run.stopped_at or now
    real_elapsed = (end - run.started_at).total_seconds() if run.started_at else 0.0
    simulated_elapsed = real_elapsed * run.speed

    # finalize=true → считаем, что смена проиграна до конца
    if finalize:
        simulated_elapsed = max(simulated_elapsed,
                                (run.shift_end - run.shift_start).total_seconds())

    events = [e.to_dict() for e in run.timeline if e.t_sim_s <= simulated_elapsed]
    return SimulationEventList(
        id=sim_id,
        events=events,
        count=len(events),
        simulated_elapsed_s=round(simulated_elapsed, 1),
        status=run.status,
    )

@router.get("/{sim_id}/oee-so-far")
def oee_so_far(sim_id: str) -> dict:
    """Приблизительный OEE по уже прошедшим событиям."""
    run = store.get(sim_id)
    if run is None:
        raise HTTPException(404, "Запуск не найден")
    if run.status == "created":
        return {"progress_pct": 0, "availability": 0, "performance": 0,
                "quality": 0, "oee": 0, "produced": 0, "stop_min": 0}
    now = datetime.now(timezone.utc)
    end = run.stopped_at or now
    real_elapsed = (end - run.started_at).total_seconds() if run.started_at else 0.0
    sim_elapsed = real_elapsed * run.speed

    run_s = stop_s = 0.0
    produced = 0
    for e in run.timeline:
        if e.t_sim_s > sim_elapsed:
            break
        if e.event_type == "state":
            dur = e.payload["duration_s"]
            # берём только часть, успевшую произойти
            remaining = max(0.0, sim_elapsed - e.t_sim_s)
            actual = min(dur, remaining) if remaining < dur else dur
            if e.payload["state"] == "RUN":
                run_s += actual
            elif e.payload["state"] == "STOP":
                stop_s += actual
        elif e.event_type == "cycle":
            produced += e.payload["produced"]

    planned = (run.shift_end - run.shift_start).total_seconds()
    availability = run_s / planned if planned else 0
    ideal = 15.0 if run.machine_id == "TPA-01" else 6.0
    performance = (ideal * produced / run_s) if run_s else 0
    quality = 0.95 if produced > 0 else 0  # упрощение: среднее качество
    oee = availability * min(performance, 1) * quality
    return {
        "progress_pct": round(sim_elapsed / planned * 100, 1),
        "availability": round(availability, 4),
        "performance": round(min(performance, 1), 4),
        "quality": round(quality, 4),
        "oee": round(oee, 4),
        "produced": produced,
        "stop_min": round(stop_s / 60, 1),
    }