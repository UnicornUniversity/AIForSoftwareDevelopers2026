"""Local-only carrier website corpus adapter.

This module deliberately imports no HTTP client. It reads the synthetic pages listed in
``corpus.json`` from disk, strips them to text and applies deterministic extraction rules.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from .schemas import CarrierProfile, Evidence, RouteOption

_BLOCK_TAGS = {
    "p",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "br",
    "section",
    "header",
    "footer",
    "tr",
    "div",
}
_TITLE_RE = re.compile(r"(?is)<title>(.*?)</title>")
_MAILTO_RE = re.compile(r'(?i)mailto:([^"?\s]+)')
_ARROW_RE = re.compile(
    r"^(?P<origin>[A-ZÀ-Ý][\wÀ-ÿ&.' -]{1,48}?)\s*(?:→|->)\s*"
    r"(?P<destination>[A-ZÀ-Ý][\wÀ-ÿ&.' -]{1,48}?)\s*"
    r"(?P<rest>[:：].*|\(.*|,.*)?$"
)
_RATE_RE = re.compile(r"€\s*(\d+(?:[.,]\d+)?)\s*per\s*m³", re.IGNORECASE)
_LEAD_TIME_RE = re.compile(
    r"doorlooptijd\s*:?\s*(?:van\s*)?(\d+)\s*(?:(?:tot|en met|[-–])\s*(\d+)\s*)?"
    r"(?:werkdagen|dagen)",
    re.IGNORECASE,
)
_CAPACITY_RE = re.compile(
    r"(?:capaciteit\s*:?\s*)?(\d+(?:[.,]\d+)?)\s*m³\s*(?:per\s*)?(?:week|dag|rit)",
    re.IGNORECASE,
)
_MAX_CAPACITY_RE = re.compile(r"maximaal\s+(\d+(?:[.,]\d+)?)\s*m³", re.IGNORECASE)
_MIN_VOLUME_RE = re.compile(
    r"(?:minimaal|minimale boeking(?: van)?)\s+(\d+(?:[.,]\d+)?)\s*m³",
    re.IGNORECASE,
)
_GROUPAGE_LIMIT_RE = re.compile(
    r"(?:groupage[^.]{0,90}?vanaf|combineren alleen zendingen vanaf)\s*"
    r"(\d+(?:[.,]\d+)?)\s*m³",
    re.IGNORECASE,
)
_CONDITION_MARKERS = (
    "brandstof",
    "annulering",
    "minimale boeking",
    "minimaal",
    "maximaal",
    "zaterdag",
    "laadtermijn",
    "losbijdrage",
    "niet op tsjechië",
    "geen internationale",
    "vaste weekcapaciteit",
    "ophaalplaats",
    "toeslag",
    "maandag tot en met donderdag",
)

_CITY_ALIASES = {
    "praag": "Prague",
    "prague": "Prague",
    "brno": "Brno",
    "wrocław": "Wrocław",
    "wroclaw": "Wrocław",
    "dresden": "Dresden",
    "den haag": "Den Haag",
    "the hague": "The Hague",
    "rotterdam": "Rotterdam",
    "amsterdam": "Amsterdam",
    "utrecht": "Utrecht",
    "nijmegen": "Nijmegen",
    "breda": "Breda",
    "eindhoven": "Eindhoven",
    "haarlem": "Haarlem",
    "almere": "Almere",
}


class CorpusError(ValueError):
    """Raised when the local corpus manifest or a page is unusable."""


def normalize_city(value: str) -> str:
    cleaned = " ".join(value.replace("–", "-").split()).strip(" .,:;()")
    return _CITY_ALIASES.get(cleaned.casefold(), cleaned.title())


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _number(value: str) -> float:
    return float(value.replace(",", "."))


def _sentence(text: str, needle: str) -> str:
    for line in text.splitlines():
        for part in re.split(r"(?<=[.!?])\s+", line):
            if needle.casefold() in part.casefold():
                return _clean(part)
    return _clean(text)


class _PageText(HTMLParser):
    """Collect readable block lines and the first h1 from a controlled fixture page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.h1: str | None = None
        self._buffer: list[str] = []
        self._h1_buffer: list[str] = []
        self._in_h1 = False

    def _flush(self) -> None:
        line = _clean(" ".join(self._buffer))
        if line:
            self.lines.append(line)
        self._buffer = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._flush()
        if tag == "h1":
            self._in_h1 = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "h1":
            self.h1 = _clean(" ".join(self._h1_buffer)) or self.h1
            self._in_h1 = False
        if tag in _BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        self._buffer.append(data)
        if self._in_h1:
            self._h1_buffer.append(data)


