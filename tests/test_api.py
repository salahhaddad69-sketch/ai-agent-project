"""FastAPI boundary: identity from the registry, separate action decisions, minimal feedback."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from company_assistant import api
from company_assistant.actions import ActionStore
from company_assistant.models import Answer


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ActionStore(Path(self.tmp.name) / "actions")
        self.feedback_path = Path(self.tmp.name) / "feedback.jsonl"
        self.patches = [
            patch.object(api, "ACTION_STORE", self.store),
            patch.object(api, "FEEDBACK_PATH", self.feedback_path),
        ]
        for p in self.patches:
            p.start()
        self.client = TestClient(api.app)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def pending(self):
        return self.store.propose(
            action_type="send_customer_email",
            destination="operations@acmefreight.example",
            payload={"subject": "S", "body": "B", "evidence_source_ids": "DOC-ATLAS-403"},
            requested_by="maya",
        )

    def test_unknown_employee_is_forbidden(self):
        response = self.client.post("/ask", json={"question": "hi", "employee_id": "mallory"})
        self.assertEqual(response.status_code, 403)

    def test_ask_uses_registry_employee(self):
        with patch("company_assistant.service.answer_question", return_value=Answer(status="answered", text="ok")) as run:
            response = self.client.post("/ask", json={"question": "hi", "employee_id": "maya", "retrieval_mode": "lexical"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(run.call_args.args[1].role, "customer_success")

    def test_role_cannot_be_supplied_by_client(self):
        with patch("company_assistant.service.answer_question", return_value=Answer(status="answered", text="ok")) as run:
            self.client.post("/ask", json={"question": "hi", "employee_id": "leo", "role": "people_operations"})
        self.assertEqual(run.call_args.args[1].role, "engineering")

    def test_approve_executes_once(self):
        proposal = self.pending()
        response = self.client.post(f"/actions/{proposal.proposal_id}/approve", json={"employee_id": "maya"})
        self.assertEqual(response.json()["status"], "executed")
        again = self.client.post(f"/actions/{proposal.proposal_id}/approve", json={"employee_id": "maya"})
        self.assertEqual(again.status_code, 409)

    def test_other_employee_cannot_approve_or_view(self):
        proposal = self.pending()
        self.assertEqual(self.client.post(f"/actions/{proposal.proposal_id}/approve", json={"employee_id": "omar"}).status_code, 409)
        self.assertEqual(self.client.get(f"/actions/{proposal.proposal_id}", params={"employee_id": "omar"}).status_code, 403)
        self.assertFalse(self.store.outbox_path.exists())

    def test_edit_then_reject(self):
        proposal = self.pending()
        edited = self.client.post(f"/actions/{proposal.proposal_id}/edit", json={"employee_id": "maya", "subject": "New", "body": "New body"})
        self.assertEqual((edited.json()["status"], edited.json()["payload"]["body"]), ("pending_approval", "New body"))
        rejected = self.client.post(f"/actions/{proposal.proposal_id}/reject", json={"employee_id": "maya"})
        self.assertEqual(rejected.json()["status"], "rejected")
        self.assertFalse(self.store.outbox_path.exists())

    def test_feedback_stores_minimum_only(self):
        response = self.client.post("/feedback", json={
            "answer_id": "ANS-0123456789", "employee_id": "maya", "rating": "not_useful",
            "reason": "wrong_source", "retrieval_mode": "semantic", "answer_status": "answered",
        })
        self.assertEqual(response.status_code, 200)
        stored = json.loads(self.feedback_path.read_text().splitlines()[0])
        self.assertEqual(set(stored), {"answer_id", "rating", "reason", "retrieval_mode", "answer_status", "recorded_at"})

    def test_feedback_rejects_bad_values(self):
        response = self.client.post("/feedback", json={
            "answer_id": "not-an-id", "employee_id": "maya", "rating": "great",
            "retrieval_mode": "semantic", "answer_status": "answered",
        })
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
