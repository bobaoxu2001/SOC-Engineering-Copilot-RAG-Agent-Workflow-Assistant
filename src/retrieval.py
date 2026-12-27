"""Top-k retrieval over the FAISS index built by ingestion.py.

The default retriever remains dense FAISS search. A lightweight lexical scorer
and hybrid dense+lexical mode are included for evaluation comparisons without
adding another dependency.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from threading import Lock
from typing import Optional

from . import config
from .ingestion import Chunk, build_or_load_index, chunk_to_dict, embed_texts
from .mock_llm import evidence_terms, hash_embed
from .utils import truncate


@dataclass
class Retrieved:
    rank: int
    score: float
    chunk: Chunk
    likely_relevant: bool
    dense_score: float | None = None
    lexical_score: float | None = None

    def to_dict(self) -> dict:
        d = chunk_to_dict(self.chunk)
        d.update(
            {"rank": self.rank, "score": float(self.score), "likely_relevant": self.likely_relevant}
        )
        if self.dense_score is not None:
            d["dense_score"] = float(self.dense_score)
        if self.lexical_score is not None:
            d["lexical_score"] = float(self.lexical_score)
        return d


# Streamlit runs one script thread per session. A cold cache must have a
# single builder, and a failed refresh must leave the last usable bundle intact.
_state_lock = Lock()
_bundle: dict | None = None


def _state() -> dict:
    global _bundle
    with _state_lock:
        if _bundle is None:
            _bundle = build_or_load_index()
        return _bundle


def reset_state() -> None:
    global _bundle
    with _state_lock:
        _bundle = None


def rebuild_index() -> dict:
    global _bundle
    with _state_lock:
        _bundle = build_or_load_index(force=True)
        return _bundle


_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "") if len(t) > 1]


def _filter_chunks(chunks: list[Chunk], source_filter: Optional[list[str]]) -> list[tuple[int, Chunk]]:
    if not source_filter:
        return list(enumerate(chunks))
    allowed = set(source_filter)
    return [(i, c) for i, c in enumerate(chunks) if c.source in allowed]


def _normalize(values: dict[int, float]) -> dict[int, float]:
    if not values:
        return {}
    lo = min(values.values())
    hi = max(values.values())
    if math.isclose(lo, hi):
        return {k: 1.0 if v > 0 else 0.0 for k, v in values.items()}
    return {k: (v - lo) / (hi - lo) for k, v in values.items()}


def _lexical_scores(query: str, candidates: list[tuple[int, Chunk]]) -> dict[int, float]:
    """Return dependency-free BM25-like lexical scores for candidate chunks."""
    query_terms = _tokens(query)
    if not query_terms or not candidates:
        return {}

    query_counts = Counter(query_terms)
    docs = {idx: _tokens(f"{chunk.source} {chunk.section} {chunk.text}") for idx, chunk in candidates}
    n_docs = len(docs)
    avg_len = sum(len(toks) for toks in docs.values()) / max(n_docs, 1)
    doc_freq = {
        term: sum(1 for toks in docs.values() if term in toks)
        for term in query_counts
    }

    scores: dict[int, float] = {}
    k1 = 1.2
    b = 0.75
    for idx, toks in docs.items():
        counts = Counter(toks)
        doc_len = max(len(toks), 1)
        score = 0.0
        for term, q_weight in query_counts.items():
            tf = counts.get(term, 0)
            if tf == 0:
                continue
            df = doc_freq.get(term, 0)
            idf = math.log(1 + (n_docs - df + 0.5) / (df + 0.5))
            denom = tf + k1 * (1 - b + b * doc_len / max(avg_len, 1))
            score += q_weight * idf * (tf * (k1 + 1) / denom)
        if score > 0:
            scores[idx] = score
    return scores


def _limit(top_k: int | None) -> int:
    k = config.TOP_K_DEFAULT if top_k is None else top_k
    if type(k) is not int or k < 1:
        raise ValueError("top_k must be a positive integer")
    return k


def _dense_scores(query: str, bundle: dict, candidates: set[int] | None, limit: int) -> dict[int, float]:
    """Return the best allowed matches from the same index snapshot as the chunks."""
    size = len(bundle["chunks"])
    if size == 0 or (candidates is not None and not candidates):
        return {}

    # Never compare a cached hashing index to unrelated neural embeddings.
    if bundle["embedder"] == "hash":
        query_vec = hash_embed([query])
    else:
        query_vec, embedder = embed_texts([query])
        if embedder != bundle["embedder"]:
            raise RuntimeError("Index and query embedders differ. Rebuild the index.")
    if query_vec.shape[0] == 0:
        return {}

    # A selective source filter can exclude every hit in a fixed oversampling
    # window. Grow only when needed and never request more rows than exist.
    n = min(limit, size)
    while True:
        scores, indexes = bundle["index"].search(query_vec, n)
        matches = {}
        for score, i in zip(scores[0], indexes[0]):
            if 0 <= i < size and (candidates is None or i in candidates):
                matches[int(i)] = float(score)
                if len(matches) == limit:
                    return matches
        if n == size:
            return matches
        n = min(size, n * 2)


def retrieve(query: str, top_k: int | None = None, source_filter: Optional[list[str]] = None) -> list[Retrieved]:
    if not query or not query.strip():
        return []
    k = _limit(top_k)
    bundle = _state()
    chunks = bundle["chunks"]
    allowed = {i for i, _ in _filter_chunks(chunks, source_filter)} if source_filter else None
    scores = _dense_scores(query, bundle, allowed, k)
    if scores and bundle["embedder"] == "hash":
        # A long natural-language query can rank only stop-word matches and
        # hash collisions. Retry once on the content terms in the same index.
        terms = evidence_terms(query)
        if terms and not any(terms & evidence_terms(chunks[i].text) for i in scores):
            focused = " ".join(sorted(terms))
            if focused != query.lower():
                retry = _dense_scores(focused, bundle, allowed, k)
                if any(terms & evidence_terms(chunks[i].text) for i in retry):
                    scores = retry
    return [
        Retrieved(rank=rank, score=score, chunk=chunks[idx], likely_relevant=score >= config.RELEVANCE_THRESHOLD)
        for rank, (idx, score) in enumerate(scores.items(), start=1)
    ]


def retrieve_lexical(
    query: str, top_k: int | None = None, source_filter: Optional[list[str]] = None
) -> list[Retrieved]:
    if not query or not query.strip():
        return []
    k = _limit(top_k)
    chunks: list[Chunk] = _state()["chunks"]
    candidates = _filter_chunks(chunks, source_filter)
    scores = _lexical_scores(query, candidates)
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
    out = [
        Retrieved(
            rank=rank,
            score=float(score),
            chunk=chunks[idx],
            likely_relevant=float(score) > 0,
            lexical_score=float(score),
        )
        for rank, (idx, score) in enumerate(ranked, start=1)
    ]
    return out


def retrieve_hybrid(
    query: str,
    top_k: int | None = None,
    source_filter: Optional[list[str]] = None,
    dense_weight: float = 0.70,
) -> list[Retrieved]:
    """Blend dense FAISS similarity with dependency-free lexical matching."""
    if not query or not query.strip():
        return []
    k = _limit(top_k)
    if not 0 <= dense_weight <= 1:
        raise ValueError("dense_weight must be in [0, 1]")
    bundle = _state()
    chunks = bundle["chunks"]
    candidates = _filter_chunks(chunks, source_filter)
    allowed = {idx for idx, _ in candidates} if source_filter else None

    dense_raw = _dense_scores(query, bundle, allowed, max(8 * max(k, config.TOP_K_DEFAULT), 20))
    lexical_raw = _lexical_scores(query, candidates)
    dense_norm = _normalize(dense_raw)
    lexical_norm = _normalize(lexical_raw)
    lexical_weight = 1.0 - dense_weight

    indexes = set(dense_norm) | set(lexical_norm)
    scored = []
    for idx in indexes:
        score = dense_weight * dense_norm.get(idx, 0.0) + lexical_weight * lexical_norm.get(idx, 0.0)
        scored.append((idx, score))
    ranked = sorted(scored, key=lambda item: (-item[1], item[0]))[:k]
    return [
        Retrieved(
            rank=rank,
            score=float(score),
            chunk=chunks[idx],
            likely_relevant=float(score) >= config.RELEVANCE_THRESHOLD,
            dense_score=dense_raw.get(idx, 0.0),
            lexical_score=lexical_raw.get(idx, 0.0),
        )
        for rank, (idx, score) in enumerate(ranked, start=1)
    ]


def compare_retrieval_methods(query: str, top_k: int | None = None) -> dict[str, list[dict]]:
    """Return dense and hybrid retrieval results for transparent side-by-side review."""
    k = _limit(top_k)
    return {
        "dense": retrieved_summary(retrieve(query, top_k=k)),
        "hybrid": retrieved_summary(retrieve_hybrid(query, top_k=k)),
    }


def retrieved_summary(items: list[Retrieved]) -> list[dict]:
    out = []
    for item in items:
        d = item.to_dict()
        d["snippet"] = truncate(d["text"], 240)
        out.append(d)
    return out


def index_status() -> dict:
    bundle = _state()
    chunks = bundle["chunks"]
    sources = sorted({c.source for c in chunks})
    return {
        "n_chunks": len(chunks),
        "n_sources": len(sources),
        "sources": sources,
        "embedder": bundle["embedder"],
    }