def _frequency(text: str) -> str | None:
    value = text.casefold()
    if "twee keer per week" in value or "twee afvaarten" in value:
        return "twice weekly"
    if "een keer per week" in value:
        return "weekly"
    if "tweewekelijks" in value or "elke twee weken" in value:
        return "every two weeks"
    if "dagelijks" in value:
        return "daily"
    if "wekelijks" in value:
        return "weekly"
    if "op aanvraag" in value or "per aanvraag" in value:
        return "on request"
    return None


def _lead_time(text: str) -> tuple[int | None, str | None]:
    match = _LEAD_TIME_RE.search(text)
    if not match:
        return None, None
    first = int(match.group(1))
    second = int(match.group(2)) if match.group(2) else None
    if second is not None:
        return first, f"{first}-{second} working days"
    return first, f"{first} working days"


def _capacity(text: str) -> float | None:
    match = _CAPACITY_RE.search(text)
    if match:
        return _number(match.group(1))
    match = _MAX_CAPACITY_RE.search(text)
    return _number(match.group(1)) if match else None


def _minimum_volume(text: str) -> float | None:
    values = [_number(match.group(1)) for match in _MIN_VOLUME_RE.finditer(text)]
    return max(values) if values else None


def _groupage_limit(text: str) -> float | None:
    match = _GROUPAGE_LIMIT_RE.search(text)
    return _number(match.group(1)) if match else None


def _rate_conditions(text: str) -> str | None:
    value = text.casefold()
    if "inclusief brandstoftoeslag" in value:
        return "Including fuel surcharge"
    if "exclusief tol en brandstof" in value:
        return "Excluding toll and fuel"
    if "exclusief brandstoftoeslag" in value or "exclusief brandstof" in value:
        return "Excluding fuel surcharge"
    return None


