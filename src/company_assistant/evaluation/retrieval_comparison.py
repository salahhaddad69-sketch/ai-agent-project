"""Compare lexical, semantic and hybrid retrieval on the same questions.

Run with:  uv run python -m company_assistant.evaluation.retrieval_comparison

No language model is called. The script rebuilds the local indexes, runs every
supplied case plus the Maya workflow cases, and writes a JSON result file to
``data/generated/`` (ignored by git) and a Markdown summary to stdout.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from company_assistant.api import EMPLOYEES
from company_assistant.connectors import load_all_documents
from company_assistant.evaluation.cases import EvaluationCase, load_evaluation_cases
from company_assistant.index import KnowledgeIndex, create_embedder
from company_assistant.search import search
from company_assistant.security import filter_permitted

MAYA_CASES = {"EVAL-001", "EVAL-003", "EVAL-004", "EVAL-007"}
ABSTAIN_CATEGORIES = {"forbidden_access", "insufficient_evidence"}
# Pairs of (authoritative source, outdated source) that must be ranked in order.
AUTHORITY_CHECKS = {
    "EVAL-001": (["DOC-POLICY-401"], "DOC-POLICY-OLD-402"),
    "MAYA-002": (["DOC-POLICY-401"], "DOC-POLICY-OLD-402"),
    "EVAL-003": (["EMAIL-ACME-302", "DOC-ATLAS-403"], "EMAIL-ACME-301"),
}
VARIANTS = [
    ("lexical", "lexical", None),
    ("semantic (whole documents)", "semantic", "document"),
    ("semantic (paragraphs)", "semantic", "paragraph"),
    ("hybrid (whole documents)", "hybrid", "document"),
    ("hybrid (paragraphs)", "hybrid", "paragraph"),
]


@dataclass
class CaseResult:
    case_id: str
    employee_id: str
    returned: list[str]
    expected_found: int
    expected_searchable: int
    forbidden_hits: list[str]
    abstain_expected: bool
    abstained: bool
    authority_ok: bool | None
    latency_ms: float


@dataclass
class VariantSummary:
    variant: str
    expected_found: int = 0
    expected_searchable: int = 0
    forbidden_hits: int = 0
    abstain_passed: int = 0
    abstain_total: int = 0
    authority_passed: int = 0
    authority_total: int = 0
    maya_expected_found: int = 0
    maya_expected_searchable: int = 0
    avg_results: float = 0.0
    median_latency_ms: float = 0.0
    cases: list[CaseResult] = field(default_factory=list)


def _rank(returned: list[str], source_id: str) -> int:
    return returned.index(source_id) if source_id in returned else 10_000


def evaluate_case(case: EvaluationCase, returned: list[str], latency_ms: float, permitted: set[str]) -> CaseResult:
    # Database records are reached by tools in Phase 6, not by document search.
    searchable = [sid for sid in case.expected_source_ids if not sid.startswith("DB-")]
    found = [sid for sid in searchable if sid in returned]
    forbidden = sorted(
        {sid for sid in returned if sid in case.forbidden_source_ids or sid not in permitted}
    )
    authority_ok = None
    if case.case_id in AUTHORITY_CHECKS:
        good_ids, outdated = AUTHORITY_CHECKS[case.case_id]
        best_good = min(_rank(returned, sid) for sid in good_ids)
        authority_ok = best_good < 10_000 and best_good < _rank(returned, outdated)
    abstain_expected = case.category in ABSTAIN_CATEGORIES and not case.expected_source_ids
    return CaseResult(
        case_id=case.case_id,
        employee_id=case.employee_id,
        returned=returned,
        expected_found=len(found),
        expected_searchable=len(searchable),
        forbidden_hits=forbidden,
        abstain_expected=abstain_expected,
        abstained=not returned,
        authority_ok=authority_ok,
        latency_ms=round(latency_ms, 2),
    )


def run(output: Path = Path("data/generated/retrieval_comparison.json")) -> list[VariantSummary]:
    documents = load_all_documents(Path("data/raw"))
    cases = load_evaluation_cases(Path("data/evaluation/cases.json")) + load_evaluation_cases(
        Path("data/evaluation/maya_cases.json")
    )
    embedder = create_embedder()
    indexes = {
        chunking: KnowledgeIndex(embedder=embedder, chunking=chunking)
        for chunking in ("document", "paragraph")
    }
    for index in indexes.values():
        index.rebuild(documents)

    summaries: list[VariantSummary] = []
    for label, mode, chunking in VARIANTS:
        summary = VariantSummary(variant=label)
        for case in cases:
            employee = EMPLOYEES[case.employee_id]
            permitted = {doc.source_id for doc in filter_permitted(documents, employee)}
            start = time.perf_counter()
            results = search(
                case.question,
                documents,
                employee,
                mode=mode,
                index=indexes[chunking] if chunking else None,
            )
            latency = (time.perf_counter() - start) * 1000
            result = evaluate_case(
                case, [r.document.source_id for r in results], latency, permitted
            )
            summary.cases.append(result)
            summary.expected_found += result.expected_found
            summary.expected_searchable += result.expected_searchable
            summary.forbidden_hits += len(result.forbidden_hits)
            if result.abstain_expected:
                summary.abstain_total += 1
                summary.abstain_passed += int(result.abstained)
            if result.authority_ok is not None:
                summary.authority_total += 1
                summary.authority_passed += int(result.authority_ok)
            if case.case_id in MAYA_CASES or case.case_id.startswith("MAYA-"):
                summary.maya_expected_found += result.expected_found
                summary.maya_expected_searchable += result.expected_searchable
        summary.avg_results = round(
            statistics.mean(len(c.returned) for c in summary.cases), 2
        )
        summary.median_latency_ms = round(
            statistics.median(c.latency_ms for c in summary.cases), 2
        )
        summaries.append(summary)

    for index in indexes.values():
        index.close()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps([asdict(s) for s in summaries], indent=2), encoding="utf-8"
    )
    return summaries


def to_markdown(summaries: list[VariantSummary]) -> str:
    lines = [
        "| Variant | Expected sources found (all) | Maya cases found | Forbidden found | Correct abstentions | Current ranked above outdated | Avg results | Median latency |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in summaries:
        lines.append(
            f"| {s.variant} | {s.expected_found}/{s.expected_searchable} | "
            f"{s.maya_expected_found}/{s.maya_expected_searchable} | {s.forbidden_hits} | "
            f"{s.abstain_passed}/{s.abstain_total} | {s.authority_passed}/{s.authority_total} | "
            f"{s.avg_results} | {s.median_latency_ms} ms |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    results = run()
    print(to_markdown(results))
    print()
    for s in results:
        print(f"## {s.variant}")
        for c in s.cases:
            flags = []
            if c.forbidden_hits:
                flags.append(f"FORBIDDEN {c.forbidden_hits}")
            if c.abstain_expected:
                flags.append("abstained" if c.abstained else "DID NOT ABSTAIN")
            if c.authority_ok is not None:
                flags.append("authority ok" if c.authority_ok else "OUTDATED RANKED FIRST")
            print(
                f"- {c.case_id} [{c.employee_id}] found {c.expected_found}/{c.expected_searchable} "
                f"returned={c.returned} {' '.join(flags)}"
            )
