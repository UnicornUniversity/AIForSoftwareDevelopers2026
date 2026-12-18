from __future__ import annotations

from decimal import Decimal

from observability.tracer import Tracer, TraceRecord, summarize


def make_record(**overrides) -> TraceRecord:
    values = {
        "trace_id": "tr_1",
        "at": "2026-12-14T10:00:00+00:00",
        "component": "partner_scout",
        "role": "drafter",
        "model": "deepseek-chat",
        "base_url": "https://api.deepseek.com/v1",
        "prompt": "scout.drafter@v1",
        "input_tokens": 100,
        "output_tokens": 50,
        "latency_ms": 120.0,
        "estimated_cost_usd": "0.000082",
        "status": "ok",
        "error": None,
    }
    values.update(overrides)
    return TraceRecord(**values)


def test_record_and_read_roundtrip(tmp_path) -> None:
    tracer = Tracer(tmp_path / "nested" / "traces.jsonl")
    first = make_record()
    second = make_record(trace_id="tr_2", role="agent", status="error", error="HTTP 500")
    tracer.record(first)
    tracer.record(second)
    assert tracer.read() == [first, second]


def test_read_skips_malformed_lines_and_missing_file(tmp_path) -> None:
    path = tmp_path / "traces.jsonl"
    assert Tracer(path).read() == []
    path.write_text(
        'not json\n[]\n{"trace_id": "tr_1"}\n',
        encoding="utf-8",
    )
    assert Tracer(path).read() == []


def test_summarize_aggregates_calls_tokens_cost_and_latency() -> None:
    records = [
        make_record(),
        make_record(
            trace_id="tr_2",
            role="agent",
            component="owner_agent",
            model="qwen3.5:4b",
            input_tokens=10,
            output_tokens=5,
            latency_ms=40.0,
            estimated_cost_usd=None,
            status="error",
            error="timeout",
        ),
        make_record(
            trace_id="tr_3",
            input_tokens=0,
            output_tokens=0,
            latency_ms=0.0,
            estimated_cost_usd=None,
            status="budget_exceeded",
            error="budget",
        ),
    ]
    summary = summarize(records)
    assert summary["total_calls"] == 3
    assert summary["ok_calls"] == 1
    assert summary["error_calls"] == 1
    assert summary["budget_exceeded_calls"] == 1
    assert summary["input_tokens"] == 110
    assert summary["output_tokens"] == 55
    assert summary["total_tokens"] == 165
    assert summary["priced_calls"] == 1
    assert summary["unpriced_calls"] == 2
    assert Decimal(summary["estimated_cost_usd"]) == Decimal("0.000082")
    assert summary["latency_ms"]["max"] == 120.0
    assert summary["by_component"]["partner_scout"]["calls"] == 2
    assert summary["by_role"]["agent"]["tokens"] == 15
    assert summary["by_model"]["qwen3.5:4b"]["unpriced"] == 1