def _conditions(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        for part in re.split(r"(?<=[.!?])\s+", line):
            clean = _clean(part)
            if not clean or len(clean) > 260:
                continue
            if not any(marker in clean.casefold() for marker in _CONDITION_MARKERS):
                continue
            key = clean.casefold()
            if key not in seen:
                seen.add(key)
                found.append(clean)
    return found


def _route_from_line(line: str) -> RouteOption | None:
    match = _ARROW_RE.match(line.strip(" -•"))
    if not match:
        return None
    origin = normalize_city(match.group("origin"))
    destination = normalize_city(match.group("destination"))
    rest = _clean(match.group("rest") or "").lstrip(":：,; ")
    if not origin or not destination or origin.casefold() == destination.casefold():
        return None
    return RouteOption(
        origin=origin,
        destination=destination,
        capacity_m3=_capacity(rest),
        frequency=_frequency(rest),
        minimum_volume_m3=_minimum_volume(rest),
        note=rest or None,
    )


def parse_page(
    html: str, *, site_id: str, company: str, city_hint: str | None, domain: str, source: str
) -> CarrierProfile:
    parser = _PageText()
    parser.feed(html)
    parser.close()
    text = "\n".join(parser.lines)
    lower = text.casefold()

    h1 = parser.h1 or company
    city = city_hint
    if not city:
        for line in parser.lines:
            if "·" in line:
                city = _clean(line.split("·", 1)[0])
                break

    routes: list[RouteOption] = []
    for line in parser.lines:
        route = _route_from_line(line)
        if route is None:
            continue
        if any(
            existing.origin == route.origin
            and existing.destination == route.destination
            for existing in routes
        ):
            continue
        routes.append(route)

    groupage: bool | None
    if "groupage: nee" in lower or "geen groupage" in lower:
        groupage = False
    elif (
        "groupage: ja" in lower
        or "groupage is toegestaan" in lower
        or "groupage mogelijk" in lower
        or "groupage binnen nederland is mogelijk" in lower
        or "zowel volledige ladingen als groupage" in lower
        or "groupage: beperkt" in lower
    ):
        groupage = True
    else:
        groupage = None

    groupage_min = _groupage_limit(text)
    capacity = max(
        (route.capacity_m3 for route in routes if route.capacity_m3 is not None),
        default=None,
    )
    if capacity is None:
        capacity = _capacity(text)
    if capacity is not None:
        for route in routes:
            if route.capacity_m3 is None:
                route.capacity_m3 = capacity

    lead_time_days, lead_time_text = _lead_time(text)
    frequency = next((route.frequency for route in routes if route.frequency), None)
    if frequency is None and routes:
        frequency = _frequency(text)

    rate_match = _RATE_RE.search(text)
    rate = _number(rate_match.group(1)) if rate_match else None

    minimum_values = [
        value
        for value in [*(route.minimum_volume_m3 for route in routes), _minimum_volume(text)]
        if value is not None
    ]
    minimum_volume = max(minimum_values) if minimum_values else None

    serves_target: bool | None
    if "niet op tsjechië" in lower or "geen internationale ritten" in lower:
        serves_target = False
    elif any(route.destination in {"Prague", "Brno"} for route in routes):
        serves_target = True
    else:
        serves_target = None

    if serves_target is False and "geen internationale ritten" in lower:
        fit_note = "Domestic-only city distribution; no international linehaul."
    elif serves_target is False:
        fit_note = "Explicitly does not serve Czechia."
    elif groupage is False:
        fit_note = "Full loads only; no groupage."
    elif groupage_min is not None and groupage_min >= 40:
        fit_note = f"Groupage is limited to {groupage_min:g} m³ and above."
    elif capacity is None or rate is None:
        fit_note = "Capacity and rate are on request only."
    else:
        fit_note = None

    email_match = _MAILTO_RE.search(html)
    contact_email = email_match.group(1).strip() if email_match else None

    evidence: list[Evidence] = []

    def add(field: str, quote: str) -> None:
        clean = _clean(quote)
        if clean:
            evidence.append(Evidence(field=field, quote=clean[:400], source=source))

    add("company", h1)
    if city:
        add("city", next((line for line in parser.lines if line.startswith(city)), city))
    for route in routes:
        add(
            "route",
            route.note
            or f"{route.origin} → {route.destination}",
        )
    if groupage is not None:
        quote = next(
            (
                line
                for line in parser.lines
                if "groupage" in line.casefold()
                and (
                    ("geen" in line.casefold() and not groupage)
                    or ("geen" not in line.casefold() and groupage)
                )
            ),
            "Groupage: " + ("yes" if groupage else "no"),
        )
        add("groupage", quote)
    if capacity is not None:
        capacity_quote = (
            _sentence(text, "capaciteit")
            if "capaciteit" in lower
            else f"{capacity:g} m³"
        )
        add("capacity", capacity_quote)
    if lead_time_text:
        add("lead_time", _sentence(text, "doorlooptijd"))
    if frequency:
        frequency_quote = (
            _sentence(text, "frequentie")
            if "frequentie" in lower
            else _sentence(text, "aanvraag") or frequency
        )
        add("frequency", frequency_quote)
    if rate is not None and rate_match:
        line_start = text.rfind("\n", 0, rate_match.start()) + 1
        line_end = text.find("\n", rate_match.end())
        add("rate", text[line_start : line_end if line_end != -1 else len(text)])
    if contact_email:
        add("contact_email", contact_email)
    for condition in _conditions(text):
        add("condition", condition)

    return CarrierProfile(
        site_id=site_id,
        company=h1,
        city=city,
        domain=domain,
        website=domain,
        contact_email=contact_email,
        routes=routes,
        groupage=groupage,
        groupage_min_m3=groupage_min,
        capacity_m3=capacity,
        lead_time_days=lead_time_days,
        lead_time_text=lead_time_text,
        frequency=frequency,
        rate_eur_per_m3=rate,
        rate_conditions=_rate_conditions(text),
        minimum_volume_m3=minimum_volume,
        conditions=_conditions(text),
        serves_target_country=serves_target,
        fit_note=fit_note,
        evidence=evidence,
    )


class CorpusAdapter:
    """Reads ``fixtures/partner-websites``; never performs network I/O."""

    def __init__(self, corpus_dir: Path) -> None:
        self.corpus_dir = corpus_dir

    def load(self) -> tuple[CarrierProfile, ...]:
        manifest_path = self.corpus_dir / "corpus.json"
        if not manifest_path.is_file():
            raise CorpusError(f"Corpus manifest not found: {manifest_path.name}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CorpusError(f"Corpus manifest is unreadable: {manifest_path.name}") from exc

        root = self.corpus_dir.resolve()
        profiles: list[CarrierProfile] = []
        for entry in manifest.get("carriers", []):
            try:
                site_id = str(entry["site_id"])
                company = str(entry["company"])
                domain = str(entry["domain"])
                page = str(entry["page"])
            except (KeyError, TypeError) as exc:
                raise CorpusError(
                    "Corpus entry is missing site_id, company, domain or page"
                ) from exc

            candidate = (self.corpus_dir / page).resolve()
            try:
                candidate.relative_to(root)
            except ValueError as exc:
                raise CorpusError(f"Corpus page escapes the local root: {page}") from exc
            if not candidate.is_file():
                raise CorpusError(f"Corpus page not found: {page}")
            try:
                html = candidate.read_text(encoding="utf-8")
            except OSError as exc:
                raise CorpusError(f"Corpus page is unreadable: {page}") from exc

            source = f"partner-websites/{candidate.relative_to(root).as_posix()}"
            profiles.append(
                parse_page(
                    html,
                    site_id=site_id,
                    company=company,
                    city_hint=str(entry.get("city") or "") or None,
                    domain=domain,
                    source=source,
                )
            )
        if not profiles:
            raise CorpusError("Corpus manifest contains no carriers")
        return tuple(profiles)
