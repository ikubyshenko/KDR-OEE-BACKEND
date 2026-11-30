"""
Консольный расчёт OEE на реальных CSV.

Запуск:
    python analyze_oee.py --data-dir data/basic/S01
    python analyze_oee.py --all
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from oee import OeeResult, compute_oee


# Контрольные значения S01 из карты проекта §5.6
EXPECTED_S01 = {
    "target_good": 1500,
    "produced": 1440,
    "rejected": 72,
    "good": 1368,
    "shortfall": 132,
    "planned_min": 450.0,
    "stop_min": 50.0,
    "run_min": 400.0,
    "availability": 0.8889,
    "performance": 0.9000,
    "quality": 0.9500,
    "oee": 0.7600,
}
TOL = 0.0001  # ±0.01 п.п. = 0.0001 в долях


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def _check(actual, expected, label: str, tol: float = TOL) -> bool:
    if isinstance(expected, int) and isinstance(actual, int):
        ok = actual == expected
    else:
        ok = abs(float(actual) - float(expected)) <= tol
    mark = "OK" if ok else "FAIL"
    print(f"    контроль {label}: ожидалось {expected}, получено {actual} → {mark}")
    return ok


def print_result(r: OeeResult, verify: bool) -> int:
    print(f"=== {r.machine_id} / {r.shift_id}  ({r.product}) ===")
    print("  Время:")
    print(f"    Плановое время:      {r.planned_min:7.1f} мин")
    print(f"    Время остановок:     {r.stop_min:7.1f} мин")
    print(f"    Время работы:        {r.run_min:7.1f} мин")
    print(f"    Перерыв (справ.):    {r.break_min:7.1f} мин")
    if r.no_signal_min:
        print(f"    NO_SIGNAL:           {r.no_signal_min:7.1f} мин")
    print("  Выпуск:")
    print(f"    План годных:         {r.target_good:7d} шт")
    print(f"    Общий выпуск:        {r.produced:7d} шт")
    print(f"    Брак:                {r.rejected:7d} шт")
    print(f"    Годный выпуск:       {r.good:7d} шт")
    print(f"    Недовыпуск:          {r.shortfall:7d} шт")
    print(f"    quality.scope:       {r.quality_scope}")
    print(f"    coverage:            {r.coverage_pct:5.1f}%")
    print("  Показатели:")
    print(f"    Availability:        {_fmt_pct(r.availability)}")
    print(f"    Performance:         {_fmt_pct(r.performance)}")
    print(f"    Quality:             {_fmt_pct(r.quality)}")
    print(f"    OEE:                 {_fmt_pct(r.oee)}")
    print(f"    ideal_time/unit:     {r.ideal_time_per_unit_s:.2f} с")

    failures = 0
    if verify:
        print("  Контроль (S01):")
        for key in ("target_good", "produced", "rejected", "good", "shortfall",
                    "planned_min", "stop_min", "run_min",
                    "availability", "performance", "quality", "oee"):
            if not _check(getattr(r, key), EXPECTED_S01[key], key):
                failures += 1
    print()
    return failures


def find_data_dir(explicit: Optional[str]) -> Path:
    if explicit:
        p = Path(explicit).resolve()
        if not (p / "shifts.csv").exists():
            sys.exit(f"В {p} нет shifts.csv")
        return p
    here = Path(__file__).resolve().parent
    for c in (here / "data" / "basic" / "S01",
              here.parent / "data" / "basic" / "S01",
              here.parent / "basic" / "S01",
              here / "S01"):
        if (c / "shifts.csv").exists():
            return c
    sys.exit("Не нашёл S01. Укажите --data-dir или --all")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--machine-id", default=None)
    ap.add_argument("--shift-id", default=None)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()

    if args.all:
        here = Path(__file__).resolve().parent
        data_root = next(
            (r for r in (here / "data", here.parent / "data") if r.is_dir()),
            None,
        )
        if not data_root:
            sys.exit("Не нашёл data/")
        dirs = sorted(p.parent for p in data_root.rglob("shifts.csv"))
        total_fail = 0
        total = 0
        for d in dirs:
            for s in (d / "shifts.csv").read_text(encoding="utf-8-sig").splitlines()[1:]:
                if not s.strip():
                    continue
                mid, sid = s.split(",")[0], s.split(",")[1]
                total += 1
                try:
                    r = compute_oee(d, mid, sid)
                except Exception as e:
                    print(f"[{mid}/{sid}] ошибка: {e}")
                    continue
                verify = (mid == "TPA-01" and sid == "S01")
                total_fail += print_result(r, verify)
        print("=" * 60)
        print(f"Обработано смен: {total}; провалов контроля: {total_fail}")
        sys.exit(0 if total_fail == 0 else 1)

    data_dir = find_data_dir(args.data_dir)
    r = compute_oee(data_dir, args.machine_id, args.shift_id)
    failures = print_result(
        r, verify=(r.machine_id == "TPA-01" and r.shift_id == "S01")
    )
    print("=" * 60)
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()