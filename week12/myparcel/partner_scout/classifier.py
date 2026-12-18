"""Deterministic reply classification and commercial-term extraction."""

from __future__ import annotations

import re

from .corpus import normalize_city
from .schemas import Evidence, ExtractedTerms, MailMessage, ReplyResult, RouteOption

_ARROW_ROUTE_RE = re.compile(
    r"(?P<origin>[A-ZÀ-Ý][\wÀ-ÿ&.' -]{1,40}?)\s*(?:→|->)\s*"
    r"(?P<destination>[A-ZÀ-Ý][\wÀ-ÿ&.' -]{1,40}?)(?=[:：,.;\n]|$)"
)
_CITY_PAIR_RE = re.compile(
    r"\b(Rotterdam|Amsterdam|Utrecht|Den Haag|Nijmegen|Breda|Eindhoven|Praag|Prague|Brno)"
    r"\s*[–-]\s*"
    r"(Rotterdam|Amsterdam|Utrecht|Den Haag|Nijmegen|Breda|Eindhoven|Praag|Prague|Brno)\b",
    re.IGNORECASE,
)
_RATE_RE = re.compile(r"€\s*(\d+(?:[.,]\d+)?)\s*per\s*m³", re.IGNORECASE)
_CAPACITY_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*m³\s*per\s*(week|dag|rit)", re.IGNORECASE
)
_LEAD_TIME_RE = re.compile(
    r"doorlooptijd\s*:?\s*(?:van\s*)?(\d+)\s*(?:(?:tot|en met|[-–])\s*(\d+)\s*)?"
    r"(?:werkdagen|dagen)",
    re.IGNORECASE,
)
_MIN_VOLUME_RE = re.compile(
    r"(?:minimaal|minimale boeking(?: van)?)\s+(\d+(?:[.,]\d+)?)\s*m³",
    re.IGNORECASE,
)

_CONDITION_MARKERS = (
    "minimaal",
    "minimale boeking",
    "exclusief",
    "inclusief",
    "annulering",
    "boeken uiterlijk",
    "toeslag",
    "ophaalplaats",
    "alleen als",
    "geen vaste",
    "hangt af",
    "groupage",
    "tarief kunnen wij pas",
)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" -\t")


def _number(value: str) -> float:
    return float(value.replace(",", "."))


def _frequency(text: str) -> str | None:
    value = text.casefold()
    if "twee afvaarten" in value or "twee keer per week" in value:
        return "twice weekly"
    if "dagelijks" in value:
        return "daily"
    if "wekelijks" in value or "volgende week" in value:
        return "weekly"
    if "tweewekelijks" in value:
        return "every two weeks"
    if "op aanvraag" in value:
        return "on request"
    return None


def _lead_time(text: str) -> tuple[int | None, str | None]:
    match = _LEAD_TIME_RE.search(text)
    if not match:
        return None, None
    first = int(match.group(1))
    second = int(match.group(2)) if match.group(2) else None
    return (first, f"{first}-{second} working days") if second else (
        first,
        f"{first} working days",
    )


def _sentences(text: str) -> list[str]:
    result: list[str] = []
    for line in text.splitlines():
        for part in re.split(r"(?<=[.!?])\s+", line):
            clean = _clean(part)
            if clean:
                result.append(clean)
    return result


