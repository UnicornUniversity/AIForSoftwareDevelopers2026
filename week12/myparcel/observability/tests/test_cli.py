from __future__ import annotations

import json

from observability.cli import main
from observability.tracer import Tracer, TraceRecord


def write_trace(path) -> None:
    Tracer(path).record(
        TraceRecord(
            trace_id="tr_cli",
            at="2026-12-14T10:00:00+00:00",
            component="owner_agent",
            role="agent",
            model="deepseek-chat",
            base_url="https://api.deepseek.com/v1",
            prompt="agent.owner@v1",
            input_tokens=200,
            output_tokens=100,
            latency_ms=50.0,
            estimated_cost_usd="0.000164",
            status="ok",
            error=None,
        )
    )


def test_report_json(tmp_path, capsys) -> None:
    trace = tmp_path / "traces.jsonl"
    write_trace(trace)
    assert main(["report", "--file", str(trace), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_calls"] == 1
    assert data["total_tokens"] == 300
    assert data["estimated_cost_usd"] == "0.000164"
    assert data["by_component"]["owner_agent"]["calls"] == 1


def test_report_human_output(tmp_path, capsys) -> None:
    trace = tmp_path / "traces.jsonl"
    write_trace(trace)
    assert main(["report", "--file", str(trace)]) == 0
    output = capsys.readouterr().out
    assert "Calls: 1" in output
    assert "By component:" in output
    assert "owner_agent" in output


def test_report_missing_file_returns_error(tmp_path, capsys) -> None:
    missing = tmp_path / "missing.jsonl"
    assert main(["report", "--file", str(missing)]) == 1
    assert "not found" in capsys.readouterr().err.lower()
