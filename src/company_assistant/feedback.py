"""Minimal feedback storage for evaluation (Phase 7).

Only what the evaluation needs is stored: answer ID, rating, reason category,
retrieval mode, answer status and timestamp. No question text, answer text,
conversation or secret values are stored.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from company_assistant.models import AnswerStatus, RetrievalMode

DEFAULT_FEEDBACK_PATH = Path("data/feedback/feedback.jsonl")
Rating = Literal["useful", "not_useful"]
ReasonCategory = Literal[
    "none",
    "wrong_or_outdated",
    "missing_information",
    "wrong_source",
    "should_have_answered",
    "should_have_refused",
    "too_slow",
    "other",
]
REASON_LABELS: dict[str, str] = {
    "none": "No reason given",
    "wrong_or_outdated": "Wrong or outdated",
    "missing_information": "Missing information",
    "wrong_source": "Wrong or missing source",
    "should_have_answered": "Should have answered",
    "should_have_refused": "Should have refused",
    "too_slow": "Too slow",
    "other": "Other",
}


class FeedbackRecord(BaseModel):
    answer_id: str
    rating: Rating
    reason: ReasonCategory = "none"
    retrieval_mode: RetrievalMode
    answer_status: AnswerStatus
    recorded_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


def save_feedback(record: FeedbackRecord, path: Path = DEFAULT_FEEDBACK_PATH) -> FeedbackRecord:
    """Append one feedback record."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(record.model_dump_json() + "\n")
    return record


def load_feedback(path: Path = DEFAULT_FEEDBACK_PATH) -> list[FeedbackRecord]:
    """Return the latest record per answer (a changed rating replaces the old one)."""

    if not path.exists():
        return []
    latest: dict[str, FeedbackRecord] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = FeedbackRecord.model_validate_json(line)
            latest[record.answer_id] = record
    return list(latest.values())
