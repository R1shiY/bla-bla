from typing import Optional, List
from pydantic import BaseModel, Field
from datetime import datetime

# Assignment DTOs
class AssignmentCreate(BaseModel):
    title: str
    due_date: datetime
    course: Optional[str] = None
    estimated_duration_minutes: Optional[int] = Field(default=None, gt=0)


class AssignmentUpdate(BaseModel):
    title: Optional[str] = None
    due_date: Optional[datetime] = None
    course: Optional[str] = None
    estimated_duration_minutes: Optional[int] = Field(default=None, gt=0)
    is_completed: Optional[bool] = None


class AssignmentOut(BaseModel):
    id: int
    title: str
    due_date: datetime
    course: Optional[str]
    estimated_duration_minutes: Optional[int]
    is_completed: bool

    class Config:
        from_attributes = True


# Session DTOs
class SessionStart(BaseModel):
    assignment_id: int
    start_time: Optional[datetime] = None  # defaults to now if not provided
    notes: Optional[str] = None


class SessionStop(BaseModel):
    session_id: int
    end_time: Optional[datetime] = None  # defaults to now if not provided
    completed: Optional[bool] = None  # mark assignment as completed


class SessionOut(BaseModel):
    id: int
    assignment_id: int
    start_time: datetime
    end_time: Optional[datetime]
    duration_minutes: Optional[int]
    completed: bool
    notes: Optional[str]

    class Config:
        from_attributes = True


# Scheduling
class TimeWindow(BaseModel):
    start: datetime
    end: datetime


class ScheduleRequest(BaseModel):
    available_windows: List[TimeWindow]
    use_gpt: bool = False
    max_session_minutes: int = Field(default=60, gt=15, le=240)  # cap sessions
    horizon_days: Optional[int] = None  # limit lookahead (None means all upcoming)


class ScheduledBlock(BaseModel):
    assignment_id: int
    title: str
    start: datetime
    end: datetime


class ScheduleResponse(BaseModel):
    blocks: List[ScheduledBlock]