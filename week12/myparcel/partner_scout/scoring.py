"""Transparent deterministic scoring for Partner Scout candidates."""

from __future__ import annotations

from .corpus import normalize_city
from .schemas import (
    CampaignCriteria,
    CampaignSpec,
    CarrierProfile,
    LeadCandidate,
    RouteOption,
    ScoreBreakdown,
    TargetRoute,
)

WEIGHTS = {
    "route_fit": 30.0,
    "groupage": 20.0,
    "capacity": 20.0,
    "lead_time": 12.0,
    "completeness": 15.0,
}


def _route_value(route: RouteOption, target: TargetRoute) -> float:
    origin = normalize_city(route.origin)
    destination = normalize_city(route.destination)
    wanted_origin = normalize_city(target.origin)
    wanted_destination = normalize_city(target.destination)
    if origin == wanted_origin and destination == wanted_destination:
        return 1.0
    if destination == wanted_destination:
        return 0.6 if origin == wanted_origin else 0.3
    if origin == wanted_origin:
        return 0.15
    return 0.0


def route_fit(profile: CarrierProfile, spec: CampaignSpec) -> float:
    if profile.serves_target_country is False or not profile.routes:
        return 0.0
    values = [
        max((_route_value(route, target) for route in profile.routes), default=0.0)
        for target in spec.target_routes
    ]
    return WEIGHTS["route_fit"] * (sum(values) / len(values))


def groupage_score(profile: CarrierProfile, criteria: CampaignCriteria) -> float:
    if profile.groupage is True:
        if profile.groupage_min_m3 is not None and profile.groupage_min_m3 >= 40:
            return 10.0
        return WEIGHTS["groupage"]
    if profile.groupage is None:
        return 5.0
    return 0.0


def capacity_score(profile: CarrierProfile, criteria: CampaignCriteria) -> float:
    if profile.capacity_m3 is None:
        return 0.0
    ratio = min(1.0, profile.capacity_m3 / criteria.min_capacity_m3)
    return WEIGHTS["capacity"] * ratio


def lead_time_score(profile: CarrierProfile, criteria: CampaignCriteria) -> float:
    if profile.lead_time_days is None:
        lead = 0.0
    elif profile.lead_time_days <= criteria.max_lead_time_days:
        lead = 8.0
    else:
        lead = 3.0

    frequency_points = {
        "daily": 4.0,
        "twice weekly": 4.0,
        "weekly": 3.0,
        "every two weeks": 2.0,
        "on request": 1.0,
    }.get((profile.frequency or "").casefold(), 0.0)
    return min(WEIGHTS["lead_time"], lead + frequency_points)


def completeness_score(profile: CarrierProfile) -> float:
    checks = [
        bool(profile.routes),
        profile.groupage is not None,
        profile.capacity_m3 is not None,
        profile.lead_time_days is not None,
        profile.frequency is not None,
        profile.rate_eur_per_m3 is not None,
        profile.contact_email is not None,
        profile.city is not None,
    ]
    return WEIGHTS["completeness"] * (sum(checks) / len(checks))


def missing_facts(profile: CarrierProfile) -> list[str]:
    questions: list[str] = []
    if profile.serves_target_country is False:
        questions.append("Do you serve Czechia directly or through a partner?")
    if not profile.routes:
        questions.append("Which target lanes do you operate?")
    if profile.groupage is None:
        questions.append("Do you accept groupage, and from what minimum volume?")
    elif profile.groupage is False:
        questions.append("Can you handle partial loads or groupage at all?")
    if profile.groupage_min_m3 is not None and profile.groupage_min_m3 >= 40:
        questions.append(
            f"Will you accept shipments below the {profile.groupage_min_m3:g} m³ minimum?"
        )
    if profile.capacity_m3 is None:
        questions.append("What weekly capacity is available on the target lanes?")
    if profile.lead_time_days is None:
        questions.append("What is the typical door-to-door lead time?")
    if profile.frequency is None:
        questions.append("How often do you depart on each lane?")
    if profile.rate_eur_per_m3 is None:
        questions.append("What is the indicative rate per m³?")
    if profile.contact_email is None:
        questions.append("What is the correct contact address for quotes?")
    return questions


class ScoringRules:
    """Deterministic, inspectable scoring with no model call."""

    def __init__(self, spec: CampaignSpec) -> None:
        self.spec = spec

    def rank(self, profiles: tuple[CarrierProfile, ...]) -> list[LeadCandidate]:
        candidates: list[LeadCandidate] = []
        for profile in profiles:
            breakdown = ScoreBreakdown(
                route_fit=round(route_fit(profile, self.spec), 1),
                groupage=round(groupage_score(profile, self.spec.criteria), 1),
                capacity=round(capacity_score(profile, self.spec.criteria), 1),
                lead_time=round(lead_time_score(profile, self.spec.criteria), 1),
                completeness=round(completeness_score(profile), 1),
            )
            total = round(
                breakdown.route_fit
                + breakdown.groupage
                + breakdown.capacity
                + breakdown.lead_time
                + breakdown.completeness,
                1,
            )
            candidates.append(
                LeadCandidate(
                    profile=profile,
                    score=total,
                    score_breakdown=breakdown,
                    missing_facts=missing_facts(profile),
                )
            )
        candidates.sort(
            key=lambda candidate: (-candidate.score, candidate.profile.company.casefold())
        )
        return candidates
