"""Permission-aware semantic index backed by local Qdrant and Hugging Face embeddings.

Lifecycle rules (Phase 5):

- Each source is chunked deterministically. A chunk key is
  ``<source_id>#<chunk_number>@<revision>`` where ``revision`` is a hash of the
  source content and access metadata, so a changed source produces new keys.
- ``sync`` upserts new or changed sources, removes chunks of changed sources'
  old revisions, and deletes chunks whose source no longer exists.
- ``rebuild`` drops the collection and manifest, then indexes everything again.
- The manifest records the last-indexed time, embedding model and chunking mode
  so the interface can show index status.

Permissions are applied inside the Qdrant query (role filter), and every hit is
resolved again against the current permitted source list before it is returned.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from qdrant_client import QdrantClient, models

from company_assistant.models import CompanyDocument, EmployeeContext, SearchResult
from company_assistant.security import filter_permitted

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
COLLECTION = "northstar_knowledge"
DEFAULT_INDEX_DIR = Path("data/index")
POINT_NAMESPACE = uuid.UUID("6f1c2a8e-5b8f-4c56-9a43-0b7c1e2d9f10")

ChunkingMode = Literal["document", "paragraph"]
Embedder = Callable[[Sequence[str]], list[list[float]]]


def create_embedder(model_name: str = EMBEDDING_MODEL) -> Embedder:
    """Load a local sentence-transformers model and return a batch embed function."""

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name)

    def embed(texts: Sequence[str]) -> list[list[float]]:
        vectors = model.encode(list(texts), normalize_embeddings=True)
        return [vector.tolist() for vector in vectors]

    return embed


def source_revision(document: CompanyDocument) -> str:
    """Hash everything that should trigger re-indexing when it changes."""

    fingerprint = json.dumps(
        {
            "title": document.title,
            "content": document.content,
            "roles": sorted(document.allowed_roles),
            "confidentiality": document.confidentiality,
            "status": document.metadata.get("status"),
            "state": document.metadata.get("state"),
        },
        sort_keys=True,
    )
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:12]


def chunk_document(document: CompanyDocument, mode: ChunkingMode) -> list[str]:
    """Split a source into readable chunks. Markdown headings are not chunks."""

    if mode == "document":
        return [" ".join(document.content.split())]
    paragraphs = [
        " ".join(part.split())
        for part in document.content.split("\n\n")
        if part.strip() and not part.strip().startswith("#")
    ]
    return paragraphs or [" ".join(document.content.split())]


@dataclass
class SyncReport:
    """What one synchronization changed."""

    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    unchanged: int = 0
    chunks_written: int = 0


@dataclass
class IndexStatus:
    """Information the interface shows to users."""

    last_indexed_at: str | None
    sources: int
    chunks: int
    embedding_model: str
    chunking: str


class KnowledgeIndex:
    """Local Qdrant collection plus a JSON manifest of indexed source revisions."""

    def __init__(
        self,
        index_dir: Path | None = DEFAULT_INDEX_DIR,
        *,
        embedder: Embedder | None = None,
        chunking: ChunkingMode = "document",
        embedding_model: str = EMBEDDING_MODEL,
        collection: str | None = None,
    ) -> None:
        self.index_dir = index_dir
        self.chunking = chunking
        self.embedding_model = embedding_model
        self.collection = collection or f"{COLLECTION}_{chunking}"
        self._embedder = embedder
        if index_dir is None:
            self.client = QdrantClient(":memory:")
            self.manifest_path: Path | None = None
        else:
            index_dir.mkdir(parents=True, exist_ok=True)
            # Local Qdrant allows one client per folder, so each chunking mode
            # gets its own storage folder.
            self.client = QdrantClient(path=str(index_dir / f"qdrant_{chunking}"))
            self.manifest_path = index_dir / f"manifest_{chunking}.json"
        self.manifest = self._load_manifest()

    def close(self) -> None:
        """Release the local storage lock."""

        self.client.close()

    # ----- embeddings -------------------------------------------------------

    @property
    def embed(self) -> Embedder:
        if self._embedder is None:
            self._embedder = create_embedder(self.embedding_model)
        return self._embedder

    # ----- manifest ---------------------------------------------------------

    def _empty_manifest(self) -> dict:
        return {
            "embedding_model": self.embedding_model,
            "chunking": self.chunking,
            "last_indexed_at": None,
            "sources": {},
        }

    def _load_manifest(self) -> dict:
        if self.manifest_path and self.manifest_path.exists():
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            if (
                manifest.get("embedding_model") == self.embedding_model
                and manifest.get("chunking") == self.chunking
                and self.client.collection_exists(self.collection)
            ):
                return manifest
        return self._empty_manifest()

    def _save_manifest(self) -> None:
        if self.manifest_path:
            self.manifest_path.write_text(
                json.dumps(self.manifest, indent=2), encoding="utf-8"
            )

    # ----- lifecycle --------------------------------------------------------

    def _ensure_collection(self, dimension: int) -> None:
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(
                    size=dimension, distance=models.Distance.COSINE
                ),
            )

    def _delete_points(self, point_ids: list[str]) -> None:
        if point_ids and self.client.collection_exists(self.collection):
            self.client.delete(
                self.collection,
                points_selector=models.PointIdsList(points=point_ids),
            )

    def sync(self, documents: Iterable[CompanyDocument]) -> SyncReport:
        """Bring the index in line with the current sources."""

        report = SyncReport()
        current = {document.source_id: document for document in documents}
        indexed: dict = self.manifest["sources"]

        for source_id in sorted(set(indexed) - set(current)):
            self._delete_points(indexed[source_id]["point_ids"])
            del indexed[source_id]
            report.deleted.append(source_id)

        for source_id, document in current.items():
            revision = source_revision(document)
            previous = indexed.get(source_id)
            if previous and previous["revision"] == revision:
                report.unchanged += 1
                continue

            chunks = chunk_document(document, self.chunking)
            vectors = self.embed([f"{document.title}\n{chunk}" for chunk in chunks])
            self._ensure_collection(len(vectors[0]))
            point_ids: list[str] = []
            points = []
            for number, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
                chunk_key = f"{source_id}#{number}@{revision}"
                point_id = str(uuid.uuid5(POINT_NAMESPACE, chunk_key))
                point_ids.append(point_id)
                points.append(
                    models.PointStruct(
                        id=point_id,
                        vector=vector,
                        payload={
                            "chunk_key": chunk_key,
                            "source_id": source_id,
                            "revision": revision,
                            "chunk_number": number,
                            "text": chunk,
                            "title": document.title,
                            "source_type": document.source_type,
                            "source_path": document.source_path,
                            "allowed_roles": sorted(document.allowed_roles),
                            "confidentiality": document.confidentiality,
                            "status": document.metadata.get("status"),
                            "occurred_at": document.occurred_at.isoformat()
                            if document.occurred_at
                            else None,
                        },
                    )
                )
            self.client.upsert(self.collection, points=points)
            if previous:
                stale = [pid for pid in previous["point_ids"] if pid not in point_ids]
                self._delete_points(stale)
                report.updated.append(source_id)
            else:
                report.added.append(source_id)
            indexed[source_id] = {"revision": revision, "point_ids": point_ids}
            report.chunks_written += len(points)

        self.manifest["last_indexed_at"] = datetime.now(UTC).isoformat(
            timespec="seconds"
        )
        self._save_manifest()
        return report

    def rebuild(self, documents: Iterable[CompanyDocument]) -> SyncReport:
        """Drop everything and index all sources from scratch."""

        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)
        self.manifest = self._empty_manifest()
        return self.sync(documents)

    def status(self) -> IndexStatus:
        sources = self.manifest["sources"]
        return IndexStatus(
            last_indexed_at=self.manifest["last_indexed_at"],
            sources=len(sources),
            chunks=sum(len(entry["point_ids"]) for entry in sources.values()),
            embedding_model=self.embedding_model,
            chunking=self.chunking,
        )

    # ----- search -----------------------------------------------------------

    def search(
        self,
        query: str,
        documents: Iterable[CompanyDocument],
        employee: EmployeeContext,
        *,
        limit: int = 4,
        min_score: float = 0.0,
    ) -> list[SearchResult]:
        """Return permitted sources ranked by their best-matching chunk.

        1. Qdrant only considers chunks whose ``allowed_roles`` contain the role.
        2. Each hit is resolved against the *current* permitted sources, so a
           stale or malformed index entry cannot reach the caller.
        3. Hits below ``min_score`` are dropped ("no good match" rule).
        """

        if not query.strip() or not self.client.collection_exists(self.collection):
            return []
        permitted = {doc.source_id: doc for doc in filter_permitted(documents, employee)}
        if not permitted:
            return []

        vector = self.embed([query])[0]
        response = self.client.query_points(
            self.collection,
            query=vector,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="allowed_roles",
                        match=models.MatchAny(any=[employee.role]),
                    )
                ]
            ),
            limit=max(limit * 5, 20),
            with_payload=True,
        )

        best: dict[str, float] = {}
        for point in response.points:
            payload = point.payload or {}
            source_id = payload.get("source_id")
            document = permitted.get(source_id)
            if document is None or payload.get("revision") != source_revision(document):
                continue
            if point.score < min_score:
                continue
            best[source_id] = max(best.get(source_id, -1.0), point.score)

        ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [
            SearchResult(document=permitted[source_id], score=score)
            for source_id, score in ranked
        ]


if __name__ == "__main__":
    # Usage: uv run python -m company_assistant.index [sync|rebuild] [document|paragraph]
    import sys

    from company_assistant.connectors import load_all_documents

    action = sys.argv[1] if len(sys.argv) > 1 else "sync"
    chunking_arg = sys.argv[2] if len(sys.argv) > 2 else "paragraph"
    if action not in {"sync", "rebuild"} or chunking_arg not in {"document", "paragraph"}:
        raise SystemExit("Usage: python -m company_assistant.index [sync|rebuild] [document|paragraph]")
    knowledge_index = KnowledgeIndex(chunking=chunking_arg)  # type: ignore[arg-type]
    sources = load_all_documents(Path("data/raw"))
    sync_report = (
        knowledge_index.rebuild(sources) if action == "rebuild" else knowledge_index.sync(sources)
    )
    print(f"{action}: {sync_report}")
    print(f"status: {knowledge_index.status()}")
    knowledge_index.close()
