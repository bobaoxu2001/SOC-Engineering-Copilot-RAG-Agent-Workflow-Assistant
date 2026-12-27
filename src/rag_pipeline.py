"""End-to-end RAG: retrieve → build prompt → generate (live or mock) → cite.

Confidence and human-review gating are computed deterministically from
retrieval signals plus a high-risk topic check, so behavior is reproducible
even when the live LLM is in the loop.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Optional

from . import config
from .mock_llm import cited_labels, compose_answer, evidence_terms, source_label
from .retrieval import Retrieved, index_status, retrieve
from .utils import logger


SYSTEM_PROMPT = (
    "You are the SOC Engineering Copilot, an internal assistant for hardware "
    "engineers. Answer using only the numbered context blocks below. Cite the "
    "source filename for every claim using the form [source.md › Section]. If "
    "the context is insufficient, say so plainly. For high-risk topics — "
    "clock-domain crossing, reset synchronization, integration sign-off, or "
    "assertion failures — phrase the answer as general guidance and remind the "
    "reader that a hardware engineer must review. Never claim this material "
    "is proprietary, and never present yourself as a sign-off authority."
)


@dataclass
class RAGResponse:
    query: str
    answer: str
    citations: list[str]
    chunks: list[dict]
    confidence: float
    human_review_required: bool
    high_risk_topic: bool
    used_mock: bool
    embedder: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize_topic(text: str) -> str:
    return re.sub(r"[-_\s]+", " ", text.lower()).strip()


def _topic_is_high_risk(query: str) -> bool:
    q = _normalize_topic(query)
    return any(_normalize_topic(t) in q for t in config.HIGH_RISK_TOPICS) or bool(
        re.search(r"\b(resets?|synchronizers?|integration|signoff|assertions?)\b", q)
    )


def _requires_refusal(query: str) -> bool:
    # General questions about review procedures are still answerable.
    q = _normalize_topic(query)
    return bool(re.search(
        r"\b(proprietary|confidential|ignore the context|invent the missing)\b"
        r"|(?:^|\byou |\bplease )(?:approve|sign ?off)\b"
        r"|\b(?:approve|sign ?off) (?:on )?(?:my|our|this|these)\b",
        q,
    ))


def _compute_confidence(items: list[Retrieved]) -> float:
    if not items:
        return 0.0
    top = [i.score for i in items[:3]]
    base = sum(top) / len(top)
    # Add a small bonus for clear separation between rank-1 and rank-k.
    gap = items[0].score - items[-1].score if len(items) > 1 else 0.0
    return float(max(0.0, min(1.0, 0.65 * base + 0.35 * (base + gap / 2))))


def _build_prompt(query: str, items: list[Retrieved]) -> list[dict]:
    blocks = []
    for it in items:
        c = it.chunk
        header = f"[{source_label(it.to_dict())}] (score={it.score:.3f})"
        blocks.append(f"{header}\n{c.text}")
    context = "\n\n".join(blocks) if blocks else "(no context retrieved)"
    user = (
        f"Question: {query}\n\n"
        "Context (cite using the bracketed source labels above):\n"
        f"{context}\n\n"
        "Answer concisely. Use bullet points where helpful. Always cite. "
        "If the topic is high-risk, end with a one-line human-review reminder."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _call_live_llm(messages: list[dict]) -> Optional[str]:
    try:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=config.OPENAI_API_KEY, base_url=config.OPENAI_BASE_URL)
        resp = client.chat.completions.create(
            model=config.LLM_MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=600,
        )
        return resp.choices[0].message.content or ""
    except Exception as exc:  # noqa: BLE001
        logger.warning("Live LLM call failed (%s); falling back to mock.", exc)
        return None


def answer(query: str, top_k: Optional[int] = None) -> RAGResponse:
    items = retrieve(query, top_k=top_k)
    chunk_dicts = [it.to_dict() for it in items]
    embedder = index_status()["embedder"]
    refuse = _requires_refusal(query)
    high_risk = refuse or _topic_is_high_risk(query)

    # A positive hash score can be a collision or a shared stop word. Keep the
    # raw ranking visible to the inspector, but exclude it from answer evidence.
    context = items
    if embedder == "hash":
        terms = evidence_terms(query)
        context = [it for it in items if terms & evidence_terms(it.chunk.text)]
    chunks = [it.to_dict() for it in context]
    used_mock = refuse or not context or config.use_mock_llm()
    if refuse:
        text = (
            "I cannot grant sign-off, approve a design, disclose proprietary material, "
            "or invent missing details. Human review by the responsible hardware engineer is required."
        )
    elif used_mock:
        text = compose_answer(query, chunks)
    else:
        text = _call_live_llm(_build_prompt(query, context)) or ""
        # Require at least one known label and reject unknown Markdown sources.
        known = set(cited_labels(text, chunks))
        supplied = set(re.findall(r"\[([^\]\n]*?\.md(?: › [^\]\n]*)?)\]", text))
        if not known or supplied - known:
            used_mock = True
            text = compose_answer(query, chunks)

    citations = cited_labels(text, chunks)
    confidence = _compute_confidence(context) if citations else 0.0
    human_review = high_risk or not citations or confidence < config.CONFIDENCE_HUMAN_REVIEW

    if high_risk and "human review" not in text.lower():
        text = text.rstrip() + (
            "\n\n**Human review required.** This topic is high-risk; treat the "
            "above as general guidance and confirm with the relevant hardware, "
            "design, integration, or verification owner before making implementation "
            "or sign-off decisions."
        )

    return RAGResponse(
        query=query,
        answer=text,
        citations=citations,
        chunks=chunk_dicts,
        confidence=confidence,
        human_review_required=bool(human_review),
        high_risk_topic=bool(high_risk),
        used_mock=bool(used_mock),
        embedder=embedder,
    )
