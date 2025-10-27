# top-level imports
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from datetime import datetime
from typing import List
from db import Base, engine, SessionLocal
from models import Assignment, Session as WorkSession
from schemas import (
    AssignmentCreate, AssignmentUpdate, AssignmentOut,
    SessionStart, SessionStop, SessionOut,
    ScheduleRequest, ScheduleResponse, ScheduledBlock
)
from services.predictor import update_duration_model
from services.scheduler import generate_schedule

app = FastAPI(title="Smart Student Planner API", version="0.1.0")

# CORS (adjust origins as needed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # lock down in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create tables
Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Assignments
@app.post("/assignments", response_model=AssignmentOut)
def create_assignment(payload: AssignmentCreate, db: Session = Depends(get_db)):
    a = Assignment(
        title=payload.title,
        due_date=payload.due_date,
        course=payload.course,
        estimated_duration_minutes=payload.estimated_duration_minutes,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    return a


@app.put("/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(assignment_id: int, payload: AssignmentUpdate, db: Session = Depends(get_db)):
    a = db.query(Assignment).filter(Assignment.id == assignment_id).one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if payload.title is not None:
        a.title = payload.title
    if payload.due_date is not None:
        a.due_date = payload.due_date
    if payload.course is not None:
        a.course = payload.course
    if payload.estimated_duration_minutes is not None:
        a.estimated_duration_minutes = payload.estimated_duration_minutes
    if payload.is_completed is not None:
        a.is_completed = payload.is_completed

    db.add(a)
    db.commit()
    db.refresh(a)
    return a


@app.get("/assignments", response_model=List[AssignmentOut])
def list_assignments(db: Session = Depends(get_db)):
    items = db.query(Assignment).order_by(Assignment.due_date.asc()).all()
    return items


# Sessions
@app.post("/sessions/start", response_model=SessionOut)
def start_session(payload: SessionStart, db: Session = Depends(get_db)):
    a = db.query(Assignment).filter(Assignment.id == payload.assignment_id).one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if a.is_completed:
        raise HTTPException(status_code=400, detail="Assignment already completed")

    # Ensure no overlapping active session for this assignment
    active = db.query(WorkSession).filter(
        WorkSession.assignment_id == a.id, WorkSession.end_time.is_(None)
    ).one_or_none()
    if active:
        raise HTTPException(status_code=400, detail="Active session already exists for this assignment")

    start = payload.start_time or datetime.utcnow()
    s = WorkSession(
        assignment_id=a.id,
        start_time=start,
        end_time=None,
        duration_minutes=None,
        completed=False,
        notes=payload.notes
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


@app.post("/sessions/stop", response_model=SessionOut)
def stop_session(payload: SessionStop, db: Session = Depends(get_db)):
    s = db.query(WorkSession).filter(WorkSession.id == payload.session_id).one_or_none()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if s.end_time is not None:
        raise HTTPException(status_code=400, detail="Session already stopped")

    end = payload.end_time or datetime.utcnow()
    if end <= s.start_time:
        raise HTTPException(status_code=400, detail="End time must be after start time")

    # Compute duration in minutes
    duration_min = int((end - s.start_time).total_seconds() // 60)
    s.end_time = end
    s.duration_minutes = duration_min
    s.completed = True

    db.add(s)

    # Update assignment completion if flagged
    a = db.query(Assignment).filter(Assignment.id == s.assignment_id).one()
    if payload.completed is True:
        a.is_completed = True
        db.add(a)

    # Learn: update course and global models with realized session duration
    try:
        # Update per-course
        update_duration_model(db, a.course, duration_min, user_id=1)
        # Update global
        update_duration_model(db, None, duration_min, user_id=1)
    except Exception:
        # Avoid failing the endpoint due to learning errors
        pass

    db.commit()
    db.refresh(s)
    return s


@app.get("/sessions", response_model=List[SessionOut])
def list_sessions(db: Session = Depends(get_db)):
    items = db.query(WorkSession).order_by(WorkSession.start_time.desc()).all()
    return items


# Schedule
@app.post("/generate-schedule", response_model=ScheduleResponse)
def generate_daily_schedule(payload: ScheduleRequest, db: Session = Depends(get_db)):
    if not payload.available_windows:
        raise HTTPException(status_code=400, detail="At least one available time window is required")

    blocks: List[ScheduledBlock] = generate_schedule(
        db=db,
        available_windows=payload.available_windows,
        use_gpt=payload.use_gpt,
        max_session_minutes=payload.max_session_minutes,
        horizon_days=payload.horizon_days,
    )
    return ScheduleResponse(blocks=blocks)