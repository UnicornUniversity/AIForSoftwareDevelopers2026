"""Append-only JSONL trace storage for LLM calls.

Records contain metadata only: component, role, model, endpoint, prompt
version, token counts, latency, estimated cost and a sanitised error message.
Prompt text, document contents and API keys are never written.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

STATUS_OK = "ok"
STATUS_ERROR = "error"
STATUS_BUDGET_EXCEEDED = "budget_exceeded"


def new_trace_id() -> str:
    return "tr_" + secrets.token_hex(8)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class TraceRecord:
    trace_id: str
    at: str
    component: str
    role: str
    model: str
    base_url: str
    prompt: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: str | None
    status: str
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict) -> TraceRecord:
        return cls(
            trace_id=str(payload["trace_id"]),
            at=str(payload["at"]),
            component=str(payload["component"]),
            role=str(payload["role"]),
            model=str(payload["model"]),
            base_url=str(payload["base_url"]),
            prompt=str(payload.get("prompt", "unversioned")),
            input_tokens=int(payload.get("input_tokens", 0)),
            output_tokens=int(payload.get("output_tokens", 0)),
            latency_ms=float(payload.get("latency_ms", 0.0)),
            estimated_cost_usd=(
                None
                if payload.get("estimated_cost_usd") is None
                else str(payload["estimated_cost_usd"])
            ),
            status=str(payload.get("status", STATUS_OK)),
            error=None if payload.get("error") is None else str(payload["error"]),
        )


class Tracer:
    """Appends trace records to a JSONL file and reads them back."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def record(self, record: TraceRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record.to_dict(), ensure_ascii=False)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def read(self) -> list[TraceRecord]:
        if not self.path.exists():
            return []
        records: list[TraceRecord] = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    payload = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    continue
                try:
                    records.append(TraceRecord.from_dict(payload))
                except (KeyError, TypeError, ValueError):
                    continue
        return records


def _percentile(values: Iterable[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = max(int(round(fraction * (len(ordered) - 1))), 0)
    return ordered[index]


def summarize(records: Iterable[TraceRecord]) -> dict:
    """Aggregate trace records for the report CLI."""
    items = list(records)
    from decimal import Decimal

    total_cost = Decimal(0)
    priced = 0
    unpriced = 0
    latencies: list[float] = []
    by_component: dict[str, dict] = {}
    by_role: dict[str, dict] = {}
    by_model: dict[str, dict] = {}
    status_counts: dict[str, int] = {}

    def bump(bucket: dict[str, dict], key: str, item: TraceRecord) -> None:
        entry = bucket.setdefault(
            key,
            {"calls": 0, "tokens": 0, "cost_usd": Decimal(0), "unpriced": 0},
        )
        entry["calls"] += 1
        entry["tokens"] += item.input_tokens + item.output_tokens
        if item.estimated_cost_usd is None:
            entry["unpriced"] += 1
        else:
            entry["cost_usd"] += Decimal(item.estimated_cost_usd)

    input_tokens = 0
    output_tokens = 0
    for record in items:
        input_tokens += record.input_tokens
        output_tokens += record.output_tokens
        latencies.append(record.latency_ms)
        status_counts[record.status] = status_counts.get(record.status, 0) + 1
        if record.estimated_cost_usd is None:
            unpriced += 1
        else:
            priced += 1
            total_cost += Decimal(record.estimated_cost_usd)
        bump(by_component, record.component, record)
        bump(by_role, record.role, record)
        bump(by_model, record.model, record)

    def serializable(bucket: dict[str, dict]) -> dict[str, dict]:
        return {
            key: {
                "calls": value["calls"],
                "tokens": value["tokens"],
                "cost_usd": str(value["cost_usd"]),
                "unpriced": value["unpriced"],
            }
            for key, value in sorted(bucket.items())
        }

    return {
        "total_calls": len(items),
        "ok_calls": status_counts.get(STATUS_OK, 0),
        "error_calls": status_counts.get(STATUS_ERROR, 0),
        "budget_exceeded_calls": status_counts.get(STATUS_BUDGET_EXCEEDED, 0),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "priced_calls": priced,
        "unpriced_calls": unpriced,
        "estimated_cost_usd": str(total_cost),
        "latency_ms": {
            "p50": round(_percentile(latencies, 0.50), 3) if latencies else 0.0,
            "p95": round(_percentile(latencies, 0.95), 3) if latencies else 0.0,
            "max": round(max(latencies), 3) if latencies else 0.0,
        },
        "by_component": serializable(by_component),
        "by_role": serializable(by_role),
        "by_model": serializable(by_model),
    }
