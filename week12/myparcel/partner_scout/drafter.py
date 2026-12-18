"""Deterministic Dutch/English outreach drafting with an optional local polisher."""

from __future__ import annotations

import re
from typing import Protocol

from .schemas import CampaignSpec, CarrierProfile, Draft

_NL_CITY = {"Prague": "Praag", "The Hague": "Den Haag"}


class DraftPolisher(Protocol):
    def polish(self, dutch: str, profile: CarrierProfile, spec: CampaignSpec) -> str: ...


class UnsafePolishedDraft(ValueError):
    """The optional local model changed a figure or dropped the simulation label."""


def _nl_city(value: str) -> str:
    return _NL_CITY.get(value, value)


def _route_nl(profile: CarrierProfile) -> str:
    if not profile.routes:
        return "de lijnen in onze aanvraag"
    return ", ".join(
        f"{_nl_city(route.origin)}–{_nl_city(route.destination)}"
        for route in profile.routes[:4]
    )


def _route_en(profile: CarrierProfile) -> str:
    if not profile.routes:
        return "the lanes in our request"
    return ", ".join(
        f"{route.origin}–{route.destination}" for route in profile.routes[:4]
    )


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)?", text))


def _ensure_simulation_label(text: str, label: str) -> str:
    if label in text:
        return text
    return f"{label}\n\n{text}"


def _questions(profile: CarrierProfile) -> list[str]:
    questions: list[str] = []
    if profile.capacity_m3 is None:
        questions.append("Welke capaciteit heeft u wekelijks beschikbaar op deze lijnen?")
    if profile.groupage is None:
        questions.append("Accepteert u groupage, en vanaf welk volume?")
    if profile.rate_eur_per_m3 is None:
        questions.append("Welk indicatief tarief per m³ hanteert u?")
    if profile.lead_time_days is None:
        questions.append("Wat is de gebruikelijke doorlooptijd?")
    if profile.minimum_volume_m3 is not None:
        questions.append(
            f"Is de minimale boeking van {profile.minimum_volume_m3:g} m³ per zending of per week?"
        )
    if not questions:
        questions.append("Kunt u bevestigen of dit tarief en deze capaciteit bindend zijn?")
    return questions[:4]


def _english_questions(profile: CarrierProfile) -> list[str]:
    mapping = {
        "Welke capaciteit heeft u wekelijks beschikbaar op deze lijnen?": (
            "What capacity do you have available each week on these lanes?"
        ),
        "Accepteert u groupage, en vanaf welk volume?": (
            "Do you accept groupage, and from what volume?"
        ),
        "Welk indicatief tarief per m³ hanteert u?": (
            "What indicative rate per m³ do you charge?"
        ),
        "Wat is de gebruikelijke doorlooptijd?": "What is your usual lead time?",
        "Kunt u bevestigen of dit tarief en deze capaciteit bindend zijn?": (
            "Can you confirm whether this rate and capacity are binding?"
        ),
    }
    result: list[str] = []
    for question in _questions(profile):
        if question.startswith("Is de minimale boeking"):
            result.append(
                f"Is the minimum booking of {profile.minimum_volume_m3:g} m³ "
                "per shipment or per week?"
            )
        else:
            result.append(mapping[question])
    return result


class Drafter:
    """Template-based drafting; the same facts feed both languages."""

    def draft(
        self,
        profile: CarrierProfile,
        spec: CampaignSpec,
        polisher: DraftPolisher | None = None,
    ) -> Draft:
        nl_routes = _route_nl(profile)
        en_routes = _route_en(profile)
        volume = "20 tot 60 m³ per zending"
        english_volume = "20 to 60 m³ per shipment"

        evidence_line = ""
        if profile.capacity_m3 is not None:
            evidence_line = (
                f"Op uw website staat dat u {profile.capacity_m3:g} m³ capaciteit "
                f"beschikbaar heeft op {nl_routes}."
            )
        elif profile.routes:
            evidence_line = f"Op uw website noemt u de lijnen {nl_routes}."
        english_evidence = ""
        if profile.capacity_m3 is not None:
            english_evidence = (
                f"Your website states that you have {profile.capacity_m3:g} m³ of capacity "
                f"available on {en_routes}."
            )
        elif profile.routes:
            english_evidence = f"Your website lists the lanes {en_routes}."

        nl_questions = "\n".join(f"- {question}" for question in _questions(profile))
        en_questions = "\n".join(
            f"- {question}" for question in _english_questions(profile)
        )

        dutch = (
            "[SIMULATIE — NIET VERZONDEN]\n\n"
            f"Goedemiddag {profile.company},\n\n"
            "Mijn naam is Marek Novák van MyParcel. Wij bundelen zendingen van en naar "
            "Tsjechië en zoeken een vaste partner voor de lijnen "
            f"{nl_routes}. {evidence_line}\n\n"
            f"Onze volumes liggen nu tussen {volume}. Wij verwachten de komende maanden "
            "regelmatig capaciteit nodig te hebben.\n\n"
            "Kunt u mij laten weten:\n"
            f"{nl_questions}\n\n"
            "Alvast bedankt. Met vriendelijke groet,\n"
            "Marek Novák\nMyParcel (fictief)\n\n"
            "[SIMULATIE — dit bericht is niet echt verzonden en niet naar een echte "
            "vervoerder gestuurd.]"
        )
        english = (
            "[SIMULATION — NOT SENT]\n\n"
            f"Good afternoon {profile.company},\n\n"
            "My name is Marek Novák from MyParcel. We consolidate shipments to and from "
            f"Czechia and are looking for a regular partner on {en_routes}. "
            f"{english_evidence}\n\n"
            f"Our volumes currently range from {english_volume}. We expect to need "
            "capacity regularly over the coming months.\n\n"
            "Could you let me know:\n"
            f"{en_questions}\n\n"
            "Thank you in advance. Kind regards,\n"
            "Marek Novák\nMyParcel (fictional)\n\n"
            "[SIMULATION — this message was not sent and was not delivered to a real "
            "carrier.]"
        )

        mode = "deterministic"
        notice = None
        if polisher is not None:
            try:
                polished = polisher.polish(dutch, profile, spec)
                allowed = _numbers(dutch)
                if not _numbers(polished) <= allowed:
                    raise UnsafePolishedDraft("polished draft introduced an unknown number")
                dutch = _ensure_simulation_label(polished, "[SIMULATIE — NIET VERZONDEN]")
                mode = "local-model"
                notice = (
                    "Dutch text polished by a local model; figures and simulation labels "
                    "are still the deterministic ones."
                )
            except Exception:  # noqa: BLE001 - any model failure must fall back
                notice = (
                    "Local model unavailable or unsafe; the deterministic Dutch draft is shown."
                )

        return Draft(
            subject_nl=f"[SIMULATIE] Kennismaking — groupage {nl_routes}",
            subject_en=f"[SIMULATION] Introduction — groupage {en_routes}",
            dutch=dutch,
            english=english,
            simulated=True,
            mode=mode,
            notice=notice,
        )
