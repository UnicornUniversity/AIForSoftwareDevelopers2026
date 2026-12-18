"""Loopback-only HTTP UI for the private assistant."""

from __future__ import annotations

import json
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .assistant import MAX_QUESTION_CHARS, AssistantUnavailable, answer_question
from .config import Settings

_UI_PATH = Path(__file__).with_name("ui.html")
_MAX_BODY_BYTES = 8192
_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "connect-src 'self'; img-src 'none'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class AssistantHandler(BaseHTTPRequestHandler):
    server_version = "MyParcelPrivateAssistant/1.0"
    sys_version = ""
    settings: Settings

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        status = args[1] if len(args) > 1 else "-"
        path = self.path.split("?", 1)[0]
        sys.stderr.write(f"[assistant] {self.command} {path} -> {status}\n")

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP)
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        self._send(status, _json_bytes(payload), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        path = self.path.split("?", 1)[0]
        if path in {"/", "/index.html"}:
            try:
                body = _UI_PATH.read_bytes()
            except OSError:
                self._json(500, {"error": "The local UI file is missing."})
                return
            self._send(200, body, "text/html; charset=utf-8")
            return
        if path == "/api/health":
            self._json(200, {"status": "ok"})
            return
        self._json(404, {"error": "Not found."})

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        if self.path.split("?", 1)[0] != "/api/ask":
            self._json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Invalid request length."})
            return
        if length <= 0 or length > _MAX_BODY_BYTES:
            self._json(413, {"error": "Request body is empty or too large."})
            return
        if "application/json" not in self.headers.get("Content-Type", ""):
            self._json(415, {"error": "Content-Type must be application/json."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"error": "Invalid JSON."})
            return
        question = payload.get("question") if isinstance(payload, dict) else None
        if not isinstance(question, str):
            self._json(400, {"error": "The 'question' field must be a string."})
            return
        if len(question) > MAX_QUESTION_CHARS:
            self._json(
                400,
                {"error": f"The question must be at most {MAX_QUESTION_CHARS} characters."},
            )
            return

        try:
            answer = answer_question(self.settings, question)
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
            return
        except AssistantUnavailable as exc:
            self._json(503, {"error": str(exc)})
            return
        except Exception:  # noqa: BLE001 - return a generic message, never a document dump
            self._json(500, {"error": "The assistant could not answer this question."})
            return

        self._json(
            200,
            {
                "answer": answer.text,
                "mode": answer.mode,
                "notice": answer.notice,
                "sources": [
                    {"source": citation.source, "locator": citation.locator}
                    for citation in answer.citations
                ],
            },
        )

    def do_HEAD(self) -> None:  # noqa: N802 - stdlib naming
        self.do_GET()


def create_server(settings: Settings | None = None) -> ThreadingHTTPServer:
    resolved = (settings or Settings.from_env()).validated()
    bind_host = "127.0.0.1" if resolved.host == "localhost" else resolved.host

    class Server(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in bind_host else socket.AF_INET
        daemon_threads = True

    handler = type("BoundAssistantHandler", (AssistantHandler,), {"settings": resolved})
    return Server((bind_host, resolved.port), handler)


def run_server(settings: Settings | None = None) -> None:
    resolved = (settings or Settings.from_env()).validated()
    server = create_server(resolved)
    host, port = server.server_address[0], server.server_address[1]
    print(f"Private Business Assistant: http://{host}:{port}")
    print("Loopback only. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
