"""Deterministic extraction of commercial terms from local contracts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .documents import read_text_within
from .security import iter_safe_files

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.MULTILINE)
_RATE_RE = re.compile(r"€\s*(\d{1,3}(?:[.,]\d{1,2})?)\s*per\s*m³", re.IGNORECASE)
_AMOUNT_RE = re.compile(r"€\s*([\d,]+)")


class ContractDataError(ValueError):
    """Raised when a contract fixture cannot be parsed."""


@dataclass(frozen=True)
class Term:
    value: str
    source: str
    locator: str


@dataclass(frozen=True)
class RateTerm:
    label: str
    value: str
    source: str
    locator: str


@dataclass(frozen=True)
class ContractExtract:
    name: str
    document_id: str | None
    kind: str
    source: str
    effective: Term | None
    term: Term | None
    payment: Term | None
    liability: Term | None
    cancellation: Term | None
    rates: tuple[RateTerm, ...]


def _plain(text: str) -> str:
    text = re.sub(r"\*{1,3}", "", text)
    text = re.sub(r"^\s*-\s*", "", text.strip(), flags=re.MULTILINE)
    return re.sub(r"\s+", " ", text).strip()


def _section_at(text: str, index: int) -> str:
    current = "Preamble"
    for match in _HEADING_RE.finditer(text):
        if match.start() > index:
            break
        current = match.group(2).strip()
    return current


def _term(
    text: str, match: re.Match[str] | None, source: str, value: str | None = None
) -> Term | None:
    if match is None:
        return None
    return Term(
        value=value if value is not None else _plain(match.group(0)),
        source=source,
        locator=_section_at(text, match.start()),
    )


def _line_block(text: str, start: int) -> str:
    """Return a bullet's text including indented continuation lines."""
    line_end = text.find("\n", start)
    if line_end == -1:
        return text[start:]
    parts = [text[start:line_end]]
    cursor = line_end + 1
    while cursor < len(text):
        next_end = text.find("\n", cursor)
        if next_end == -1:
            next_end = len(text)
        line = text[cursor:next_end]
        if not line.strip():
            break
        if line.lstrip().startswith(("-", "#")) or not line[:1].isspace():
            break
        parts.append(line)
        cursor = next_end + 1
    return "\n".join(parts)


def _cancellation(text: str, source: str) -> Term | None:
    for match in re.finditer(
        r"(?im)^\s*-\s+.*?cancellation.*$", text
    ):
        block = _line_block(text, match.start())
        value = re.sub(
            r"(?i)^cancellation(?:\s+terms)?\s*:\s*", "", _plain(block)
        ).strip()
        if value:
            return Term(value=value, source=source, locator=_section_at(text, match.start()))

    # Noordzee has no "Cancellation:" bullet; capture its whole section.
    for heading in _HEADING_RE.finditer(text):
        if "cancellation" not in heading.group(2).casefold():
            continue
        body_start = heading.end()
        next_heading = _HEADING_RE.search(text, body_start)
        body_end = next_heading.start() if next_heading else len(text)
        body = text[body_start:body_end]
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        value = _plain(" ".join(lines))
        if value:
            return Term(
                value=value,
                source=source,
                locator=heading.group(2).strip(),
            )
    return None


def _supplier_name(text: str, fallback: str) -> str:
    match = re.search(r"(?im)^\s*-\s+\*\*Supplier:\*\*\s*(.+)$", text)
    if match:
        return match.group(1).split(",")[0].strip()
    return fallback


def _title_name(text: str) -> str:
    match = re.search(r"(?m)^#\s+(.+)$", text)
    if not match:
        return "unlabelled document"
    title = match.group(1).strip()
    if " — " in title:
        title = title.split(" — ", 1)[0].strip()
    return title


def _document_id(text: str) -> str | None:
    match = re.search(
        r"(?im)^\s*-\s+\*\*(?:Contract|Document|Agreement|Policy) ID:\*\*\s*(\S+)",
        text,
    )
    return match.group(1).strip() if match else None


def _rates(text: str, source: str) -> tuple[RateTerm, ...]:
    rates: list[RateTerm] = []
    seen: set[tuple[str, str]] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 2:
            continue
        rate_match = _RATE_RE.search(cells[-1])
        if not rate_match:
            continue
        label = cells[0]
        value = f"€{rate_match.group(1)} per m³"
        key = (label.casefold(), value)
        if key in seen:
            continue
        seen.add(key)
        rates.append(
            RateTerm(
                label=label,
                value=value,
                source=source,
                locator=f"{_section_at(text, text.find(line))} · {label}",
            )
        )

    for match in _RATE_RE.finditer(text):
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.end())
        if line_end == -1:
            line_end = len(text)
        context_line = text[line_start:line_end].strip()
        if context_line.startswith("|"):
            continue
        context = context_line.casefold()
        if "maximum standard rate" in context:
            label = "Maximum standard rate (Czech–Netherlands lanes)"
        elif "indicative" in context or "planning assumption" in context:
            label = "Indicative groupage rate (above 10 m³, not binding until quoted)"
        else:
            label = "Quoted rate"
        value = f"€{match.group(1)} per m³"
        key = (label.casefold(), value)
        if key in seen:
            continue
        seen.add(key)
        rates.append(
            RateTerm(
                label=label,
                value=value,
                source=source,
                locator=_section_at(text, match.start()),
            )
        )
    return tuple(rates)


