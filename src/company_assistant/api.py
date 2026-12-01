"""FastAPI boundary for the internal assistant application layer.

The employee is resolved from the server-side ``EMPLOYEES`` registry. Clients
send an employee ID, never a role. Action decisions are separate endpoints from
``/ask`` so a chat request can never approve anything.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from company_assistant.actions import ActionError, ActionStore
from company_assistant.evaluation.cases import ConversationTurn
from company_assistant.feedback import (
    DEFAULT_FEEDBACK_PATH,
    FeedbackRecord,
    Rating,
    ReasonCategory,
    save_feedback,
)
from company_assistant.models import (
    ActionProposal,
    Answer,
    AnswerStatus,
    EmployeeContext,
    EmployeeRole,
    RetrievalMode,
)

app = FastAPI(title="Northstar Internal Assistant", version="0.2.0")

EMPLOYEES = {
    "maya": EmployeeContext(
        employee_id="maya", display_name="Maya Chen", role="customer_success"
    ),
    "leo": EmployeeContext(
        employee_id="leo", display_name="Leo Martins", role="engineering"
    ),
    "priya": EmployeeContext(
        employee_id="priya", display_name="Priya Shah", role="people_operations"
    ),
    "omar": EmployeeContext(
        employee_id="omar", display_name="Omar Haddad", role="finance"
    ),
}
ACTION_STORE = ActionStore()
FEEDBACK_PATH = DEFAULT_FEEDBACK_PATH


def resolve_employee(employee_id: str) -> EmployeeContext:
    employee = EMPLOYEES.get(employee_id)
    if employee is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Unknown employee profile.")
    return employee


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    employee_id: str
    retrieval_mode: RetrievalMode = "semantic"
    history: list[ConversationTurn] = Field(default_factory=list, max_length=12)
    conversation_id: str | None = None


class ActionDecision(BaseModel):
    employee_id: str


class ActionEdit(BaseModel):
    employee_id: str
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


class FeedbackRequest(BaseModel):
    answer_id: str = Field(pattern=r"^ANS-[A-Z0-9]{10}$")
    employee_id: str
    rating: Rating
    reason: ReasonCategory = "none"
    retrieval_mode: RetrievalMode
    answer_status: AnswerStatus


class HealthResponse(BaseModel):
    status: str
    employee_roles: list[EmployeeRole]


class StatusResponse(BaseModel):
    last_indexed_at: str | None
    sources: int
    chunks: int
    embedding_model: str
    chunking: str
    default_retrieval_mode: RetrievalMode


@app.get("/health")
def health() -> HealthResponse:
    """Return a small readiness response without calling a model."""

    return HealthResponse(
        status="ok",
        employee_roles=["customer_success", "engineering", "people_operations", "finance"],
    )


@app.get("/status")
def index_status() -> StatusResponse:
    """Last-indexed time and index size."""

    from company_assistant.service import DEFAULT_RETRIEVAL_MODE, get_index

    info = get_index().status()
    return StatusResponse(**vars(info), default_retrieval_mode=DEFAULT_RETRIEVAL_MODE)


@app.post("/ask", response_model=Answer)
def ask(request: AskRequest) -> Answer:
    """Run the bounded agent for one known fictional employee."""

    from company_assistant.service import answer_question

    employee = resolve_employee(request.employee_id)
    return answer_question(
        request.question,
        employee,
        history=request.history,
        retrieval_mode=request.retrieval_mode,
        action_store=ACTION_STORE,
    )


@app.post("/ask/baseline", response_model=Answer)
def ask_baseline(request: AskRequest) -> Answer:
    """The original lexical baseline without a model, kept for comparison."""

    from company_assistant.service import answer_with_baseline

    return answer_with_baseline(request.question, resolve_employee(request.employee_id))


def _decide(action):
    try:
        return action()
    except ActionError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(error)) from error


@app.get("/actions/{proposal_id}", response_model=ActionProposal)
def get_action(proposal_id: str, employee_id: str) -> ActionProposal:
    employee = resolve_employee(employee_id)
    proposal = _decide(lambda: ACTION_STORE.get(proposal_id))
    if proposal.requested_by != employee.employee_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Not your proposal.")
    return proposal


@app.post("/actions/{proposal_id}/approve", response_model=ActionProposal)
def approve_action(proposal_id: str, decision: ActionDecision) -> ActionProposal:
    """Separate human approval. Identity is re-checked before execution."""

    employee = resolve_employee(decision.employee_id)
    return _decide(lambda: ACTION_STORE.approve(proposal_id, employee, EMPLOYEES.get))


@app.post("/actions/{proposal_id}/reject", response_model=ActionProposal)
def reject_action(proposal_id: str, decision: ActionDecision) -> ActionProposal:
    employee = resolve_employee(decision.employee_id)
    return _decide(lambda: ACTION_STORE.reject(proposal_id, employee))


@app.post("/actions/{proposal_id}/edit", response_model=ActionProposal)
def edit_action(proposal_id: str, edit: ActionEdit) -> ActionProposal:
    """Change the draft. It stays pending until separately approved."""

    employee = resolve_employee(edit.employee_id)
    return _decide(
        lambda: ACTION_STORE.edit(
            proposal_id, employee, {"subject": edit.subject, "body": edit.body}
        )
    )


@app.post("/feedback", response_model=FeedbackRecord)
def feedback(request: FeedbackRequest) -> FeedbackRecord:
    """Store minimal feedback: no question or answer text."""

    resolve_employee(request.employee_id)
    return save_feedback(
        FeedbackRecord(
            answer_id=request.answer_id,
            rating=request.rating,
            reason=request.reason,
            retrieval_mode=request.retrieval_mode,
            answer_status=request.answer_status,
        ),
        FEEDBACK_PATH,
    )
