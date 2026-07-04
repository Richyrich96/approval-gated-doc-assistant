"""
app.py — a tiny HTTP server for the Approval-Gated Support & Onboarding Assistant.

Standard library only. Serves the web UI and three JSON endpoints:

    POST /api/ask      {question}        -> an answer with citations, OR a draft
                                            action that is held for approval
    POST /api/approve  {draft, to}       -> records the (simulated) send
    GET  /                                -> the web UI

The key idea: the assistant will happily *answer* questions on its own, but any
*action* (e.g. emailing a customer) is returned as a DRAFT and never executed
until a human approves it. Approvals are written to a local `outbox.log`
(a SIMULATED outbox — this demo never sends real email).

Run:  python3 app.py     then open http://localhost:8000
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import rag

HERE = Path(__file__).parent
WEB = HERE / "web"
OUTBOX = HERE / "outbox.log"
PORT = 8000

# Built lazily on first request so the UI still loads if Ollama isn't running yet.
_INDEX: list[rag.Chunk] | None = None

# Words that signal the user is asking the assistant to *act*, not just answer.
_ACTION_RE = re.compile(
    r"\b(draft|write|send|reply|email|compose|respond)\b", re.IGNORECASE
)


def get_index() -> list[rag.Chunk]:
    global _INDEX
    if _INDEX is None:
        _INDEX = rag.build_index()
    return _INDEX


def _is_action(question: str) -> bool:
    return bool(_ACTION_RE.search(question))


class Handler(BaseHTTPRequestHandler):
    # --- helpers ---
    def _send_json(self, obj: dict, status: int = 200) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def log_message(self, *args):  # quieter console
        return

    # --- routing ---
    def do_GET(self):
        path = "index.html" if self.path in ("/", "") else self.path.lstrip("/")
        # Serve only files that live inside web/ (no path traversal).
        target = (WEB / path).resolve()
        if not str(target).startswith(str(WEB.resolve())) or not target.is_file():
            self.send_error(404)
            return
        ctype = {
            ".html": "text/html", ".js": "application/javascript",
            ".css": "text/css",
        }.get(target.suffix, "application/octet-stream")
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        try:
            if self.path == "/api/ask":
                self._handle_ask()
            elif self.path == "/api/approve":
                self._handle_approve()
            else:
                self.send_error(404)
        except rag.OllamaUnavailable as e:
            self._send_json({"type": "error", "message": str(e)}, status=503)
        except Exception as e:  # keep the demo forgiving
            self._send_json({"type": "error", "message": str(e)}, status=500)

    # --- endpoints ---
    def _handle_ask(self):
        body = self._read_json()
        question = (body.get("question") or "").strip()
        if not question:
            self._send_json({"type": "error", "message": "Empty question."}, 400)
            return
        index = get_index()
        if _is_action(question):
            # Action requested -> produce a DRAFT and hold it for approval.
            result = rag.draft_email(question, index)
            self._send_json({
                "type": "draft",
                "draft": result["draft"],
                "citations": result["citations"],
                "note": "This is a draft. Nothing is sent until a human approves it.",
            })
        else:
            result = rag.answer_question(question, index)
            self._send_json({
                "type": "answer",
                "answer": result["answer"],
                "citations": result["citations"],
            })

    def _handle_approve(self):
        body = self._read_json()
        draft = (body.get("draft") or "").strip()
        to = (body.get("to") or "customer@example.com").strip()
        if not draft:
            self._send_json({"type": "error", "message": "Nothing to send."}, 400)
            return
        # SIMULATED send: append to a local outbox log. No real email is sent.
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with OUTBOX.open("a", encoding="utf-8") as f:
            f.write(f"--- SENT {stamp} to {to} ---\n{draft}\n\n")
        self._send_json({"type": "sent", "to": to, "at": stamp})


def main():
    print(f"Approval-Gated Assistant running at http://localhost:{PORT}")
    print("(First question builds the document index via Ollama — give it a few seconds.)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
