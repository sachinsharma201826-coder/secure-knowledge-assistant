"""Hybrid retrieval: BM25 + dense embeddings, fused with RRF, reranked by a cross-encoder.

Security property: the index is partitioned by access scope. A caller's query only ever
runs against the partition built from chunks their team can read, so restricted chunks are
never scored, ranked or counted (not even in BM25 IDF statistics).
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from .config import Settings
from .ingestion import Chunk

log = logging.getLogger(__name__)

_STOP = set(
    "a an the of to in on for and or is are be by with what how when where who which do does "
    "i my me we our you your can must should it its this that as at from if any".split()
)


_SUMMARY_RE = re.compile(r"frequently asked|appendi|glossary", re.I)


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", text.lower())
    return [t for t in toks if t not in _STOP]


@dataclass
class Hit:
    chunk: Chunk
    score: float  # final score (rerank logit if reranker on, else fused score)
    rerank: float | None = None

    @property
    def relevance(self) -> float:
        """0..1 confidence from the cross-encoder logit."""
        if self.rerank is None:
            return self.score
        return 1 / (1 + math.exp(-self.rerank))


class Models:
    """Lazy holder for the embedding and reranker models (shared across partitions)."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._emb = None
        self._rr = None

    @property
    def embedder(self):
        if self._emb is None and self.settings.use_dense:
            from fastembed import TextEmbedding

            self._emb = TextEmbedding(self.settings.embedding_model, cache_dir=str(self.settings.model_cache))
        return self._emb

    @property
    def reranker(self):
        if self._rr is None and self.settings.use_reranker:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._rr = TextCrossEncoder(self.settings.reranker_model, cache_dir=str(self.settings.model_cache))
        return self._rr

    def embed(self, texts: list[str], query: bool = False) -> np.ndarray:
        emb = self.embedder
        if query:
            vecs = list(emb.query_embed(texts))
        else:
            vecs = list(emb.passage_embed(texts))
        m = np.array(vecs, dtype=np.float32)
        return m / np.linalg.norm(m, axis=1, keepdims=True)


class Partition:
    """A self-contained search index over a fixed set of chunks."""

    def __init__(self, chunks: list[Chunk], vectors: np.ndarray | None, models: Models, settings: Settings):
        self.chunks = chunks
        self.vectors = vectors
        self.models = models
        self.settings = settings
        self.bm25 = BM25Okapi([tokenize(c.index_text) for c in chunks]) if chunks else None

    def search(self, query: str, k: int | None = None) -> list[Hit]:
        if not self.chunks or not query.strip():
            return []
        s = self.settings
        k = k or s.top_k
        n = len(self.chunks)
        ranked_lists: list[np.ndarray] = []

        q_toks = tokenize(query)
        if q_toks:
            bm = self.bm25.get_scores(q_toks)
            order = np.argsort(-bm)[: s.candidate_k]
            ranked_lists.append(order[bm[order] > 0])

        if self.vectors is not None:
            qv = self.models.embed([query], query=True)[0]
            sims = self.vectors @ qv
            ranked_lists.append(np.argsort(-sims)[: s.candidate_k])

        # Reciprocal Rank Fusion
        fused: dict[int, float] = {}
        for lst in ranked_lists:
            for rank, idx in enumerate(lst):
                fused[int(idx)] = fused.get(int(idx), 0.0) + 1.0 / (60 + rank + 1)
        if not fused:
            return []
        pool = sorted(fused, key=fused.get, reverse=True)[: s.rerank_pool]

        rr = self.models.reranker
        if rr is not None:
            scores = list(rr.rerank(query, [self.chunks[i].index_text for i in pool]))
            hits = []
            for i, sc in zip(pool, scores):
                c = self.chunks[i]
                # Summary chapters (FAQ, appendices, glossary) restate facts from the authoritative
                # sections; prefer the authoritative one so the citation points at the real rule.
                adj = s.summary_penalty if c.parent_title and _SUMMARY_RE.search(c.parent_title) else 0.0
                hits.append(Hit(c, float(sc) - adj, float(sc) - adj))
        else:
            hits = [Hit(self.chunks[i], fused[i]) for i in pool]
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: min(k, n)]


class Index:
    """All chunks plus one search partition per access scope."""

    def __init__(self, chunks: list[Chunk], settings: Settings, scopes: list[frozenset[str]]):
        self.settings = settings
        self.chunks = chunks
        self.by_key = {(c.doc_id, c.section_id): c for c in chunks}
        self.models = Models(settings)
        vectors = self._embed_cached(chunks) if settings.use_dense else None
        self.partitions: dict[frozenset[str], Partition] = {}
        for scope in scopes:
            idx = [i for i, c in enumerate(chunks) if c.team in scope]
            sub_vecs = vectors[idx] if vectors is not None else None
            self.partitions[scope] = Partition([chunks[i] for i in idx], sub_vecs, self.models, settings)
        log.info("index built: %d chunks, %d partitions", len(chunks), len(self.partitions))

    def _embed_cached(self, chunks: list[Chunk]) -> np.ndarray:
        """Embed chunk texts, caching by content hash so restarts are fast."""
        import hashlib

        h = hashlib.sha256(self.settings.embedding_model.encode())
        for c in chunks:
            h.update(c.index_text.encode())
        path = self.settings.cache_dir / f"emb-{h.hexdigest()[:16]}.npy"
        if path.exists():
            return np.load(path)
        vecs = self.models.embed([c.index_text for c in chunks])
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, vecs)
        return vecs

    def partition_for(self, allowed_teams: frozenset[str]) -> Partition:
        part = self.partitions.get(allowed_teams)
        if part is None:  # fail closed: unknown scope sees nothing
            return Partition([], None, self.models, self.settings)
        return part
