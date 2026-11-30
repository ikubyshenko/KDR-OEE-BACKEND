"""In-memory хранилище подтверждённых категорий.

Исходные CSV не меняются. Решения мастера живут
отдельно, в памяти процесса. Хотел сделать в Redis, но 
это долго, да и не требуется по тз
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from threading import Lock


@dataclass
class OperatorDecision:
    stop_id: str
    category: str
    comment: str | None = None
    user: str | None = None

    #Работало и так, но warning было. Пофиксил через timezone
    #timestamp: datetime = field(default_factory=datetime.utcnow)

    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    def to_dict(self) -> dict:
        d = asdict(self)
        d["timestamp"] = self.timestamp.isoformat()
        return d


class DecisionStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._decisions: dict[str, OperatorDecision] = {}
        self._history: list[OperatorDecision] = []

    def save(self, stop_id: str, category: str,
             comment: str | None = None,
             user: str | None = None) -> OperatorDecision:
        with self._lock:
            d = OperatorDecision(
                stop_id=stop_id, category=category,
                comment=comment, user=user,
            )
            self._decisions[stop_id] = d
            self._history.append(d)
            return d

    def get(self, stop_id: str) -> OperatorDecision | None:
        return self._decisions.get(stop_id)

    def all(self) -> dict[str, OperatorDecision]:
        return dict(self._decisions)

    def history(self) -> list[OperatorDecision]:
        return list(self._history)

    def reset(self) -> None:
        with self._lock:
            self._decisions.clear()
            self._history.clear()


store = DecisionStore()