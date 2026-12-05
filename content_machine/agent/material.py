"""Evidence passages: the only things a research step may cite.

A passage is a short, addressable piece of the item's own material (a source
excerpt, the author's notes, stated experience or interpretation). Researchers
search passages with a deterministic keyword tool and must quote one verbatim;
code then checks the quote really is in that passage. A claim is "supported"
only when that check passes.
"""
from __future__ import annotations

import math
import re
from collections import Counter

MAX_PASSAGE_CHARS = 600
MAX_PASSAGES = 120
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_TOKEN = re.compile(r"[a-z0-9][a-z0-9+#.\-]*")
_STOP = frozenset(
    "a an and are as at be but by for from has have i in is it its of on or our so that the "
    "their there this to was we were what when which who will with you your".split()
)


def _chunks(text: str) -> list[str]:
    """Split text into sentence groups no longer than MAX_PASSAGE_CHARS."""
    pieces: list[str] = []
    current = ""
    for sentence in (part.strip() for part in _SENTENCE.split(text or "")):
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > MAX_PASSAGE_CHARS:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return [piece[:MAX_PASSAGE_CHARS * 2] for piece in pieces]


def build_passages(snapshot) -> list[dict]:
    """Addressable passages from one frozen editorial snapshot (JSON-safe)."""
    passages: list[dict] = []

    def add(prefix: str, kind: str, label: str, text: str | None) -> None:
        for index, chunk in enumerate(_chunks(text or ""), start=1):
            passages.append({"id": f"{prefix}:{index}", "kind": kind, "label": label, "text": chunk})

    context = snapshot.context
    for source in context.sources:
        if source.excerpt and source.excerpt.strip():
            add(f"src-{source.source_id}", "source", source.title or source.url, source.excerpt)
    add("notes", "notes", "Your notes", context.notes)
    add("experience", "experience", "Your experience", context.experience)
    add("interpretation", "interpretation", "Your interpretation", context.interpretation)
    return passages[:MAX_PASSAGES]


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall((text or "").lower()) if t not in _STOP]


def search(passages: list[dict], query: str, k: int = 4) -> list[dict]:
    """BM25-style keyword ranking. Deterministic, offline, no model call."""
    query_terms = set(tokens(query))
    if not query_terms or not passages:
        return []
    docs = [tokens(p["text"]) for p in passages]
    avg_len = sum(len(d) for d in docs) / len(docs) or 1.0
    df = Counter(term for doc in docs for term in set(doc))
    n = len(docs)
    scored = []
    for passage, doc in zip(passages, docs):
        tf = Counter(doc)
        score = 0.0
        for term in query_terms:
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            score += idf * freq * 2.2 / (freq + 1.2 * (0.25 + 0.75 * len(doc) / avg_len))
        if score > 0:
            scored.append((score, passage))
    scored.sort(key=lambda pair: -pair[0])
    return [passage for _, passage in scored[:k]]


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("’", "'").replace("“", '"')
                  .replace("”", '"')).strip().lower()


def quote_in(passage_text: str, quote: str, min_chars: int = 12) -> bool:
    """True when ``quote`` appears verbatim (whitespace/quote-style insensitive)."""
    needle = _normalise(quote)
    return len(needle) >= min_chars and needle in _normalise(passage_text)
