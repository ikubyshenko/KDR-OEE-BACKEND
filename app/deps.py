"""Зависимости FastAPI: путь к data/, кеш, поиск остановок и свидетельств."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Optional
from fastapi import HTTPException


def get_data_root() -> Path:
    here = Path(__file__).resolve().parent.parent
    for c in (here / "data", here.parent / "data"):
        if c.is_dir():
            return c
    raise HTTPException(500, "data/ не найден")


def iter_shift_dirs() -> list[Path]:
    return sorted(p.parent for p in get_data_root().rglob("shifts.csv"))


def find_shift_dir(shift_id: str) -> Path:
    for d in iter_shift_dirs():
        text = (d / "shifts.csv").read_text(encoding="utf-8-sig")
        for line in text.splitlines()[1:]:
            parts = line.split(",")
            if len(parts) >= 2 and parts[1] == shift_id:
                return d
    raise HTTPException(404, f"Смена {shift_id} не найдена")


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.strip().lstrip("\ufeff"))


def find_shift_row(shift_id: str) -> dict:
    """Первая строка shifts.csv для данной смены (machine_id, product, ...)."""
    d = find_shift_dir(shift_id)
    for row in read_csv(d / "shifts.csv"):
        if row["shift_id"] == shift_id:
            return {**row, "_data_dir": str(d)}
    raise HTTPException(404, f"Смена {shift_id} не найдена")


def find_stop(stop_id: str) -> dict:
    """
    Найти STOP по record_id во всех сменах.
    Возвращает словарь с полями остановки, смены, свидетельств.
    """
    for d in iter_shift_dirs():
        shifts = read_csv(d / "shifts.csv")
        for shift in shifts:
            mid, sid = shift["machine_id"], shift["shift_id"]
            states = [s for s in read_csv(d / "states.csv")
                      if s["machine_id"] == mid and s["shift_id"] == sid]
            for s in states:
                if s["record_id"] == stop_id and s["state"] == "STOP":
                    start = parse_dt(s["start"])
                    end = parse_dt(s["end"])
                    messages = [m for m in read_csv(d / "messages.csv")
                                if m["machine_id"] == mid and m["shift_id"] == sid
                                and start <= parse_dt(m["time"]) < end]
                    notes = [n for n in read_csv(d / "notes.csv")
                             if n["machine_id"] == mid and n["shift_id"] == sid
                             and parse_dt(n["start"]) < end
                             and start < parse_dt(n["end"])]
                    return {
                        "stop": s,
                        "shift": shift,
                        "data_dir": str(d),
                        "start": start,
                        "end": end,
                        "duration_min": int((end - start).total_seconds() // 60),
                        "messages": messages,
                        "notes": notes,
                    }
    raise HTTPException(404, f"Остановка {stop_id} не найдена")