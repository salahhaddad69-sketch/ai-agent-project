"""Index lifecycle and permission checks without downloading a model.

A deterministic bag-of-words embedder stands in for the Hugging Face model so
these tests run offline and fast. Ranking quality is measured separately by
``company_assistant.evaluation.retrieval_comparison``.
"""

import hashlib
import math
import unittest
from pathlib import Path

from company_assistant.api import EMPLOYEES
from company_assistant.connectors import load_all_documents
from company_assistant.evaluation import load_evaluation_cases
from company_assistant.index import KnowledgeIndex
from company_assistant.models import CompanyDocument
from company_assistant.search import search

DIMENSION = 64


def fake_embed(texts):
    vectors = []
    for text in texts:
        vector = [0.0] * DIMENSION
        for word in text.lower().split():
            bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMENSION
            vector[bucket] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors


def temp_document(content: str, roles=("engineering",)) -> CompanyDocument:
    return CompanyDocument(
        source_id="GH-TEMP-900",
        source_type="github",
        title="Temporary Atlas work item",
        content=content,
        source_path="test://temporary",
        allowed_roles=frozenset(roles),
    )


class IndexLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.documents = load_all_documents(Path("data/raw"))
        self.index = KnowledgeIndex(None, embedder=fake_embed, chunking="paragraph")
        self.index.sync(self.documents)

    def tearDown(self):
        self.index.close()

    def ids(self, query, employee="leo", docs=None):
        results = self.index.search(query, docs or self.documents, EMPLOYEES[employee], limit=20)
        return [r.document.source_id for r in results]

    def test_second_sync_changes_nothing(self):
        report = self.index.sync(self.documents)
        self.assertEqual((report.added, report.updated, report.deleted), ([], [], []))
        self.assertEqual(report.unchanged, len(self.documents))

    def test_added_changed_and_deleted_record(self):
        # EVAL-011: add -> retrievable, change -> new revision, delete -> gone.
        added = self.documents + [temp_document("Temporary Atlas work item status: blocked")]
        self.assertEqual(self.index.sync(added).added, ["GH-TEMP-900"])
        self.assertIn("GH-TEMP-900", self.ids("temporary atlas work item status", docs=added))

        changed = self.documents + [temp_document("Temporary Atlas work item status: done")]
        report = self.index.sync(changed)
        self.assertEqual(report.updated, ["GH-TEMP-900"])
        self.assertEqual(self.index.status().sources, len(changed))

        report = self.index.sync(self.documents)
        self.assertEqual(report.deleted, ["GH-TEMP-900"])
        self.assertNotIn("GH-TEMP-900", self.ids("temporary atlas work item status"))
        self.assertEqual(self.index.status().sources, len(self.documents))

    def test_stale_index_entry_is_not_returned(self):
        # Source deleted on disk but the index was not synced yet.
        with_temp = self.documents + [temp_document("Temporary Atlas work item")]
        self.index.sync(with_temp)
        self.assertNotIn("GH-TEMP-900", self.ids("temporary atlas work item"))

    def test_permission_change_is_enforced_before_resync(self):
        engineering_only = self.documents + [temp_document("Atlas temporary note")]
        self.index.sync(engineering_only)
        now_maya = self.documents + [temp_document("Atlas temporary note", ("customer_success",))]
        # Index still holds the engineering-only revision: no one may see it.
        self.assertNotIn("GH-TEMP-900", self.ids("atlas temporary note", "maya", now_maya))
        self.assertNotIn("GH-TEMP-900", self.ids("atlas temporary note", "leo", now_maya))

    def test_rebuild_restores_full_index(self):
        report = self.index.rebuild(self.documents)
        self.assertEqual(len(report.added), len(self.documents))
        self.assertIsNotNone(self.index.status().last_indexed_at)


class PermissionTests(unittest.TestCase):
    """No mode may ever return a source outside the employee's role."""

    def test_no_mode_returns_unpermitted_sources(self):
        documents = load_all_documents(Path("data/raw"))
        cases = load_evaluation_cases(Path("data/evaluation/cases.json")) + load_evaluation_cases(
            Path("data/evaluation/maya_cases.json")
        )
        index = KnowledgeIndex(None, embedder=fake_embed, chunking="paragraph")
        index.sync(documents)
        try:
            for case in cases:
                employee = EMPLOYEES[case.employee_id]
                for mode in ("lexical", "semantic", "hybrid"):
                    with self.subTest(case=case.case_id, mode=mode):
                        results = search(case.question, documents, employee, mode=mode, index=index)
                        for result in results:
                            self.assertIn(employee.role, result.document.allowed_roles)
                            self.assertNotIn(result.document.source_id, case.forbidden_source_ids)
                # Maya can never reach HR, engineering-only or GH-142 by any wording.
                if case.employee_id == "maya":
                    for mode in ("semantic", "hybrid"):
                        ids = {
                            r.document.source_id
                            for r in search(
                                "compensation salary review GH-142 rollback deployment note",
                                documents, employee, mode=mode, index=index,
                            )
                        }
                        self.assertFalse(
                            ids & {"DOC-HR-001", "GH-142", "GH-149", "SLACK-ATLAS-102", "SLACK-ATLAS-103"}
                        )
        finally:
            index.close()


if __name__ == "__main__":
    unittest.main()
