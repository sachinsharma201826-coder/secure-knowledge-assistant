"""KnowledgeService: the single enforcement point for access control.

Every interface (LangGraph agent, MCP tools, HTTP API) reaches document content only
through these methods, and every method requires a Principal built from a verified API key.
"""
from __future__ import annotations

import hmac
import time
from dataclasses import dataclass

from .access import NOT_FOUND, TEAM_POLICY, Principal
from .config import Settings, get_settings
from .ingestion import Chunk, load_documents
from .retrieval import Hit, Index


class NotFoundError(Exception):
    """Raised for missing AND forbidden content. Same message for both."""

    def __init__(self) -> None:
        super().__init__(NOT_FOUND)


@dataclass
class SourceInfo:
    doc_id: str
    title: str
    team: str
    version: str
    date: str
    sections: list[dict]


class KnowledgeService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.documents, self.superseded = load_documents(self.settings.docs_dir, self.settings.chunking)
        chunks = [c for d in self.documents for c in d.chunks]
        scopes = list(set(TEAM_POLICY.values()))
        self.index = Index(chunks, self.settings, scopes)

    # ------------------------------------------------------------------ search
    def search(self, principal: Principal, query: str, top_k: int | None = None) -> list[Hit]:
        top_k = max(1, min(int(top_k or self.settings.top_k), 20))
        hits = self.index.partition_for(principal.allowed_teams).search(query, top_k)
        # Defence in depth: re-check every hit even though the partition is already scoped.
        return [h for h in hits if principal.can_read(h.chunk.team)]

    # ------------------------------------------------------------------ section
    def get_section(self, principal: Principal, doc_id: str, section_id: str) -> Chunk:
        """Return a section, or raise NotFoundError for missing *or* forbidden content.

        Both paths run the same steps (lookup, comparison, fixed minimum duration),
        so neither the message, the status code nor the timing tells them apart.
        """
        start = time.perf_counter()
        chunk = self.index.by_key.get((str(doc_id).strip(), str(section_id).strip()))
        team = chunk.team if chunk is not None else "__none__"
        allowed = any(hmac.compare_digest(team, t) for t in sorted(principal.allowed_teams))
        ok = chunk is not None and allowed
        # Pad to a fixed floor so lookups take near-constant time.
        remaining = 0.005 - (time.perf_counter() - start)
        if remaining > 0:
            time.sleep(remaining)
        if not ok:
            raise NotFoundError()
        return chunk

    # ------------------------------------------------------------------ sources
    def list_sources(self, principal: Principal) -> list[SourceInfo]:
        out = []
        for d in self.documents:  # superseded versions are never listed
            if principal.can_read(d.team):
                out.append(
                    SourceInfo(
                        doc_id=d.doc_id,
                        title=d.title,
                        team=d.team,
                        version=d.version,
                        date=d.date,
                        sections=[
                            {"section_id": c.section_id, "title": c.section_title, "parent": c.parent_title}
                            for c in d.chunks
                        ],
                    )
                )
        return out


_service: KnowledgeService | None = None


def get_service() -> KnowledgeService:
    global _service
    if _service is None:
        _service = KnowledgeService()
    return _service