def parse_contract(text: str, source: str) -> ContractExtract:
    title = _title_name(text)
    supplier = _supplier_name(text, title)
    is_policy = "policy" in title.casefold()
    name = "Internal Purchasing Policy" if is_policy else supplier

    effective_match = re.search(
        r"(?i)\*{0,2}effective:?\*{0,2}\s*(\d{4}-\d{2}-\d{2})", text
    )
    if effective_match is None:
        effective_match = re.search(
            r"(?i)effective\s+(\d{4}-\d{2}-\d{2})", text
        )
    effective = _term(
        text,
        effective_match,
        source,
        effective_match.group(1) if effective_match else None,
    )

    term_match = re.search(r"(?im)^\s*-\s+\*\*Term:\*\*\s*(.+)$", text)
    term_value = None
    if term_match:
        term_value = re.sub(
            r"(?i)^term\s*:\s*", "", _plain(_line_block(text, term_match.start()))
        ).strip()
    term = _term(text, term_match, source, term_value)

    payment_match = re.search(
        r"(?i)\*{0,2}(?:default\s+)?payment period:?\*{0,2}\s*(\d+)\s*days",
        text,
    )
    payment = _term(
        text,
        payment_match,
        source,
        f"{payment_match.group(1)} days" if payment_match else None,
    )

    liability_match = re.search(
        r"(?i)\*{0,2}liability limit"
        r"(?:\s+should be at least)?\s*:?\s*\*{0,2}\s*€\s*([\d,]+)",
        text,
    )
    liability = _term(
        text,
        liability_match,
        source,
        f"€{liability_match.group(1)}" if liability_match else None,
    )

    return ContractExtract(
        name=name,
        document_id=_document_id(text),
        kind="policy" if is_policy else "contract",
        source=source,
        effective=effective,
        term=term,
        payment=payment,
        liability=liability,
        cancellation=_cancellation(text, source),
        rates=_rates(text, source),
    )


def extract_contracts(root: Path, max_file_bytes: int = 2_000_000) -> tuple[ContractExtract, ...]:
    contracts: list[ContractExtract] = []
    for scanned in iter_safe_files(root, max_file_bytes=max_file_bytes):
        if not scanned.relative.startswith("contracts/"):
            continue
        try:
            text = read_text_within(root, scanned.relative)
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        if not text.strip():
            continue
        contracts.append(parse_contract(text, scanned.relative))
    return tuple(contracts)


def matching_contracts(
    contracts: tuple[ContractExtract, ...], question: str
) -> tuple[ContractExtract, ...]:
    """Select contracts named in the question, else all if terms were requested."""
    query = question.casefold()
    aliases = {
        "van dijk": ("van dijk", "vandijk"),
        "maas": ("maas", "waal"),
        "noordzee": ("noordzee",),
        "internal purchasing policy": ("policy", "internal purchasing"),
    }
    selected: list[ContractExtract] = []
    for contract in contracts:
        name = contract.name.casefold()
        matched = False
        for alias, needles in aliases.items():
            if alias in name and any(needle in query for needle in needles):
                matched = True
                break
        if not matched:
            tokens = [
                token
                for token in re.findall(r"[a-z]{4,}", name)
                if token
                not in {
                    "transport",
                    "cargo",
                    "groupage",
                    "internal",
                    "purchasing",
                    "policy",
                    "supplier",
                    "contract",
                    "terms",
                    "agreement",
                }
            ]
            matched = any(token in query for token in tokens)
        if matched:
            selected.append(contract)
    return tuple(selected)


def contract_term_lines(contract: ContractExtract, fields: set[str]) -> list[str]:
    """Render requested fields as readable lines (no numbers are recomputed)."""
    lines: list[str] = []
    if "term" in fields and contract.term:
        lines.append(f"{contract.name} — term: {contract.term.value.rstrip('.')}.")
    if "payment" in fields and contract.payment:
        lines.append(f"{contract.name} — payment period: {contract.payment.value}.")
    if "liability" in fields and contract.liability:
        lines.append(f"{contract.name} — liability limit: {contract.liability.value}.")
    if "cancellation" in fields and contract.cancellation:
        lines.append(f"{contract.name} — cancellation: {contract.cancellation.value}")
    if "effective" in fields and contract.effective:
        lines.append(f"{contract.name} — effective: {contract.effective.value}.")
    if "rates" in fields and contract.rates:
        for rate in contract.rates:
            lines.append(f"{contract.name} — {rate.label}: {rate.value}.")
    return lines
