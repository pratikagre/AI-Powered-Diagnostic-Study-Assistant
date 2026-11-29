"""Pydantic schemas for GapFinder AI API requests, responses, and structured outputs."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


def _validate_email(val: str) -> str:
    cleaned = val.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned):
        raise ValueError("Invalid email address")
    return cleaned


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=4)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str
    password: str = Field(min_length=4, max_length=120)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class DocumentOut(BaseModel):
    id: int
    filename: str
    doc_type: str
    page_count: int
    chunk_count: int
    preview_text: str
    uploaded_at: str


class RetrievedChunk(BaseModel):
    chunk_id: str
    content: str
    filename: str
    doc_type: str
    page: int
    section_heading: str
    citation: str
    score: float


class TopicOut(BaseModel):
    id: int
    name: str
    description: str
    subtopics: list[str]
    past_paper_frequency: int
    exam_weightage: float
    linked_questions: list[dict[str, Any]] = []


class GenerateQuizRequest(BaseModel):
    topic_ids: Optional[list[int]] = None
    focus_mode: Literal["all", "weak_and_untested", "single_topic"] = "all"
    questions_per_topic: int = Field(default=2, ge=1, le=5)
    include_short_answer: bool = True


class AnswerSubmission(BaseModel):
    question_id: int
    student_answer: str


class SubmitQuizRequest(BaseModel):
    answers: list[AnswerSubmission]


class RevisionPlanRequest(BaseModel):
    days_available: int = Field(default=5, ge=1, le=60)
    hours_per_day: float = Field(default=2.0, ge=0.5, le=16.0)


class TopicChatRequest(BaseModel):
    topic_name: str = Field(default="General")
    question: str = Field(min_length=2, max_length=1500)


class ApiKeyConfigRequest(BaseModel):
    provider: Literal["gemini", "openai", "local"] = "local"
    api_key: str = ""
