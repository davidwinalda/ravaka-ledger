"""Short-context baselines: lexical retrieval (BM25) and a recent window.

These exist to make the comparison honest. The point of the ledger is not
that retrieval is badly implemented; it is that retrieval has to guess which
slice of the past matters, while full replay does not.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .context import estimate_tokens
from .events import Event

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text)]


@dataclass(frozen=True)
class Chunk:
    event_id: str
    start: int
    end: int
    text: str

    @property
    def label(self) -> str:
        return f"{self.event_id}:L{self.start}-L{self.end}"


def chunk_events(events: list[Event], lines_per_chunk: int = 30, overlap: int = 5) -> list[Chunk]:
    chunks: list[Chunk] = []
    for event in events:
        lines = event.lines
        if len(lines) <= lines_per_chunk:
            chunks.append(Chunk(event.id, 1, len(lines), event.content))
            continue
        step = max(1, lines_per_chunk - overlap)
        for start in range(0, len(lines), step):
            end = min(len(lines), start + lines_per_chunk)
            text = "\n".join(lines[start:end])
            chunks.append(Chunk(event.id, start + 1, end, text))
            if end == len(lines):
                break
    return chunks


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.docs = [tokenize(chunk.text) for chunk in chunks]
        self.doc_freqs: list[Counter] = [Counter(doc) for doc in self.docs]
        self.lengths = [len(doc) for doc in self.docs]
        self.avgdl = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0
        df: Counter = Counter()
        for doc in self.docs:
            df.update(set(doc))
        n = len(self.docs)
        self.idf = {term: math.log(1 + (n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    def search(self, query: str, k: int = 8) -> list[tuple[float, Chunk]]:
        terms = tokenize(query)
        scores: list[tuple[float, Chunk]] = []
        for index, chunk in enumerate(self.chunks):
            freqs = self.doc_freqs[index]
            length = self.lengths[index] or 1
            score = 0.0
            for term in terms:
                if term not in freqs:
                    continue
                freq = freqs[term]
                denom = freq + self.k1 * (1 - self.b + self.b * length / (self.avgdl or 1))
                score += self.idf.get(term, 0.0) * freq * (self.k1 + 1) / denom
            if score > 0:
                scores.append((score, chunk))
        scores.sort(key=lambda pair: pair[0], reverse=True)
        return scores[:k]


def render_excerpts(chunks: list[Chunk]) -> str:
    blocks: list[str] = []
    for chunk in chunks:
        numbered = "\n".join(
            f"{line_no:>6}  {line}"
            for line_no, line in enumerate(chunk.text.splitlines(), start=chunk.start)
        )
        blocks.append(f"[{chunk.event_id} | lines {chunk.start}-{chunk.end}]\n{numbered}")
    return "\n\n".join(blocks)


def rag_messages(question: str, chunks: list[Chunk]) -> list[dict]:
    system = (
        "You answer questions about a long session using only the excerpts below. "
        "Each excerpt is labeled with its ledger event id and absolute line numbers. "
        "Cite a fact as [E000042] or [E000042:L10-L14]. If the excerpts do not contain "
        "the answer, say so instead of guessing."
    )
    user = f"Excerpts:\n\n{render_excerpts(chunks)}\n\nQuestion: {question}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def recent_window_messages(question: str, events: list[Event], max_tokens: int = 120_000) -> list[dict]:
    """The classic fallback: keep only the most recent slice of history."""
    blocks: list[str] = []
    used = 0
    for event in reversed(events):
        block = f"[{event.id} | {event.kind}]\n{event.content}"
        cost = len(block) // 4
        if used + cost > max_tokens:
            break
        blocks.append(block)
        used += cost
    blocks.reverse()
    system = (
        "You answer questions about a long session using only the recent window below. "
        "Cite facts as [E000042] or [E000042:L10-L14]. If the answer is not in the window, say so."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n\n".join(blocks) + f"\n\nQuestion: {question}"},
    ]


def messages_tokens(messages: list[dict]) -> int:
    return estimate_tokens(messages)
