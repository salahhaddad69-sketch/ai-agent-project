"""One entry point for the three retrieval modes compared in the evaluation.

- ``lexical``: the unchanged starter baseline (word overlap).
- ``semantic``: meaning-based search in the local Qdrant index.
- ``hybrid``: Reciprocal Rank Fusion (RRF) of the lexical and semantic rankings.

Hybrid scoring (documented for the evaluation report):

    rrf_score(source) = sum over both rankings of 1 / (RRF_K + rank)

A source ranked high by both retrievers wins. ``RRF_K = 60`` is the commonly
used default and dampens the influence of any single ranking.

"No good match" rule: semantic and hybrid return nothing when no permitted
source reaches ``MIN_SEMANTIC_SCORE`` (cosine similarity). An empty result is
the signal the agent later uses to abstain instead of answering from unrelated
documents. Lexical keeps its original behavior so it stays a faithful baseline.
"""

from collections.abc import Iterable

from company_assistant.index import KnowledgeIndex
from company_assistant.models import (
    CompanyDocument,
    EmployeeContext,
    RetrievalMode,
    SearchResult,
)
from company_assistant.retrieval import lexical_search

RRF_K = 60
MIN_SEMANTIC_SCORE = 0.35
CANDIDATES_PER_RETRIEVER = 10


def hybrid_search(
    query: str,
    documents: Iterable[CompanyDocument],
    employee: EmployeeContext,
    index: KnowledgeIndex,
    *,
    limit: int = 4,
    min_score: float = MIN_SEMANTIC_SCORE,
) -> list[SearchResult]:
    """Fuse lexical and semantic rankings with Reciprocal Rank Fusion."""

    documents = list(documents)
    semantic = index.search(
        query,
        documents,
        employee,
        limit=CANDIDATES_PER_RETRIEVER,
        min_score=min_score,
    )
    if not semantic:
        return []
    lexical = lexical_search(query, documents, employee, limit=CANDIDATES_PER_RETRIEVER)

    scores: dict[str, float] = {}
    by_id: dict[str, CompanyDocument] = {}
    for ranking in (lexical, semantic):
        for rank, result in enumerate(ranking, start=1):
            source_id = result.document.source_id
            scores[source_id] = scores.get(source_id, 0.0) + 1.0 / (RRF_K + rank)
            by_id[source_id] = result.document

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]
    return [SearchResult(document=by_id[sid], score=score) for sid, score in ranked]


def search(
    query: str,
    documents: Iterable[CompanyDocument],
    employee: EmployeeContext,
    *,
    mode: RetrievalMode,
    index: KnowledgeIndex | None = None,
    limit: int = 4,
) -> list[SearchResult]:
    """Run one retrieval mode. Permissions are applied inside every mode."""

    if mode == "lexical":
        return lexical_search(query, documents, employee, limit=limit)
    if index is None:
        raise ValueError(f"The {mode} mode requires a KnowledgeIndex")
    if mode == "semantic":
        return index.search(
            query, documents, employee, limit=limit, min_score=MIN_SEMANTIC_SCORE
        )
    return hybrid_search(query, documents, employee, index, limit=limit)
