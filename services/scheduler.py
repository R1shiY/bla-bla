from typing import List
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from ..models import Assignment, Session as WorkSession
from ..schemas import TimeWindow, ScheduledBlock
from .predictor import predict_duration_minutes, realized_minutes_for_assignment
from .ai import gpt_estimate_duration

def generate_schedule(
    db: Session,
    available_windows: List[TimeWindow],
    use_gpt: bool = False,
    max_session_minutes: int = 60,
    horizon_days: int | None = None,
) -> List[ScheduledBlock]:
    """
    Pack tasks into available windows before their due dates, splitting long tasks
    into chunks up to max_session_minutes.
    Strategy: prioritize by earliest due date and smallest slack (due - now - remaining).
    """
    now = datetime.utcnow()

    # Prepare windows: sort chronologically and clamp to horizon if provided
    windows = sorted(available_windows, key=lambda w: w.start)
    if horizon_days is not None:
        cutoff = now + timedelta(days=horizon_days)
        windows = [w for w in windows if w.start < cutoff]

    # Fetch upcoming, incomplete assignments
    q = db.query(Assignment).filter(
        Assignment.is_completed.is_(False),
        Assignment.due_date > now
    )
    assignments = q.order_by(Assignment.due_date.asc()).all()

    # Compute remaining minutes per assignment
    plan_items: List[ScheduledBlock] = []
    remaining_map = {}
    for a in assignments:
        predicted = predict_duration_minutes(db, a, use_gpt=use_gpt, gpt_func=gpt_estimate_duration)
        realized = realized_minutes_for_assignment(db, a.id)
        remaining = max(0, predicted - realized)
        remaining_map[a.id] = {
            "assignment": a,
            "remaining": remaining,
            "predicted": predicted,
            "realized": realized
        }

    # Prioritize by due date and slack: slack = (due - now in minutes) - remaining
    def slack_minutes(aid: int) -> int:
        a = remaining_map[aid]["assignment"]
        due_in_min = int((a.due_date - now).total_seconds() // 60)
        return due_in_min - remaining_map[aid]["remaining"]

    prioritized_ids = sorted(
        [aid for aid, v in remaining_map.items() if v["remaining"] > 0],
        key=lambda aid: (remaining_map[aid]["assignment"].due_date, slack_minutes(aid))
    )

    # Helper to fill a window
    def fit_in_window(window_start: datetime, window_end: datetime, remaining: int) -> List[tuple[datetime, datetime, int]]:
        blocks = []
        cursor = window_start
        # While we have time and remaining minutes
        while remaining > 0 and cursor < window_end:
            slot_remaining = int((window_end - cursor).total_seconds() // 60)
            if slot_remaining <= 0:
                break
            chunk = min(max_session_minutes, remaining, slot_remaining)
            block_start = cursor
            block_end = block_start + timedelta(minutes=chunk)
            blocks.append((block_start, block_end, chunk))
            cursor = block_end
            remaining -= chunk
        return blocks

    # Allocate across windows before each assignment's due date
    for aid in prioritized_ids:
        a = remaining_map[aid]["assignment"]
        remaining = remaining_map[aid]["remaining"]
        if remaining <= 0:
            continue

        for w in windows:
            # Skip windows that start after the assignment due date
            if w.start >= a.due_date:
                continue
            # Clamp window end to due date
            win_start = max(w.start, now)
            win_end = min(w.end, a.due_date)
            if win_end <= win_start:
                continue

            # Fit chunks in this window
            blocks = fit_in_window(win_start, win_end, remaining)
            for (bs, be, chunk_min) in blocks:
                plan_items.append(ScheduledBlock(
                    assignment_id=a.id,
                    title=a.title,
                    start=bs,
                    end=be,
                ))
                remaining -= chunk_min
                if remaining <= 0:
                    break

            # Update remaining
            remaining_map[aid]["remaining"] = remaining
            if remaining <= 0:
                break

    # Return all blocks in chronological order
    plan_items.sort(key=lambda b: b.start)
    return plan_items