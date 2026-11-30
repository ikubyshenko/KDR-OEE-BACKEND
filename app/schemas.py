"""Схемы ответов API. Совпадают по смыслу с OeeResult и контрактом §6.6."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ShiftInfo(BaseModel):
    machine_id: str
    shift_id: str
    product: str


class OeeResponse(BaseModel):
    machine_id: str
    shift_id: str
    product: str

    planned_min: float = Field(..., description="Плановое время, минуты")
    stop_min: float = Field(..., description="Суммарные STOP, минуты")
    run_min: float = Field(..., description="Время работы, минуты")
    break_min: float = Field(..., description="Перерыв, справочно")
    no_signal_min: float = Field(0.0, description="NO_SIGNAL, справочно")
    theoretical_max: int = Field(0, description="Теоретический максимум = planned_seconds / ideal_time_per_unit_s")

    produced: int
    rejected: int
    good: int
    target_good: int
    shortfall: int

    availability: float = Field(..., ge=0, le=1)
    performance: float = Field(..., ge=0)
    quality: float = Field(..., ge=0, le=1)
    oee: float = Field(..., ge=0)

    quality_scope: str
    coverage_pct: float
    ideal_time_per_unit_s: float


class StopInfo(BaseModel):
    stop_id: str
    start: str
    end: str
    duration_min: int
    message: str | None = None
    note: str | None = None
    evidence_ids: list[str] = []


class AnalyzeResponse(BaseModel):
    event_id: str
    suggested_category: str
    explanation: str
    evidence_ids: list[str]
    confidence: float | None = None
    model_version: str | None = None
    review_status: str = "pending"
    confirmed_category: str | None = None
    method: str


# ikubyshenko
# Добавил схемы решений
class DecisionRequest(BaseModel):
    category: str = Field(..., description="Поломка | Переналадка | Ожидание сырья | Иное")
    comment: str | None = None
#    user: str | None = None
#Для RoleBased модели не нужен, используется JWT

class DecisionResponse(BaseModel):
    stop_id: str
    suggested_category: str
    confirmed_category: str | None
    method: str
    changed: bool


class DowntimeCategory(BaseModel):
    category: str
    minutes: int
    stops: list[str]


class DowntimeSummary(BaseModel):
    shift_id: str
    total_min: int
    by_category: list[DowntimeCategory]


# Создание симулятора.
class SimulationCreate(BaseModel):
    shift_id: str = Field(..., description="Смена для воспроизведения", examples=["S01"])
    speed: float = Field(
        1000.0, gt=0,
        description="Коэффициент ускорения. 1000 → смена за ~29 секунд",
        examples=[1000.0],
    )


class SimulationStatus(BaseModel):
    id: str
    shift_id: str
    machine_id: str
    speed: float
    status: str = Field(..., description="created | running | stopped | finished")
    progress_pct: float
    simulated_elapsed_s: float
    total_sim_s: float
    last_event: dict | None = None


class SimulationEventList(BaseModel):
    id: str
    events: list[dict]
    count: int
    simulated_elapsed_s: float
    status: str


class TimelineSegment(BaseModel):
    record_id: str
    state: str
    start: str
    end: str
    duration_min: int

class TimelineSegment(BaseModel):
    record_id: str
    state: str
    start: str
    end: str
    duration_min: int

class ProductionPoint(BaseModel):
    t_min: float
    produced: int
    target_line: float

class CompareRow(BaseModel):
    shift_id: str
    machine_id: str
    product: str
    oee: float
    availability: float
    performance: float
    quality: float

class TimelineSegment(BaseModel):
    record_id: str
    state: str
    start: str
    end: str
    duration_min: int

class ProductionPoint(BaseModel):
    t_min: float
    produced: int
    target_line: float

class CompareRow(BaseModel):
    shift_id: str
    machine_id: str
    product: str
    oee: float
    availability: float
    performance: float
    quality: float

#RoleBased part backend
class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, examples=["master2"])
    password: str = Field(..., min_length=6, examples=["secret123"])
    role: str = Field("master", examples=["master", "admin"])


class UserResponse(BaseModel):
    username: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str