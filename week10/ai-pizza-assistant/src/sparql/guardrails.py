"""Keep generated queries read-only and bounded.

The queries are built by application code from validated identifiers, not from
raw model text, so this is a belt-and-braces check. It runs anyway: a future
change that starts interpolating a model string should fail here rather than
mutating the graph or calling out to a remote endpoint.
"""

from __future__ import annotations

import re

from rdflib import Graph

from src.config import MAX_ROWS

FORBIDDEN = re.compile(
    r"\b(INSERT|DELETE|LOAD|CLEAR|CREATE|DROP|COPY|MOVE|ADD|WITH|SERVICE|"
    r"FROM\s+NAMED|USING\s+NAMED)\b",
    re.IGNORECASE,
)
READ_FORMS = ("SELECT", "ASK", "CONSTRUCT", "DESCRIBE")


class UnsafeQueryError(ValueError):
    """The query is not a single read-only SPARQL statement."""


def validate_query(query: str, max_rows: int = MAX_ROWS) -> str:
    """Return the query with a LIMIT, or raise UnsafeQueryError."""
    text = query.strip().rstrip(";").strip()
    if not text:
        raise UnsafeQueryError("empty query")
    if FORBIDDEN.search(text):
        raise UnsafeQueryError("query contains a write, remote, or update clause")
    first = _first_keyword(text)
    if first not in READ_FORMS:
        raise UnsafeQueryError(f"query must start with {'/'.join(READ_FORMS)}")
    if first in ("SELECT", "CONSTRUCT", "DESCRIBE") and not re.search(
        r"\bLIMIT\s+\d+\b", text, re.IGNORECASE
    ):
        text = f"{text}\nLIMIT {int(max_rows)}"
    return text


def _first_keyword(text: str) -> str:
    """The first real keyword, skipping PREFIX/BASE lines and comments."""
    remaining = text
    while True:
        remaining = remaining.lstrip()
        if remaining.startswith("#"):
            _, _, remaining = remaining.partition("\n")
            continue
        keyword = remaining[:6].upper()
        if keyword.startswith("PREFIX") or keyword.startswith("BASE"):
            _, _, remaining = remaining.partition("\n")
            continue
        break
    match = re.match(r"([A-Za-z]+)", remaining)
    return match.group(1).upper() if match else ""


def run_query(graph: Graph, query: str) -> list[dict]:
    """Validate, execute, and return plain dictionaries.

    SELECT yields one dictionary per row, ASK a single ``{"ask": bool}``
    disposition, and CONSTRUCT/DESCRIBE one dictionary per triple, so every
    read-only form the guardrail allows can be rendered by the same caller.
    """
    safe = validate_query(query)
    result = graph.query(safe)
    if result.type == "ASK":
        return [{"ask": bool(result.askAnswer)}]
    if result.type in ("CONSTRUCT", "DESCRIBE"):
        return [
            {"subject": str(subject), "predicate": str(predicate), "object": str(obj)}
            for subject, predicate, obj in result
        ]
    return [row.asdict() for row in result]
