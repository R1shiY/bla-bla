from typing import Optional
from sqlalchemy.orm import Session
from datetime import datetime
from ..models import DurationModel, Assignment, Session as WorkSession

DEFAULT_MINUTES = 60  # Fallback when no data is available


def _get_or_create_model(db: Session, course: Optional[str], user_id: int = 1) -> DurationModel:
    model = (
        db.query(DurationModel)
        .filter(DurationModel.user_id == user_id, DurationModel.course == course)
        .one_or_none()
    )
    if model is None:
        model = DurationModel(user_id=user_id, course=course, count=0, mean_minutes=0.0)
        db.add(model)
        db.flush()
    return model


def update_duration_model(db: Session, course: Optional[str], minutes: float, user_id: int = 1) -> DurationModel:
    """
    Incremental mean update: mean' = mean + (x - mean) / (count + 1)
    """
    model = _get_or_create_model(db, course, user_id)
    new_count = model.count + 1
    model.mean_minutes = model.mean_minutes + (minutes - model.mean_minutes) / float(new_count)
    model.count = new_count
    db.add(model)
    return model


def global_mean(db: Session, user_id: int = 1) -> Optional[float]:
    gm = (
        db.query(DurationModel)
        .filter(DurationModel.user_id == user_id, DurationModel.course.is_(None), DurationModel.count > 0)
        .one_or_none()
    )
    return gm.mean_minutes if gm else None


def course_mean(db: Session, course: Optional[str], user_id: int = 1) -> Optional[float]:
    if not course:
        return None
    cm = (
        db.query(DurationModel)
        .filter(DurationModel.user_id == user_id, DurationModel.course == course, DurationModel.count > 0)
        .one_or_none()
    )
    return cm.mean_minutes if cm else None


def realized_minutes_for_assignment(db: Session, assignment_id: int) -> int:
    # Sum completed sessions' durations
    total = (
        db.query(WorkSession)
        .filter(WorkSession.assignment_id == assignment_id, WorkSession.end_time.isnot(None))
        .with_entities((WorkSession.duration_minutes))
        .all()
    )
    return int(sum([t or 0 for t in total]))


def predict_duration_minutes(
    db: Session,
    assignment: Assignment,
    use_gpt: bool = False,
    gpt_func=None,  # callable(assignment, stats) -> Optional[int]
    user_id: int = 1,
) -> int:
    """
    Hierarchy of estimation:
    1) If assignment.estimated_duration_minutes is provided, use it as strong prior.
    2) Else use course mean if available.
    3) Else use global mean.
    4) Else fall back to DEFAULT_MINUTES.
    If GPT is enabled, blend model estimate with GPT suggestion depending on data richness.
    """
    # Base model estimate
    base_estimate = None
    if assignment.estimated_duration_minutes:
        base_estimate = float(assignment.estimated_duration_minutes)
    else:
        cm = course_mean(db, assignment.course, user_id=user_id)
        gm = global_mean(db, user_id=user_id)
        base_estimate = float(cm if cm is not None else gm if gm is not None else DEFAULT_MINUTES)

    # Optional GPT refinement
    if use_gpt and gpt_func is not None:
        stats = {
            "course_mean": course_mean(db, assignment.course, user_id=user_id),
            "global_mean": global_mean(db, user_id=user_id),
            "count_course": (
                db.query(DurationModel)
                .filter(DurationModel.user_id == user_id, DurationModel.course == assignment.course)
                .one_or_none()
            )
        }
        count_course = stats["count_course"].count if stats["count_course"] else 0
        gpt_minutes = None
        try:
            gpt_minutes = gpt_func(assignment, {
                "course_mean": stats["course_mean"],
                "global_mean": stats["global_mean"],
                "count_course": count_course,
            })
        except Exception:
            gpt_minutes = None

        if isinstance(gpt_minutes, (int, float)) and gpt_minutes > 0:
            # Blend: if we have lots of data, favor model; else, balance
            if count_course >= 5:
                weight_model = 0.7
            elif count_course >= 2:
                weight_model = 0.6
            else:
                weight_model = 0.5
            base_estimate = weight_model * float(base_estimate) + (1.0 - weight_model) * float(gpt_minutes)

    # Ensure positive integer
    return max(5, int(round(base_estimate)))