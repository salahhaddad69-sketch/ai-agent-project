"""Human approval boundary for proposed actions.

State sequence (04-connected-rag-and-agent.md):

    proposed -> pending_approval --approve--> approved -> executed | failed
                                 --edit-----> pending_approval (new payload)
                                 --reject---> rejected

- Only a separate call from the interface (a human click) can approve, edit or
  reject. Nothing in retrieved text or model output reaches these methods.
- Identity and permission are re-checked immediately before execution.
- "Execution" is simulated: the approved email is appended to a local outbox
  file. No real email is sent in this prototype.
- Every transition is appended to an audit log.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from company_assistant.models import ActionProposal, EmployeeContext, EmployeeRole

DEFAULT_ACTION_DIR = Path("data/generated/actions")
EXECUTION_ROLES: dict[str, frozenset[EmployeeRole]] = {
    "send_customer_email": frozenset({"customer_success"}),
}


class ActionError(Exception):
    """A transition that is not allowed."""


class ActionStore:
    """File-backed store of proposals, their outcomes and the audit trail."""

    def __init__(self, directory: Path = DEFAULT_ACTION_DIR) -> None:
        self.directory = directory
        self.proposals_path = directory / "proposals.json"
        self.audit_path = directory / "audit.jsonl"
        self.outbox_path = directory / "outbox.jsonl"

    # ----- storage --------------------------------------------------------

    def _load(self) -> dict[str, dict]:
        if not self.proposals_path.exists():
            return {}
        return json.loads(self.proposals_path.read_text(encoding="utf-8"))

    def _save(self, proposals: dict[str, dict]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        self.proposals_path.write_text(json.dumps(proposals, indent=2), encoding="utf-8")

    def _audit(self, event: str, proposal: ActionProposal, actor: str, note: str = "") -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        record = {
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "event": event,
            "proposal_id": proposal.proposal_id,
            "action_type": proposal.action_type,
            "destination": proposal.destination,
            "status": proposal.status,
            "actor": actor,
            "note": note,
        }
        with self.audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

    def get(self, proposal_id: str) -> ActionProposal:
        proposals = self._load()
        if proposal_id not in proposals:
            raise ActionError(f"Unknown proposal {proposal_id}")
        return ActionProposal.model_validate(proposals[proposal_id])

    def _store(self, proposal: ActionProposal) -> None:
        proposals = self._load()
        proposals[proposal.proposal_id] = proposal.model_dump()
        self._save(proposals)

    def audit_log(self) -> list[dict]:
        if not self.audit_path.exists():
            return []
        return [json.loads(line) for line in self.audit_path.read_text(encoding="utf-8").splitlines() if line]

    # ----- transitions ----------------------------------------------------

    def propose(self, *, action_type: str, destination: str, payload: dict, requested_by: str) -> ActionProposal:
        proposal = ActionProposal(
            proposal_id=f"ACT-{uuid.uuid4().hex[:8].upper()}",
            action_type=action_type,
            destination=destination,
            payload=payload,
            requested_by=requested_by,
        )
        self._store(proposal)
        self._audit("proposed", proposal, requested_by)
        return proposal

    def _check_actor(self, proposal: ActionProposal, employee: EmployeeContext) -> None:
        if proposal.status != "pending_approval":
            raise ActionError(f"Proposal {proposal.proposal_id} is {proposal.status}, not pending.")
        if employee.employee_id != proposal.requested_by:
            raise ActionError("Only the employee who requested the action may decide on it.")
        if employee.role not in EXECUTION_ROLES.get(proposal.action_type, frozenset()):
            raise ActionError("This role may not perform this action.")

    def edit(self, proposal_id: str, employee: EmployeeContext, payload: dict) -> ActionProposal:
        proposal = self.get(proposal_id)
        self._check_actor(proposal, employee)
        proposal = proposal.model_copy(update={"payload": {**proposal.payload, **payload}})
        self._store(proposal)
        self._audit("edited", proposal, employee.employee_id)
        return proposal

    def reject(self, proposal_id: str, employee: EmployeeContext) -> ActionProposal:
        proposal = self.get(proposal_id)
        self._check_actor(proposal, employee)
        proposal = proposal.model_copy(update={"status": "rejected"})
        self._store(proposal)
        self._audit("rejected", proposal, employee.employee_id)
        return proposal

    def approve(
        self,
        proposal_id: str,
        employee: EmployeeContext,
        resolve_employee: Callable[[str], EmployeeContext | None],
    ) -> ActionProposal:
        """Approve and execute. ``resolve_employee`` is the trusted server registry."""

        proposal = self.get(proposal_id)
        # Re-check identity against the trusted registry right before execution.
        trusted = resolve_employee(employee.employee_id)
        if trusted is None or trusted != employee:
            raise ActionError("Employee identity could not be verified.")
        self._check_actor(proposal, trusted)
        proposal = proposal.model_copy(update={"status": "approved"})
        self._store(proposal)
        self._audit("approved", proposal, trusted.employee_id)
        try:
            self._execute(proposal)
        except OSError as error:
            proposal = proposal.model_copy(update={"status": "failed"})
            self._store(proposal)
            self._audit("failed", proposal, trusted.employee_id, type(error).__name__)
            return proposal
        proposal = proposal.model_copy(update={"status": "executed"})
        self._store(proposal)
        self._audit("executed", proposal, trusted.employee_id, "simulated: written to local outbox")
        return proposal

    def _execute(self, proposal: ActionProposal) -> None:
        """Simulated send: append exactly the approved payload to the local outbox."""

        record = {
            "sent_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "proposal_id": proposal.proposal_id,
            "to": proposal.destination,
            **proposal.payload,
        }
        with self.outbox_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")
