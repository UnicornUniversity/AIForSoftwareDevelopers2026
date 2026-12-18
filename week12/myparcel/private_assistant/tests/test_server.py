from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import private_assistant.server as server_module
import pytest
from private_assistant.assistant import Answer, Citation
from private_assistant.config import Settings
from private_assistant.server import create_server


def _get(url: str) -> tuple[int, str, bytes]:
    with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310 - loopback test
        return response.status, response.headers.get("Content-Type", ""), response.read()


def _post(url: str, payload: dict) -> tuple[int, dict]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        return response.status, json.loads(response.read())


def test_request_log_never_contains_the_question(
    fixtures_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake_answer(settings: Settings, question: str) -> Answer:
        return Answer(text="ok", citations=(), mode="deterministic")

    monkeypatch.setattr(server_module, "answer_question", fake_answer)
    server = create_server(Settings(data_dir=fixtures_root, port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[0], server.server_address[1]
        _post(
            f"http://{host}:{port}/api/ask",
            {"question": "confidential payroll total for Jana"},
        )
        captured = capsys.readouterr()
        assert "confidential payroll total" not in captured.err
        assert "[assistant] POST /api/ask" in captured.err
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_server_binds_loopback_and_serves_ui(
    fixtures_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_answer(settings: Settings, question: str) -> Answer:
        return Answer(
            text=f"Echo: {question}",
            citations=(Citation("financial-data/ledger.csv", "L-1002"),),
            mode="deterministic",
        )

    monkeypatch.setattr(server_module, "answer_question", fake_answer)
    server = create_server(Settings(data_dir=fixtures_root, port=0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address[0], server.server_address[1]
        assert host == "127.0.0.1"
        base = f"http://{host}:{port}"

        status, content_type, body = _get(f"{base}/api/health")
        assert status == 200
        assert "application/json" in content_type
        assert json.loads(body) == {"status": "ok"}

        status, content_type, body = _get(f"{base}/")
        assert status == 200
        assert "text/html" in content_type
        html = body.decode("utf-8")
        assert "Private Business Assistant" in html
        assert "Local only" in html
        assert "cdn" not in html.casefold()

        status, payload = _post(f"{base}/api/ask", {"question": "What are total expenses?"})
        assert status == 200
        assert payload["answer"] == "Echo: What are total expenses?"
        assert payload["mode"] == "deterministic"
        assert payload["sources"] == [
            {"source": "financial-data/ledger.csv", "locator": "L-1002"}
        ]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
