"""
Прогон ML-классификатора на реальных CSV одной или нескольких смен.
Работает хрен пойми как, но работает, добиваю (6:10 утра на момент коммита)

Запуск одной смены:
    python analyze.py --data-dir data/basic/S01

Запуск всех смен, найденных в data/:
    python analyze.py --all

Автоопределение:
    python analyze.py
    (ищет data/basic/S01, ../data/basic/S01 и т.п.)
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

from hybrid import classify_hybrid


# Ожидания по карте проекта. Ключ — (machine_id, shift_id).
# Для S02–S10 ожиданий нет — они просто не получают вердикт OK/FAIL.
EXPECTED_BY_KEY: dict[tuple[str, str], dict[str, str]] = {
    ("TPA-01", "S01"): {
        "S01-D0": "Поломка",
        "S01-D2": "Ожидание сырья",
    },
}


# ---------- Поиск данных ----------

def find_data_dir(explicit: Optional[str]) -> Path:
    if explicit:
        p = Path(explicit).resolve()
        if not p.is_dir():
            sys.exit(f"Путь не существует: {p}")
        if not (p / "shifts.csv").exists():
            sys.exit(f"В {p} нет shifts.csv")
        return p

    here = Path(__file__).resolve().parent
    candidates = [
        here / "data" / "basic" / "S01",
        here.parent / "data" / "basic" / "S01",
        here.parent / "basic" / "S01",
        here / "S01",
    ]
    for c in candidates:
        if (c / "shifts.csv").exists():
            return c
    sys.exit(
        "Не нашёл папку с CSV. Передайте путь явно:\n"
        "  python analyze.py --data-dir <путь_до_смены>\n"
        "  python analyze.py --all"
    )


def iter_shift_dirs(data_root: Path) -> list[Path]:
    #Все подпапки под data_root, где есть shifts.csv.
    return sorted(p.parent for p in data_root.rglob("shifts.csv"))


# ---------- Парсинг ----------

def parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.strip().lstrip("\ufeff"))


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def overlaps(a_start: datetime, a_end: datetime,
             b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


# ---------- Анализ одной смены ----------

def analyze_shift(data_dir: Path,
                  machine_id: Optional[str] = None,
                  shift_id: Optional[str] = None) -> tuple[str, str, int, int]:
    """
    Проанализировать одну смену из папки data_dir.
    Если machine_id/shift_id не заданы — берётся первая строка shifts.csv.
    Возвращает (machine_id, shift_id, всего_stops, провалов_контроля).
    """
    shifts = read_csv(data_dir / "shifts.csv")
    if not shifts:
        print(f"[{data_dir.name}] shifts.csv пуст — пропуск")
        return "", "", 0, 0

    # Выбрать нужную строку смены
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
            print(f"[{data_dir.name}] нет смены {machine_id}/{shift_id} — пропуск")
            return "", "", 0, 0

    machine_id = shift["machine_id"]
    shift_id = shift["shift_id"]

    states = read_csv(data_dir / "states.csv")
    messages = read_csv(data_dir / "messages.csv")
    notes = read_csv(data_dir / "notes.csv")
    quality_path = data_dir / "quality.csv"
    quality = read_csv(quality_path) if quality_path.exists() else []

    def filt(rows: Iterable[dict]) -> list[dict]:
        return [r for r in rows
                if r["machine_id"] == machine_id and r["shift_id"] == shift_id]

    states = filt(states)
    messages = filt(messages)
    notes = filt(notes)
    q_rows = filt(quality)

    print(f"=== {machine_id} / {shift_id}  ({data_dir}) ===")
    print(f"  изделие={shift['product']}  "
          f"план годных={shift['target_good']}  "
          f"ideal_cycle_s={shift['ideal_cycle_s']}  "
          f"active_cavities={shift['active_cavities']}")
    if q_rows:
        q = q_rows[0]
        print(f"  качество: produced={q['produced']}  rejected={q['rejected']}  "
              f"scope={q['scope']}")

    stops = [s for s in states if s["state"] == "STOP"]
    print(f"  STOP-остановок: {len(stops)}\n")

    expected_map = EXPECTED_BY_KEY.get((machine_id, shift_id), {})
    failures = 0

    for stop in stops:
        stop_id = stop["record_id"]
        start = parse_dt(stop["start"])
        end = parse_dt(stop["end"])
        duration_min = int((end - start).total_seconds() // 60)

        msgs = [m for m in messages
                if overlaps(parse_dt(m["time"]), parse_dt(m["time"]), start, end)]
        nts = [n for n in notes
               if overlaps(parse_dt(n["start"]), parse_dt(n["end"]), start, end)]

        msg_text = msgs[0]["message"] if msgs else None
        note_text = nts[0]["comment"] if nts else None
        evidence = [r["record_id"] for r in (*msgs, *nts)]

        result = classify_hybrid(msg_text, note_text, evidence)

        print(f"── {stop_id}  {start.strftime('%H:%M')}–{end.strftime('%H:%M')} "
              f"({duration_min} мин) ──")
        print(f"  сообщение: {msg_text if msg_text else '—'}")
        print(f"  заметка:   {note_text if note_text else '—'}")
        print(f"  → {result.category}  (conf={result.confidence}, "
              f"method={result.method})")
        print(f"    evidence: {result.evidence_ids}")

        expected = expected_map.get(stop_id)
        if expected is not None:
            ok = result.category == expected
            print(f"    контроль: ожидалось «{expected}» → {'OK' if ok else 'FAIL'}")
            if not ok:
                failures += 1
        print()

    return machine_id, shift_id, len(stops), failures


# ---------- main ----------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=None,
                    help="Путь к папке одной смены с CSV")
    ap.add_argument("--machine-id", default=None,
                    help="machine_id (например, TPA-02); по умолчанию — первая строка shifts.csv")
    ap.add_argument("--shift-id", default=None,
                    help="shift_id (например, S02); по умолчанию — первая строка shifts.csv")
    ap.add_argument("--all", action="store_true",
                    help="Обойти все подпапки с shifts.csv под data/")
    args = ap.parse_args()

    if args.all:
        here = Path(__file__).resolve().parent
        roots = [here / "data", here.parent / "data"]
        data_root = next((r for r in roots if r.is_dir()), None)
        if data_root is None:
            sys.exit("Не нашёл папку data/ для --all")
        dirs = iter_shift_dirs(data_root)
        if not dirs:
            sys.exit(f"В {data_root} нет подпапок с shifts.csv")

        total_fail = 0
        total_shifts = 0
        for d in dirs:
            # В одной папке может быть несколько строк shifts.csv
            # (несколько станков/смен в одном наборе) — обходим все.
            shifts = read_csv(d / "shifts.csv")
            for s in shifts:
                total_shifts += 1
                _, _, _, fail = analyze_shift(d, s["machine_id"], s["shift_id"])
                total_fail += fail
        print("=" * 60)
        print(f"Обработано смен: {total_shifts}; провалов контроля: {total_fail}")
        sys.exit(0 if total_fail == 0 else 1)

    data_dir = find_data_dir(args.data_dir)
    _, _, _, failures = analyze_shift(data_dir, args.machine_id, args.shift_id)
    print("=" * 60)
    if failures == 0:
        print("Итог: контрольные остановки классифицированы верно "
              "(или для смены нет ожиданий).")
        sys.exit(0)
    print(f"Итог: {failures} остановок не совпали с ожиданием.")
    sys.exit(1)


if __name__ == "__main__":
    main()