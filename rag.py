"""
rag.py — Retrieval-Augmented Generation over a folder of documents, using a
local Ollama model. Standard library only (no third-party packages).

Pipeline:
    docs/*.md  ->  chunk by section  ->  embed each chunk (Ollama)
    question   ->  embed  ->  cosine top-k  ->  prompt with sources  ->  answer + citations

Everything runs locally and free against an Ollama server (http://localhost:11434).
"""

from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

# --- Configuration (override via environment variables) -----------------------

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
# One model serves both embeddings and generation, so a reviewer only needs a
# single `ollama pull`. Swap to a dedicated embed model (e.g. nomic-embed-text)
# by setting EMBED_MODEL if you prefer.
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3")
EMBED_MODEL = os.environ.get("EMBED_MODEL", CHAT_MODEL)
TOP_K = int(os.environ.get("TOP_K", "3"))
DOCS_DIR = Path(os.environ.get("DOCS_DIR", Path(__file__).parent / "docs"))


class OllamaUnavailable(RuntimeError):
    """Raised when the local Ollama server can't be reached."""


# --- Small HTTP helper --------------------------------------------------------

def _post(path: str, payload: dict, timeout: int = 120) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{OLLAMA_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise OllamaUnavailable(
            f"Could not reach Ollama at {OLLAMA_URL}. Is it running? "
            f"Install from https://ollama.com and run `ollama pull {CHAT_MODEL}`. "
            f"(underlying error: {e})"
        ) from e


# --- Data model ---------------------------------------------------------------

@dataclass
class Chunk:
    doc: str            # source file name, used as the citation
    heading: str        # section heading within the doc
    text: str
    embedding: list[float] = field(default_factory=list)


# --- Indexing -----------------------------------------------------------------

def load_chunks(docs_dir: Path = DOCS_DIR) -> list[Chunk]:
    """Read every .md file and split it into one chunk per '## ' section."""
    chunks: list[Chunk] = []
    for path in sorted(docs_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        # Split on level-2 headings; keep the heading with its body.
        sections = re.split(r"\n(?=## )", raw)
        for section in sections:
            section = section.strip()
            if not section or section.startswith("#") and len(section) < 20:
                continue
            heading_match = re.search(r"^#+\s*(.+)", section, re.MULTILINE)
            heading = heading_match.group(1).strip() if heading_match else path.stem
            chunks.append(Chunk(doc=path.name, heading=heading, text=section))
    if not chunks:
        raise RuntimeError(f"No documents found in {docs_dir}")
    return chunks


def embed(text: str) -> list[float]:
    out = _post("/api/embed", {"model": EMBED_MODEL, "input": text})
    vectors = out.get("embeddings") or []
    if not vectors:
        raise OllamaUnavailable("Ollama returned no embeddings.")
    return vectors[0]


def build_index(docs_dir: Path = DOCS_DIR) -> list[Chunk]:
    """Load chunks and attach an embedding to each. Call once at startup."""
    chunks = load_chunks(docs_dir)
    for chunk in chunks:
        chunk.embedding = embed(f"{chunk.heading}\n{chunk.text}")
    return chunks


# --- Retrieval ----------------------------------------------------------------

def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def retrieve(question: str, index: list[Chunk], top_k: int = TOP_K) -> list[Chunk]:
    q = embed(question)
    ranked = sorted(index, key=lambda c: _cosine(q, c.embedding), reverse=True)
    return ranked[:top_k]


# --- Generation ---------------------------------------------------------------

_ANSWER_SYSTEM = (
    "You are a helpful assistant for Lumina Coffee Co. staff. "
    "Answer ONLY from the provided sources. "
    "If the sources do not contain the answer, say you don't have that information. "
    "Be concise. After your answer, do not invent facts."
)


def _sources_block(chunks: list[Chunk]) -> str:
    return "\n\n".join(
        f"[Source {i+1}: {c.doc} — {c.heading}]\n{c.text}"
        for i, c in enumerate(chunks)
    )


def answer_question(question: str, index: list[Chunk], top_k: int = TOP_K) -> dict:
    """Retrieve, generate, and return the answer with its citations."""
    chunks = retrieve(question, index, top_k)
    prompt = (
        f"{_ANSWER_SYSTEM}\n\n"
        f"Sources:\n{_sources_block(chunks)}\n\n"
        f"Question: {question}\n\n"
        f"Answer (cite the source file names you used):"
    )
    out = _post("/api/generate", {
        "model": CHAT_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    })
    return {
        "answer": (out.get("response") or "").strip(),
        "citations": [{"doc": c.doc, "heading": c.heading} for c in chunks],
    }


def draft_email(instruction: str, index: list[Chunk], top_k: int = TOP_K) -> dict:
    """
    Produce a DRAFT email grounded in the docs. This never sends anything —
    the caller is responsible for the human-approval gate (see app.py).
    """
    chunks = retrieve(instruction, index, top_k)
    prompt = (
        "You are a customer-support assistant for Lumina Coffee Co. "
        "Write a short, polite email based on the request and the policy sources. "
        "Follow company policy exactly. Output only the email body.\n\n"
        f"Policy sources:\n{_sources_block(chunks)}\n\n"
        f"Request: {instruction}\n\nEmail draft:"
    )
    out = _post("/api/generate", {
        "model": CHAT_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3},
    })
    return {
        "draft": (out.get("response") or "").strip(),
        "citations": [{"doc": c.doc, "heading": c.heading} for c in chunks],
    }
