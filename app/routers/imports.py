"""
Загрузка CSV смены. Доступно только admin.
недоделано
не требуется по тз, а по логике по 1 файлу загружать неудобно
поэтому нужно делать модуль который будет распаковывать архив
и только потом парсить данные с цсв'шок. Если пройду, то доделаю.
есть готовые решения
"""
from __future__ import annotations

import csv
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.auth import require_role
from app.deps import get_data_root

router = APIRouter(prefix="/api/imports", tags=["imports"])

REQUIRED = {"shifts.csv", "states.csv", "messages.csv", "notes.csv",
            "quality.csv", "planned_breaks.csv", "cycles.csv"}


@router.post("")
async def upload_shift(
    files: list[UploadFile] = File(...),
    _: dict = Depends(require_role("admin")),
) -> dict:
    if not files:
        raise HTTPException(400, "Нет файлов")
    names = {f.filename for f in files if f.filename}
    missing = REQUIRED - names
    if missing:
        raise HTTPException(400, f"Не хватает файлов: {sorted(missing)}")

    target = get_data_root() / "imported" / "upload"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    for f in files:
        if not f.filename:
            continue
        dest = target / f.filename
        with dest.open("wb") as out:
            while chunk := await f.read(1 << 20):
                out.write(chunk)

    with (target / "shifts.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise HTTPException(400, "shifts.csv пуст")
    return {
        "shift_id": rows[0]["shift_id"],
        "path": str(target),
        "files": sorted(names),
    }