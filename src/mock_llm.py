"""Deterministic LLM fallback.

Used when OPENAI_API_KEY is unset or FORCE_MOCK_LLM is on. Produces a citation-
grounded answer by extracting the most relevant sentences from the retrieved
chunks. The output is intentionally extractive and stable
across runs so the demo is reproducible.

This module also provides a hashing-based embedding fallback so the project
indexes successfully even on a machine that cannot download a model.
"""
from __future__ import annotations

import hashlib
import re
from typing import Iterable

import numpy as np

from .utils import clean_text, truncate

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def _split_sentences(text: str) -> list[str]:
    text = clean_text(text)
    if not text:
        return []
    parts: list[str] = []
    for block in text.split("\n\n"):
        # Keep checklists and numbered steps with their introductory sentence.
        # Splitting them after the first period can lose the actual procedure.
        if re.match(r"(?:[-*]|\d+\.)\s", block) or block.startswith("```"):
            if parts and parts[-1].endswith(":"):
                parts[-1] += "\n\n" + block
            else:
                parts.append(block)
        else:
            parts.extend(_SENT_SPLIT.split(block))
    return [p.strip() for p in parts if p.strip()]


_STOP_WORDS = frozenset(
    "am an and are as at be before by can could did do does for from had has have how if in into "
    "is it its may me my of on or our please should tell than that the their these this to use used "
    "was we were what when where which who why will with would you your".split()
)
_NO_EVIDENCE = (
    "I could not find relevant material in the local knowledge base for this question. "
    "Please rephrase, or escalate to a hardware engineer for a topic-specific answer."
)


def evidence_terms(text: str) -> set[str]:
    """Compare whole terms, preserving RTL identifiers like always_ff."""
    return set(re.findall(r"[a-z0-9_]{2,}", text.lower())) - _STOP_WORDS


def source_label(chunk: dict) -> str:
    source = chunk.get("source", "unknown")
    section = chunk.get("section")
    return f"{source} › {section}" if section else source


def cited_labels(text: str, chunks: list[dict]) -> list[str]:
    """Return only labels both present in the answer and supplied as context."""
    labels = dict.fromkeys(source_label(c) for c in chunks)
    return [label for label in labels if f"[{label}]" in text]


def compose_answer(query: str, chunks: list[dict]) -> str:
    """Extractive, citation-aware answer. Stable across runs."""
    query_terms = evidence_terms(query)
    excerpts: list[str] = []
    seen: set[str] = set()

    def relevance(chunk: dict) -> int:
        heading = evidence_terms(chunk.get("section", ""))
        body = evidence_terms(chunk.get("text", ""))
        return 2 * len(heading & query_terms) + len(body & query_terms)

    for chunk in sorted(chunks, key=relevance, reverse=True):
        if len(excerpts) == 3:
            break
        sentences = _split_sentences(chunk.get("text", ""))
        if not sentences:
            continue
        scored = sorted(
            ((len(evidence_terms(s) & query_terms), -i, s) for i, s in enumerate(sentences)),
            reverse=True,
        )
        picked: list[str] = []
        for score, _, sent in scored:
            if not score or len(picked) >= 2:
                break
            key = sent[:80]
            if key in seen:
                continue
            seen.add(key)
            picked.append(sent)
        if picked:
            excerpt = "\n\n".join(picked)
            excerpts.append(f"{excerpt}\n\n[{source_label(chunk)}]")

    if not excerpts:
        return _NO_EVIDENCE
    answer = "\n\n".join(excerpts) + (
        "\n\n*This deterministic answer quotes the cited sources as general guidance.*"
    )
    return answer


# ---------------------------------------------------------------------------
# Hashing-based embedding fallback
# ---------------------------------------------------------------------------

_EMBED_DIM = 384


def _hash_token(token: str, dim: int) -> int:
    h = hashlib.md5(token.encode("utf-8")).digest()
    return int.from_bytes(h[:4], "little") % dim


def hash_embed(texts: Iterable[str], dim: int = _EMBED_DIM) -> np.ndarray:
    """Bag-of-hashed-tokens with L2 normalization. Deterministic, dependency-free."""
    out = []
    for text in texts:
        vec = np.zeros(dim, dtype=np.float32)
        for tok in re.findall(r"[a-zA-Z_]{2,}", (text or "").lower()):
            idx = _hash_token(tok, dim)
            vec[idx] += 1.0
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        out.append(vec)
    if not out:
        return np.zeros((0, dim), dtype=np.float32)
    return np.vstack(out).astype(np.float32)


__all__ = ["cited_labels", "compose_answer", "evidence_terms", "hash_embed", "source_label", "truncate"]
