import os
from typing import Optional, Dict, Any
from datetime import datetime
from ..models import Assignment

# Uses the modern OpenAI Python SDK (chat.completions)
# Safe to skip if OPENAI_API_KEY is missing.

def gpt_estimate_duration(assignment: Assignment, stats: Dict[str, Any]) -> Optional[int]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        # Allow backend to work without GPT
        return None

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        prompt = (
            "You are estimating study task durations for a student. "
            "Given an assignment title, course (if any), due date, and historical averages, "
            "predict how many minutes this assignment will take. "
            "Output ONLY a positive integer representing minutes.\n\n"
            f"Title: {assignment.title}\n"
            f"Course: {assignment.course or 'unknown'}\n"
            f"Due: {assignment.due_date.isoformat()}\n"
            f"Course mean (min): {stats.get('course_mean')}\n"
            f"Global mean (min): {stats.get('global_mean')}\n"
            f"Course count: {stats.get('count_course')}\n"
            "Consider that assignments vary; be conservative but realistic.\n"
            "Output: "
        )

        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a precise estimator. Only output an integer."},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )
        content = resp.choices[0].message.content.strip()
        # Extract first integer
        digits = "".join([c for c in content if c.isdigit()])
        if digits:
            minutes = int(digits)
            if minutes > 0:
                return minutes
    except Exception:
        return None

    return None