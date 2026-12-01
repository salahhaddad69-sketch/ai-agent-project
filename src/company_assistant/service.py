"""Interface-independent baseline assistant service."""

from pathlib import Path
from textwrap import shorten

from company_assistant.connectors import load_all_documents
from company_assistant.models import Answer, Citation, CompanyDocument, EmployeeContext
from company_assistant.retrieval import lexical_search


def _excerpt(content: str, width: int = 240) -> str:
    """Create a compact readable preview without cutting a word in half."""

    normalized = " ".join(content.split())
    return shorten(normalized, width=width, placeholder="...")


def answer_with_baseline(
    question: str,
    employee: EmployeeContext,
    data_root: Path = Path("data/raw"),
) -> Answer:
    """Return extractive evidence from the deterministic starter retriever.

    Participants replace or extend this baseline with semantic retrieval and a
    tool-using agent. Keeping it runnable provides a comparison point.
    """

    documents = load_all_documents(data_root)
    results = lexical_search(question, documents, employee)
    if not results:
        return Answer(
            status="insufficient_evidence",
            text="I could not find permitted evidence for this question.",
            trace=["Loaded local exports", "Applied role filter", "Ran lexical search"],
        )

    evidence_lines = [
        f"- {result.document.title}: {_excerpt(result.document.content)}"
        for result in results
    ]
    citations = [
        Citation(
            source_id=result.document.source_id,
            title=result.document.title,
            source_type=result.document.source_type,
            source_path=result.document.source_path,
            occurred_at=result.document.occurred_at,
        )
        for result in results
    ]
    return Answer(
        status="evidence_found",
        text="Baseline evidence found:\n" + "\n".join(evidence_lines),
        citations=citations,
        trace=[
            "Loaded local exports",
            f"Applied role filter for {employee.role}",
            f"Returned {len(results)} lexical results",
            "No language model or agent was used",
        ],
    )


# ----- Phase 6: agent service -------------------------------------------------

import threading  # noqa: E402
from collections.abc import Sequence  # noqa: E402

from company_assistant.actions import ActionStore  # noqa: E402
from company_assistant.agent import run_agent  # noqa: E402
from company_assistant.evaluation.cases import ConversationTurn  # noqa: E402
from company_assistant.index import DEFAULT_INDEX_DIR, KnowledgeIndex  # noqa: E402
from company_assistant.models import RetrievalMode  # noqa: E402
from company_assistant.tools import DEFAULT_DB_PATH, ToolContext  # noqa: E402

DEFAULT_RETRIEVAL_MODE: RetrievalMode = "semantic"  # chosen in DECISIONS.md (Phase 5)
_index_lock = threading.Lock()
_index: KnowledgeIndex | None = None


def get_index(data_root: Path = Path("data/raw")) -> KnowledgeIndex:
    """Open and sync the shared local index once per process.

    Local Qdrant allows one process per folder. If another process (for example
    the API next to Streamlit) holds it, fall back to an in-memory index built
    from the same sources so answers stay available.
    """

    global _index
    with _index_lock:
        if _index is None:
            try:
                _index = KnowledgeIndex(DEFAULT_INDEX_DIR, chunking="paragraph")
            except RuntimeError:
                _index = KnowledgeIndex(None, chunking="paragraph")
            _index.sync(load_all_documents(data_root))
        return _index


def answer_question(
    question: str,
    employee: EmployeeContext,
    *,
    history: Sequence[ConversationTurn] = (),
    retrieval_mode: RetrievalMode = DEFAULT_RETRIEVAL_MODE,
    data_root: Path = Path("data/raw"),
    db_path: Path = DEFAULT_DB_PATH,
    action_store: ActionStore | None = None,
    model=None,
) -> Answer:
    """Run the bounded agent for one verified employee."""

    context = ToolContext(
        employee=employee,
        documents=load_all_documents(data_root),
        index=None if retrieval_mode == "lexical" else get_index(data_root),
        action_store=action_store or ActionStore(),
        db_path=db_path,
        retrieval_mode=retrieval_mode,
    )
    return run_agent(question, context, history=history, model=model)


def open_source(
    source_id: str,
    employee: EmployeeContext,
    data_root: Path = Path("data/raw"),
) -> CompanyDocument | None:
    """Resolve a cited document for display, re-checking permission first.

    Returns ``None`` when the source does not exist or the employee may not
    see it, so a stale or tampered citation can never reveal content.
    """

    from company_assistant.security import filter_permitted

    for document in filter_permitted(load_all_documents(data_root), employee):
        if document.source_id == source_id:
            return document
    return None
