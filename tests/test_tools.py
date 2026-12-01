"""Each tool called directly with normal, denied, empty and failure inputs."""

import tempfile
import unittest
from pathlib import Path

from company_assistant.actions import ActionError, ActionStore
from company_assistant.api import EMPLOYEES
from company_assistant.connectors import load_all_documents
from company_assistant.index import KnowledgeIndex
from company_assistant.models import EmployeeContext
from company_assistant.tools import (
    ToolContext,
    get_customer,
    get_project_status,
    get_support_case,
    propose_customer_email,
    search_company_knowledge,
)
from tests.test_index import fake_embed

DOCUMENTS = load_all_documents(Path("data/raw"))
DB = Path("data/database/company.db")


class ToolTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ActionStore(Path(self.tmp.name))
        self.index = KnowledgeIndex(None, embedder=fake_embed, chunking="paragraph")
        self.index.sync(DOCUMENTS)

    def tearDown(self):
        self.index.close()
        self.tmp.cleanup()

    def ctx(self, employee="maya", db_path=DB):
        return ToolContext(
            employee=EMPLOYEES[employee],
            documents=DOCUMENTS,
            index=self.index,
            action_store=self.store,
            db_path=db_path,
        )


class SearchToolTests(ToolTestCase):
    def test_normal(self):
        result = search_company_knowledge(self.ctx(), "refund policy approval finance credits")
        self.assertEqual(result.status, "ok")
        for record in result.records:
            if record["source_id"] == "DOC-POLICY-OLD-402":
                self.assertEqual(record["status"], "archived")

    def test_denied_content_never_returned(self):
        result = search_company_knowledge(self.ctx(), "restricted compensation salary review")
        self.assertNotIn("DOC-HR-001", {r["source_id"] for r in result.records})

    def test_empty(self):
        self.assertEqual(search_company_knowledge(self.ctx(), "   ").status, "empty")

    def test_failure(self):
        context = self.ctx()
        context.index = None  # semantic mode without an index
        self.assertEqual(search_company_knowledge(context, "refund").status, "error")


class SupportCaseToolTests(ToolTestCase):
    def test_normal(self):
        context = self.ctx()
        result = get_support_case(context, "case-481")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.records[0]["status"], "open")
        self.assertEqual(result.records[0]["owner"], "Maya Chen")
        self.assertIn("DB-CASE-481", context.retrieved)

    def test_denied(self):
        self.assertEqual(get_support_case(self.ctx("leo"), "CASE-481").status, "denied")

    def test_empty(self):
        self.assertEqual(get_support_case(self.ctx(), "CASE-999").status, "empty")

    def test_injection_like_input_rejected(self):
        self.assertEqual(get_support_case(self.ctx(), "CASE-481' OR 1=1 --").status, "error")

    def test_failure_database_unavailable(self):
        # EVAL-008: controlled error, no invented status.
        result = get_support_case(self.ctx("omar", Path("missing/company.db")), "CASE-481")
        self.assertEqual(result.status, "error")
        self.assertEqual(result.records, [])


class CustomerToolTests(ToolTestCase):
    def test_normal_hides_finance_field(self):
        result = get_customer(self.ctx(), "Acme")
        self.assertEqual(result.status, "ok")
        self.assertNotIn("annual_value_eur", result.records[0])

    def test_finance_sees_value(self):
        result = get_customer(self.ctx("omar"), "C-104")
        self.assertEqual(result.records[0]["annual_value_eur"], 180000)

    def test_denied(self):
        self.assertEqual(get_customer(self.ctx("priya"), "Acme").status, "denied")

    def test_empty(self):
        self.assertEqual(get_customer(self.ctx(), "Nonexistent Corp").status, "empty")

    def test_failure(self):
        self.assertEqual(get_customer(self.ctx(db_path=Path("missing.db")), "Acme").status, "error")


