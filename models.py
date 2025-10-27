# top-level imports
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Float, Text, UniqueConstraint, func
from sqlalchemy.orm import relationship
from db import Base

class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False, index=True)
    due_date = Column(DateTime, nullable=False, index=True)
    course = Column(String, nullable=True, index=True)
    estimated_duration_minutes = Column(Integer, nullable=True)
    is_completed = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    sessions = relationship("Session", back_populates="assignment", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False, index=True)
    start_time = Column(DateTime, nullable=False, index=True)
    end_time = Column(DateTime, nullable=True, index=True)
    duration_minutes = Column(Integer, nullable=True)
    completed = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)

    assignment = relationship("Assignment", back_populates="sessions")


class DurationModel(Base):
    __tablename__ = "duration_models"
    __table_args__ = (
        UniqueConstraint("user_id", "course", name="uq_duration_models_user_course"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True, default=1)
    course = Column(String, nullable=True, index=True)  # Null means global model
    count = Column(Integer, nullable=False, default=0)
    mean_minutes = Column(Float, nullable=False, default=0.0)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)