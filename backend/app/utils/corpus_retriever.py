"""Independent corpus retriever used to source ground-truth candidates that do
not depend on the RAG-under-test.

This module exists to break the ``ground_truth ⊆ what-the-RAG-can-find`` loop
in the retrieval evaluator: when the evaluator asks the same RAG for chunks
across query variations, systemic blind spots in that RAG are invisible to the
recall metric. Running a separate, lightweight retriever over the raw corpus
surfaces candidates the RAG might be missing entirely.

We use a minimal BM25 implementation (Okapi BM25) rather than pulling in a new
heavy dependency — the tokenisation is deliberately simple because the LLM
judge downstream makes the final relevance call.
"""

from __future__ import annotations

import math
import re
from typing import Iterable, List, Tuple


_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")

# BM25 hyperparameters — standard textbook defaults.
_BM25_K1 = 1.5
_BM25_B = 0.75


def tokenize(text: str) -> List[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def chunk_corpus(corpus: str, target_chars: int = 800) -> List[str]:
    """Split a raw corpus blob into roughly ``target_chars``-sized chunks on
    paragraph and sentence boundaries. Preserves sentence integrity where
    possible; falls back to hard slicing only for pathologically long runs.
    """
    if not corpus:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", corpus) if p.strip()]
    chunks: List[str] = []
    buf: List[str] = []
    buf_len = 0

    def flush() -> None:
        nonlocal buf, buf_len
        if buf:
            chunks.append(" ".join(buf).strip())
            buf = []
            buf_len = 0

    for para in paragraphs:
        if len(para) >= target_chars:
            flush()
            # split long paragraph on sentence boundaries
            sentences = re.split(r"(?<=[.!?])\s+", para)
            sub_buf: List[str] = []
            sub_len = 0
            for sent in sentences:
                if sub_len + len(sent) > target_chars and sub_buf:
                    chunks.append(" ".join(sub_buf).strip())
                    sub_buf, sub_len = [], 0
                if len(sent) > target_chars:
                    # fall back to hard slice for a single giant sentence
                    for i in range(0, len(sent), target_chars):
                        chunks.append(sent[i:i + target_chars].strip())
                else:
                    sub_buf.append(sent)
                    sub_len += len(sent)
            if sub_buf:
                chunks.append(" ".join(sub_buf).strip())
            continue

        if buf_len + len(para) > target_chars and buf:
            flush()
        buf.append(para)
        buf_len += len(para)

    flush()
    return [c for c in chunks if c]


class BM25Retriever:
    """Minimal Okapi BM25 retriever over a fixed list of chunks."""

    def __init__(self, chunks: List[str]):
        self.chunks = chunks
        self._tokenized: List[List[str]] = [tokenize(c) for c in chunks]
        self._doc_lens = [len(toks) for toks in self._tokenized]
        self._avgdl = (sum(self._doc_lens) / len(self._doc_lens)) if self._doc_lens else 0.0
        self._df: dict[str, int] = {}
        for toks in self._tokenized:
            for term in set(toks):
                self._df[term] = self._df.get(term, 0) + 1
        self._n = len(chunks)

    def _idf(self, term: str) -> float:
        df = self._df.get(term, 0)
        # Smoothed IDF (cannot go negative for common terms)
        return math.log(1 + (self._n - df + 0.5) / (df + 0.5))

    def score(self, query: str, doc_idx: int) -> float:
        q_terms = tokenize(query)
        if not q_terms or self._avgdl == 0:
            return 0.0
        doc_toks = self._tokenized[doc_idx]
        doc_len = self._doc_lens[doc_idx]
        if doc_len == 0:
            return 0.0
        tf_counts: dict[str, int] = {}
        for t in doc_toks:
            tf_counts[t] = tf_counts.get(t, 0) + 1

        total = 0.0
        for term in q_terms:
            tf = tf_counts.get(term, 0)
            if tf == 0:
                continue
            idf = self._idf(term)
            denom = tf + _BM25_K1 * (1 - _BM25_B + _BM25_B * doc_len / self._avgdl)
            total += idf * (tf * (_BM25_K1 + 1)) / denom
        return total

    def top_k(self, query: str, k: int = 10) -> List[Tuple[int, float]]:
        scored = [(i, self.score(query, i)) for i in range(self._n)]
        scored = [s for s in scored if s[1] > 0]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]


def retrieve_from_corpus(
    corpus_chunks: List[str],
    queries: Iterable[str],
    top_k_per_query: int = 10,
) -> List[str]:
    """Return unique chunk texts retrieved across all queries, ordered by the
    best rank any query achieved (rank-1 hits come first)."""
    if not corpus_chunks:
        return []
    retriever = BM25Retriever(corpus_chunks)
    best_rank: dict[str, int] = {}
    for q in queries:
        for rank, (idx, _score) in enumerate(retriever.top_k(q, k=top_k_per_query)):
            chunk = corpus_chunks[idx]
            prev = best_rank.get(chunk)
            if prev is None or rank < prev:
                best_rank[chunk] = rank
    return [c for c, _ in sorted(best_rank.items(), key=lambda x: x[1])]