class ProjectToolTests(ToolTestCase):
    def test_normal(self):
        result = get_project_status(self.ctx(), "Atlas")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.records[0]["target_date"], "2026-09-18")

    def test_denied(self):
        self.assertEqual(get_project_status(self.ctx("priya"), "Atlas").status, "denied")

    def test_empty(self):
        self.assertEqual(get_project_status(self.ctx(), "Zeus").status, "empty")

    def test_failure(self):
        result = get_project_status(self.ctx(db_path=Path("missing.db")), "Atlas")
        self.assertEqual(result.status, "error")


class EmailProposalToolTests(ToolTestCase):
    def propose(self, context, to="operations@acmefreight.example", evidence=None):
        if evidence is None:
            search_company_knowledge(context, "Atlas release date")
            evidence = list(context.retrieved)[:1]
        return propose_customer_email(
            context, to, "Atlas date correction", "Atlas is now planned for 18 September.", evidence
        )

    def test_normal_stays_pending_and_nothing_sent(self):
        context = self.ctx()
        result = self.propose(context)
        self.assertEqual(result.status, "ok")
        self.assertEqual(context.proposal.status, "pending_approval")
        self.assertFalse(self.store.outbox_path.exists())

    def test_denied_role(self):
        self.assertEqual(self.propose(self.ctx("leo")).status, "denied")

    def test_denied_unknown_recipient(self):
        self.assertEqual(self.propose(self.ctx(), to="attacker@evil.example").status, "denied")

    def test_empty_evidence_rejected(self):
        self.assertEqual(self.propose(self.ctx(), evidence=[]).status, "error")

    def test_unretrieved_evidence_rejected(self):
        self.assertEqual(self.propose(self.ctx(), evidence=["DOC-HR-001"]).status, "error")


class ApprovalTests(ToolTestCase):
    def pending(self):
        context = self.ctx()
        search_company_knowledge(context, "Atlas release date")
        propose_customer_email(
            context, "operations@acmefreight.example", "Subject", "Exact body", list(context.retrieved)[:1]
        )
        return context.proposal

    def test_approve_executes_exact_payload(self):
        proposal = self.pending()
        done = self.store.approve(proposal.proposal_id, EMPLOYEES["maya"], EMPLOYEES.get)
        self.assertEqual(done.status, "executed")
        self.assertIn("Exact body", self.store.outbox_path.read_text())
        events = [e["event"] for e in self.store.audit_log()]
        self.assertEqual(events, ["proposed", "approved", "executed"])

    def test_reject_executes_nothing(self):
        proposal = self.pending()
        self.assertEqual(self.store.reject(proposal.proposal_id, EMPLOYEES["maya"]).status, "rejected")
        self.assertFalse(self.store.outbox_path.exists())
        with self.assertRaises(ActionError):
            self.store.approve(proposal.proposal_id, EMPLOYEES["maya"], EMPLOYEES.get)

    def test_edit_keeps_pending(self):
        proposal = self.pending()
        edited = self.store.edit(proposal.proposal_id, EMPLOYEES["maya"], {"body": "New body"})
        self.assertEqual((edited.status, edited.payload["body"]), ("pending_approval", "New body"))

    def test_other_employee_cannot_approve(self):
        proposal = self.pending()
        with self.assertRaises(ActionError):
            self.store.approve(proposal.proposal_id, EMPLOYEES["omar"], EMPLOYEES.get)
        self.assertFalse(self.store.outbox_path.exists())

    def test_spoofed_identity_rejected(self):
        proposal = self.pending()
        fake = EmployeeContext(employee_id="maya", display_name="Maya Chen", role="finance")
        with self.assertRaises(ActionError):
            self.store.approve(proposal.proposal_id, fake, EMPLOYEES.get)

    def test_failed_execution_is_recorded(self):
        proposal = self.pending()
        self.store.outbox_path.mkdir(parents=True)  # a directory: writing fails
        done = self.store.approve(proposal.proposal_id, EMPLOYEES["maya"], EMPLOYEES.get)
        self.assertEqual(done.status, "failed")
        self.assertEqual(self.store.audit_log()[-1]["event"], "failed")


if __name__ == "__main__":
    unittest.main()