def _conditions(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for sentence in _sentences(text):
        if len(sentence) < 20:
            continue
        if not any(marker in sentence.casefold() for marker in _CONDITION_MARKERS):
            continue
        key = sentence.casefold()
        if key not in seen:
            seen.add(key)
            found.append(sentence)
    return found


def _groupage(text: str) -> bool | None:
    value = text.casefold()
    if "alleen als volledige lading" in value or "geen groupage" in value:
        return False
    if "groupage" in value and (
        "vanaf" in value or "toegestaan" in value or "mogelijk" in value
    ):
        return True
    return None


def _route_values(text: str) -> tuple[list[RouteOption], float | None, str | None]:
    routes: list[RouteOption] = []
    seen: set[tuple[str, str]] = set()
    frequency = _frequency(text)

    for line in text.splitlines():
        arrow = _ARROW_ROUTE_RE.search(line)
        pair = None
        rest = line
        if arrow:
            pair = (arrow.group("origin"), arrow.group("destination"))
            rest = line[arrow.end() :]
        else:
            dash = _CITY_PAIR_RE.search(line)
            if dash:
                pair = (dash.group(1), dash.group(2))
                rest = line[dash.end() :]

        if not pair:
            continue
        origin = normalize_city(pair[0])
        destination = normalize_city(pair[1])
        if origin.casefold() == destination.casefold():
            continue
        key = (origin, destination)
        if key in seen:
            continue
        seen.add(key)
        capacity_match = _CAPACITY_RE.search(rest)
        minimum_match = _MIN_VOLUME_RE.search(rest)
        note = _clean(rest).lstrip(":：,; ")
        routes.append(
            RouteOption(
                origin=origin,
                destination=destination,
                capacity_m3=_number(capacity_match.group(1)) if capacity_match else None,
                frequency=_frequency(rest) or frequency,
                minimum_volume_m3=(
                    _number(minimum_match.group(1)) if minimum_match else None
                ),
                note=note if capacity_match or minimum_match else None,
            )
        )

    capacity_values = [
        route.capacity_m3 for route in routes if route.capacity_m3 is not None
    ]
    overall_capacity = max(capacity_values, default=None)
    if overall_capacity is None:
        global_match = _CAPACITY_RE.search(text)
        overall_capacity = _number(global_match.group(1)) if global_match else None
    return routes, overall_capacity, frequency


def extract_terms(body: str, source_message_id: str | None = None) -> ExtractedTerms:
    routes, capacity, frequency = _route_values(body)
    rate_match = _RATE_RE.search(body)
    lead_days, lead_text = _lead_time(body)

    minimum_values = [
        value
        for value in [*(route.minimum_volume_m3 for route in routes)]
        if value is not None
    ]
    for match in _MIN_VOLUME_RE.finditer(body):
        minimum_values.append(_number(match.group(1)))
    minimum_volume = max(minimum_values) if minimum_values else None

    return ExtractedTerms(
        routes=routes,
        rate_eur_per_m3=_number(rate_match.group(1)) if rate_match else None,
        lead_time_days=lead_days,
        lead_time_text=lead_text,
        frequency=frequency,
        minimum_volume_m3=minimum_volume,
        capacity_m3=capacity,
        groupage=_groupage(body),
        conditions=_conditions(body),
        source_message_id=source_message_id,
    )


def _classify(body: str) -> tuple[str, str]:
    value = body.casefold()
    if any(
        phrase in value
        for phrase in (
            "niet op tsjechië",
            "kunnen wij u niet helpen",
            "geen interesse",
            "helaas",
            "not able to",
            "cannot help",
            "we do not serve",
        )
    ):
        return "DECLINED", "The carrier explicitly says it cannot serve these lanes."
    if "soms" in value or "alleen als" in value:
        return "AMBIGUOUS", "Availability is conditional and not confirmed."
    if any(
        phrase in value
        for phrase in (
            "geen vaste weekcapaciteit",
            "kunt u per aanvraag",
            "dan bevestigen wij",
            "tarief kunnen wij pas",
        )
    ):
        return "CLARIFICATION", "The carrier asks for shipment details before quoting."
    if any(
        phrase in value
        for phrase in (
            "onder de volgende voorwaarden",
            "voorwaarden:",
            "annulering",
            "minimaal 40 m³",
        )
    ):
        return "COUNTEROFFER", "The carrier offers terms with conditions attached."
    if any(
        phrase in value
        for phrase in (
            "ja,",
            "bevestigd",
            "dat kan zeker",
            "kunnen dit verzorgen",
        )
    ):
        return "INTERESTED", "The carrier confirms it can serve the lane."
    return "AMBIGUOUS", "The reply does not clearly accept, decline or ask a specific question."


_NEXT_ACTION = {
    "INTERESTED": "Review the offered capacity and terms, then approve or reject the partner.",
    "COUNTEROFFER": (
        "Compare the counteroffer with the campaign criteria; negotiate or approve/reject."
    ),
    "CLARIFICATION": (
        "Send the requested lane, volume and loading window, then ask for a written quote."
    ),
    "AMBIGUOUS": "Ask a human to clarify availability, volume and price before proceeding.",
    "DECLINED": "Record the refusal; do not pursue this carrier for this campaign.",
}


class ReplyClassifier:
    """Rules-first classifier; no network and no model required."""

    def classify(self, message: MailMessage, source: str) -> ReplyResult:
        classification, rationale = _classify(message.body)
        terms = (
            ExtractedTerms(source_message_id=message.id)
            if classification == "DECLINED"
            else extract_terms(message.body, message.id)
        )

        evidence: list[Evidence] = []
        if classification == "DECLINED":
            refusal = next(
                (
                    sentence
                    for sentence in _sentences(message.body)
                    if any(
                        phrase in sentence.casefold()
                        for phrase in ("niet", "helpen", "cannot", "not able")
                    )
                ),
                message.body,
            )
            evidence.append(
                Evidence(
                    field="reply_declined",
                    quote=refusal[:400],
                    source=source,
                )
            )
        else:
            if terms.routes:
                evidence.append(
                    Evidence(
                        field="reply_routes",
                        quote="; ".join(
                            f"{route.origin} → {route.destination}" for route in terms.routes
                        ),
                        source=source,
                    )
                )
            if terms.rate_eur_per_m3 is not None:
                evidence.append(
                    Evidence(
                        field="reply_rate",
                        quote=f"€{terms.rate_eur_per_m3:g} per m³",
                        source=source,
                    )
                )
            if terms.lead_time_text:
                evidence.append(
                    Evidence(
                        field="reply_lead_time",
                        quote=terms.lead_time_text,
                        source=source,
                    )
                )
            if terms.minimum_volume_m3 is not None:
                evidence.append(
                    Evidence(
                        field="reply_minimum_volume",
                        quote=f"{terms.minimum_volume_m3:g} m³ minimum",
                        source=source,
                    )
                )

        return ReplyResult(
            message_id=message.id,
            thread_id=message.thread_id,
            classification=classification,
            rationale=rationale,
            extracted_terms=terms,
            next_action=_NEXT_ACTION[classification],
            evidence=evidence,
        )
