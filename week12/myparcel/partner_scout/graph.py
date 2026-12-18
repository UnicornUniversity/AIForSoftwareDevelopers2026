"""LangGraph reflection workflow for Partner Scout outreach drafting.

Architecture (reflection-agent pattern):

    classify ──► planner ──► tools (tool loop) ──► evaluator ──► replanner
       ▲                          │                                  │
       │                          └── loops over planned tools        │
       └────────────── replan (bounded by max_replans) ◄─────────────┘

- ``classifier``: structured LLM assessment of the carrier lead (STRONG/PARTIAL/WEAK
  plus focus points), with deterministic rule-based assessment as fallback.
- ``planner``: structured LLM plan over the allowlisted tools
  (``build_base_draft``, ``polish_dutch``, ``verify_numbers``), with deterministic
  default plan as fallback.
- ``tools``: executes one planned tool per graph step (true tool loop), bounded by
  ``max_tool_calls``. ``polish_dutch`` may only reword; introducing any number absent
  from the deterministic base draft is rejected immediately.
- ``evaluator``: deterministic verification (numbers, simulation labels, subject)
  always gates acceptance; a structured LLM quality review can additionally reject
  a polished draft.
- ``replanner``: records feedback and loops back to ``planner`` up to ``max_replans``
  times; otherwise falls back to the deterministic ``Drafter`` draft.

Any LLM failure (configuration, transport, invalid structured output after one retry,
budget exhaustion) degrades to the deterministic path; the graph never raises for an
unavailable model. Every LLM call goes through ``observability.LLMRuntime``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langgraph.graph import END, StateGraph
from observability.budget import BudgetExceeded
from observability.config import ConfigurationError
from observability.llm import LLMError, LLMRuntime, Message, parse_json_object
from pydantic import BaseModel, Field, ValidationError, field_validator

from .corpus import normalize_city
from .drafter import Drafter
from .schemas import CampaignSpec, CarrierProfile, Draft
from .scoring import missing_facts

ALLOWED_TOOLS = ("build_base_draft", "polish_dutch", "verify_numbers")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_MAX_REPLANS_DEFAULT = 2
_MAX_TOOL_CALLS_DEFAULT = 9
_MAX_TOKENS_DEFAULT = 600

_CLASSIFIER_SYSTEM = (
    "You classify a fictional Dutch carrier lead for a freight-capacity broker demo. "
    "Return JSON only: {\"tier\": \"STRONG\"|\"PARTIAL\"|\"WEAK\", \"focus\": [short "
    "strings], \"rationale\": short string}. Tier STRONG needs a target route, groupage, "
    "enough capacity and a known rate; PARTIAL fits some criteria; WEAK lacks a target "
    "route or groupage. Use the provided deterministic baseline as a reference."
)

_PLANNER_SYSTEM = (
    "You plan the tools for preparing a Dutch outreach draft for a fictional carrier. "
    "Available tools: build_base_draft, polish_dutch, verify_numbers. A plan MUST "
    "include build_base_draft and verify_numbers; polish_dutch is optional. Return JSON "
    "only: {\"tools\": [...], \"review_focus\": [short strings]}. Never invent facts."
)

_DRAFTER_SYSTEM = (
    "You edit a Dutch business email for a fictional logistics broker. Keep EVERY fact, "
    "route, number, question and simulation label ([SIMULATIE]) from the base draft "
    "exactly. Do not add, remove or round numbers and do not invent capacity, prices or "
    "delivery times. Return JSON only: {\"dutch\": \"<edited email text>\"}."
)

_EVALUATOR_SYSTEM = (
    "You evaluate whether a polished Dutch business email preserves every fact, route, "
    "number, question and simulation label from the base draft and is clear business "
    "Dutch. Return JSON only: {\"accept\": true|false, \"quality\": 0-100, "
    "\"issues\": [short strings]}."
)

_LLM_ERRORS = (LLMError, ConfigurationError, BudgetExceeded)


class LeadAssessment(BaseModel):
    tier: Literal["STRONG", "PARTIAL", "WEAK"]
    focus: list[str] = Field(default_factory=list, max_length=5)
    rationale: str = Field(default="", max_length=600)

    @field_validator("focus")
    @classmethod
    def clean_focus(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = " ".join(str(item).split())[:120]
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned[:5]


class DraftPlan(BaseModel):
    tools: list[str] = Field(default_factory=list)
    review_focus: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("tools")
    @classmethod
    def normalize_tools(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            name = str(item).strip()
            if name in ALLOWED_TOOLS and name not in cleaned:
                cleaned.append(name)
        if "build_base_draft" not in cleaned:
            raise ValueError("a plan must include build_base_draft")
        if "verify_numbers" not in cleaned:
            cleaned.append("verify_numbers")
        ordered = ["build_base_draft"]
        if "polish_dutch" in cleaned:
            ordered.append("polish_dutch")
        ordered.append("verify_numbers")
        return ordered

    @field_validator("review_focus")
    @classmethod
    def clean_focus(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = " ".join(str(item).split())[:120]
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned[:5]


class DraftEvaluation(BaseModel):
    accept: bool
    quality: int = Field(ge=0, le=100)
    issues: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("issues")
    @classmethod
    def clean_issues(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = " ".join(str(item).split())[:200]
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned[:5]


class PolishedDutch(BaseModel):
    dutch: str = Field(min_length=20)


@dataclass(frozen=True)
class GraphToolEvent:
    tool: str
    ok: bool
    result: str

    def to_dict(self) -> dict[str, Any]:
        return {"tool": self.tool, "ok": self.ok, "result": self.result}


@dataclass(frozen=True)
class DraftGraphResult:
    draft: Draft
    assessment: LeadAssessment
    evaluation: DraftEvaluation | None
    tool_events: tuple[GraphToolEvent, ...]
    trace_ids: tuple[str, ...]
    replans: int
    llm_attempted: bool
    notice: str | None = field(default=None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft": self.draft.model_dump(),
            "assessment": self.assessment.model_dump(),
            "evaluation": (
                None if self.evaluation is None else self.evaluation.model_dump()
            ),
            "tool_events": [event.to_dict() for event in self.tool_events],
            "trace_ids": list(self.trace_ids),
            "replans": self.replans,
            "llm_attempted": self.llm_attempted,
            "notice": self.notice,
        }


class ScoutGraphState(TypedDict, total=False):
    profile: CarrierProfile
    spec: CampaignSpec
    assessment: LeadAssessment | None
    assessment_source: str
    plan: DraftPlan | None
    plan_source: str
    tool_queue: list[str]
    tool_index: int
    tool_events: list[GraphToolEvent]
    trace_ids: list[str]
    base_draft: Draft | None
    candidate_draft: Draft | None
    polish_attempted: bool
    polish_ok: bool
    issues: list[str]
    verification_ok: bool | None
    evaluation: DraftEvaluation | None
    evaluator_source: str | None
    feedback: list[str]
    replans: int
    max_replans: int
    max_tool_calls: int
    notice: str | None
    llm_attempted: bool
    replan_requested: bool
    final_draft: Draft | None


def _numbers(text: str) -> set[str]:
    return set(_NUMBER_RE.findall(text))


def _ensure_simulation_label(text: str, label: str = "[SIMULATIE — NIET VERZONDEN]") -> str:
    if label in text:
        return text
    return f"{label}\n\n{text}"


def _profile_json(profile: CarrierProfile) -> str:
    return json.dumps(
        profile.model_dump(exclude={"evidence"}, mode="json"), ensure_ascii=False
    )


def _spec_json(spec: CampaignSpec) -> str:
    return json.dumps(spec.model_dump(mode="json"), ensure_ascii=False)


def _append_notice(current: str | None, addition: str) -> str:
    if not current:
        return addition
    if addition in current:
        return current
    return f"{current} {addition}"


def _route_matches(profile: CarrierProfile, spec: CampaignSpec) -> tuple[bool, bool]:
    exact = False
    partial = False
    for target in spec.target_routes:
        target_origin = normalize_city(target.origin)
        target_destination = normalize_city(target.destination)
        for route in profile.routes:
            origin = normalize_city(route.origin)
            destination = normalize_city(route.destination)
            if origin == target_origin and destination == target_destination:
                exact = True
            elif origin == target_origin or destination == target_destination:
                partial = True
    return exact, partial


def deterministic_assessment(
    profile: CarrierProfile, spec: CampaignSpec
) -> LeadAssessment:
    """Transparent rule-based baseline used as prompt reference and LLM fallback."""
    criteria = spec.criteria
    exact, partial = _route_matches(profile, spec)
    groupage_ok = profile.groupage is True
    capacity_ok = (
        profile.capacity_m3 is not None
        and profile.capacity_m3 >= criteria.min_capacity_m3
    )
    rate_known = profile.rate_eur_per_m3 is not None
    lead_time_ok = (
        profile.lead_time_days is not None
        and profile.lead_time_days <= criteria.max_lead_time_days
    )

    focus: list[str] = []
    for item in missing_facts(profile)[:3]:
        focus.append(item)
    if not exact:
        focus.insert(0, "confirm target lanes")
    if not groupage_ok:
        focus.insert(0, "confirm groupage acceptance")
    if not capacity_ok:
        focus.insert(0, "ask weekly capacity")
    if not focus:
        focus.append("confirm binding rate and capacity")
    focus = focus[:5]

    if exact and groupage_ok and capacity_ok and rate_known:
        tier: Literal["STRONG", "PARTIAL", "WEAK"] = "STRONG"
    elif exact or partial or groupage_ok or capacity_ok:
        tier = "PARTIAL"
    else:
        tier = "WEAK"

    rationale = (
        f"route exact={exact}, partial={partial}; groupage={profile.groupage}; "
        f"capacity_ok={capacity_ok}; rate_known={rate_known}; "
        f"lead_time_ok={lead_time_ok}."
    )
    return LeadAssessment(tier=tier, focus=focus, rationale=rationale)


def _default_plan(focus: list[str]) -> DraftPlan:
    return DraftPlan(
        tools=["build_base_draft", "polish_dutch", "verify_numbers"],
        review_focus=focus[:5],
    )


def verify_draft(base: Draft, candidate: Draft) -> tuple[bool, list[str]]:
    """Deterministic gate: no new numbers, labels kept, subject unchanged."""
    issues: list[str] = []
    if not candidate.dutch.strip():
        issues.append("Dutch draft is empty")
    extra_numbers = sorted(_numbers(candidate.dutch) - _numbers(base.dutch))
    if extra_numbers:
        issues.append(
            "draft introduced numbers not in the deterministic draft: "
            + ", ".join(extra_numbers)
        )
    if "[SIMULATIE" not in candidate.dutch:
        issues.append("Dutch draft lost the [SIMULATIE] label")
    if "[SIMULATION" not in candidate.english:
        issues.append("English draft lost the [SIMULATION] label")
    if candidate.subject_nl != base.subject_nl:
        issues.append("Dutch subject changed")
    if candidate.subject_en != base.subject_en:
        issues.append("English subject changed")
    return (not issues, issues)


class ScoutDraftGraph:
    """Runs the reflection workflow for one lead and campaign spec."""

    def __init__(
        self,
        llm: LLMRuntime | None = None,
        *,
        max_replans: int = _MAX_REPLANS_DEFAULT,
        max_tool_calls: int = _MAX_TOOL_CALLS_DEFAULT,
        max_tokens: int = _MAX_TOKENS_DEFAULT,
    ) -> None:
        if max_replans < 0:
            raise ValueError("max_replans must not be negative.")
        if max_tool_calls <= 0:
            raise ValueError("max_tool_calls must be positive.")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive.")
        self.llm = llm
        self.max_replans = max_replans
        self.max_tool_calls = max_tool_calls
        self.max_tokens = max_tokens
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        graph = StateGraph(ScoutGraphState)
        graph.add_node("classify", self._classify)
        graph.add_node("planner", self._planner)
        graph.add_node("tools", self._tools)
        graph.add_node("evaluator", self._evaluator)
        graph.add_node("replanner", self._replanner)
        graph.set_entry_point("classify")
        graph.add_edge("classify", "planner")
        graph.add_edge("planner", "tools")
        graph.add_conditional_edges(
            "tools",
            self._route_after_tool,
            {"tools": "tools", "evaluator": "evaluator"},
        )
        graph.add_edge("evaluator", "replanner")
        graph.add_conditional_edges(
            "replanner",
            self._route_after_replanner,
            {"planner": "planner", END: END},
        )
        return graph.compile()

    def _append_traces(self, state: ScoutGraphState, traces: list[str]) -> list[str]:
        return [*state.get("trace_ids", []), *traces]

    def _complete_structured(
        self,
        *,
        role: str,
        prompt_name: str,
        prompt_version: int,
        system: str,
        user: str,
        schema: type[BaseModel],
    ) -> tuple[BaseModel | None, list[str], str | None]:
        trace_ids: list[str] = []
        if self.llm is None:
            return None, trace_ids, "LLM disabled"
        last_error: str | None = None
        for _attempt in range(2):
            try:
                response = self.llm.complete(
                    component="partner_scout",
                    role=role,
                    messages=[
                        Message("system", system),
                        Message("user", user),
                    ],
                    json_mode=True,
                    max_tokens=self.max_tokens,
                    temperature=0.1,
                    prompt=prompt_name,
                    prompt_version=prompt_version,
                )
            except _LLM_ERRORS as exc:
                return None, trace_ids, str(exc) or type(exc).__name__
            trace_ids.append(response.trace_id)
            try:
                payload = parse_json_object(response.content)
                return schema.model_validate(payload), trace_ids, None
            except (LLMError, ValidationError):
                last_error = "invalid structured output"
        return None, trace_ids, last_error or "invalid structured output"

    # -- nodes ---------------------------------------------------------------

    def _classify(self, state: ScoutGraphState) -> ScoutGraphState:
        profile = state["profile"]
        spec = state["spec"]
        baseline = deterministic_assessment(profile, spec)
        user = (
            f"Lead profile JSON: {_profile_json(profile)}\n"
            f"Campaign spec JSON: {_spec_json(spec)}\n"
            f"Deterministic baseline: {baseline.model_dump_json()}"
        )
        model, traces, error = self._complete_structured(
            role="classifier",
            prompt_name="scout.classifier",
            prompt_version=1,
            system=_CLASSIFIER_SYSTEM,
            user=user,
            schema=LeadAssessment,
        )
        trace_ids = self._append_traces(state, traces)
        if isinstance(model, LeadAssessment):
            return {
                **state,
                "assessment": model,
                "assessment_source": "llm",
                "trace_ids": trace_ids,
                "llm_attempted": bool(traces) or state.get("llm_attempted", False),
            }
        return {
            **state,
            "assessment": baseline,
            "assessment_source": "deterministic",
            "trace_ids": trace_ids,
            "llm_attempted": bool(traces) or state.get("llm_attempted", False),
            "notice": _append_notice(state.get("notice"), f"classifier fallback: {error}."),
        }

    def _planner(self, state: ScoutGraphState) -> ScoutGraphState:
        profile = state["profile"]
        spec = state["spec"]
        assessment = state.get("assessment") or deterministic_assessment(profile, spec)
        feedback = list(state.get("feedback") or [])
        focus = [*feedback, *assessment.focus][:5] or [
            "confirm binding rate and capacity"
        ]
        default_plan = _default_plan(focus)
        reset_fields: dict[str, Any] = {
            "tool_queue": list(default_plan.tools),
            "tool_index": 0,
            "polish_attempted": False,
            "polish_ok": False,
            "issues": [],
            "verification_ok": None,
            "evaluation": None,
            "evaluator_source": None,
            "candidate_draft": state.get("base_draft"),
            "replan_requested": False,
        }
        if self.llm is None:
            return {
                **state,
                **reset_fields,
                "plan": default_plan,
                "plan_source": "deterministic",
            }
        user = (
            f"Lead profile JSON: {_profile_json(profile)}\n"
            f"Campaign spec JSON: {_spec_json(spec)}\n"
            f"Assessment JSON: {assessment.model_dump_json()}\n"
            f"Previous feedback: {json.dumps(feedback, ensure_ascii=False)}\n"
            f"Available tools: {', '.join(ALLOWED_TOOLS)}. "
            "Return the plan JSON."
        )
        model, traces, error = self._complete_structured(
            role="planner",
            prompt_name="scout.planner",
            prompt_version=1,
            system=_PLANNER_SYSTEM,
            user=user,
            schema=DraftPlan,
        )
        trace_ids = self._append_traces(state, traces)
        if isinstance(model, DraftPlan):
            return {
                **state,
                **reset_fields,
                "plan": model,
                "plan_source": "llm",
                "tool_queue": list(model.tools),
                "trace_ids": trace_ids,
                "llm_attempted": bool(traces) or state.get("llm_attempted", False),
            }
        return {
            **state,
            **reset_fields,
            "plan": default_plan,
            "plan_source": "deterministic",
            "trace_ids": trace_ids,
            "llm_attempted": bool(traces) or state.get("llm_attempted", False),
            "notice": _append_notice(state.get("notice"), f"planner fallback: {error}."),
        }

    def _tool_polish(
        self, state: ScoutGraphState, events: list[GraphToolEvent]
    ) -> ScoutGraphState:
        base = state.get("base_draft")
        issues = list(state.get("issues") or [])
        updates: dict[str, Any] = {
            **state,
            "polish_attempted": True,
            "polish_ok": False,
        }
        if base is None:
            issue = "no base draft for polish"
            events.append(GraphToolEvent("polish_dutch", False, issue))
            return {**updates, "issues": [*issues, issue], "candidate_draft": None}
        if self.llm is None:
            issue = "LLM disabled; deterministic draft kept"
            events.append(GraphToolEvent("polish_dutch", False, issue))
            return {**updates, "issues": [*issues, issue], "candidate_draft": base}
        plan = state.get("plan")
        focus = plan.review_focus if plan is not None else []
        feedback = list(state.get("feedback") or [])
        user = (
            f"Base Dutch draft:\n{base.dutch}\n\n"
            f"Carrier facts JSON: {_profile_json(state['profile'])}\n"
            f"Campaign JSON: {_spec_json(state['spec'])}\n"
            f"Review focus: {json.dumps([*focus, *feedback], ensure_ascii=False)}\n"
            "Return the edited email as JSON."
        )
        model, traces, error = self._complete_structured(
            role="drafter",
            prompt_name="scout.drafter",
            prompt_version=1,
            system=_DRAFTER_SYSTEM,
            user=user,
            schema=PolishedDutch,
        )
        updates["trace_ids"] = self._append_traces(state, traces)
        updates["llm_attempted"] = bool(traces) or state.get("llm_attempted", False)
        if not isinstance(model, PolishedDutch):
            issue = f"draft polish failed: {error}"
            events.append(GraphToolEvent("polish_dutch", False, issue))
            return {**updates, "issues": [*issues, issue], "candidate_draft": base}
        polished = model.dutch.strip()
        extra_numbers = sorted(_numbers(polished) - _numbers(base.dutch))
        if extra_numbers:
            issue = (
                "polished draft introduced numbers not in the deterministic draft: "
                + ", ".join(extra_numbers)
            )
            events.append(GraphToolEvent("polish_dutch", False, issue))
            return {**updates, "issues": [*issues, issue], "candidate_draft": base}
        text = _ensure_simulation_label(polished)
        candidate = base.model_copy(
            update={
                "dutch": text,
                "mode": "llm",
                "notice": (
                    "Dutch text polished by the configured LLM; figures and simulation "
                    "labels remain the deterministic ones."
                ),
            }
        )
        events.append(GraphToolEvent("polish_dutch", True, f"polished {len(text)} chars"))
        return {
            **updates,
            "polish_ok": True,
            "candidate_draft": candidate,
            "issues": issues,
        }

    def _tools(self, state: ScoutGraphState) -> ScoutGraphState:
        queue = list(state.get("tool_queue") or [])
        index = int(state.get("tool_index") or 0)
        events = list(state.get("tool_events") or [])
        max_tool_calls = int(state.get("max_tool_calls") or self.max_tool_calls)
        if index >= len(queue) or len(events) >= max_tool_calls:
            return {**state, "tool_index": len(queue), "tool_events": events}

        tool = queue[index]
        updates: ScoutGraphState = {
            **state,
            "tool_index": index + 1,
        }
        if tool == "build_base_draft":
            draft = Drafter().draft(state["profile"], state["spec"], None)
            updates["base_draft"] = draft
            updates["candidate_draft"] = draft
            events.append(
                GraphToolEvent(
                    tool=tool,
                    ok=True,
                    result=f"deterministic draft created: {draft.subject_nl}",
                )
            )
        elif tool == "polish_dutch":
            updates = self._tool_polish(updates, events)
        elif tool == "verify_numbers":
            base = updates.get("base_draft")
            candidate = updates.get("candidate_draft") or base
            if base is None or candidate is None:
                ok, issues = False, ["no draft to verify"]
            else:
                ok, issues = verify_draft(base, candidate)
            polish_failed = bool(
                updates.get("polish_attempted") and not updates.get("polish_ok")
            )
            merged = list(updates.get("issues") or [])
            for issue in issues:
                if issue not in merged:
                    merged.append(issue)
            if polish_failed and not merged:
                merged.append("polish did not produce a verified draft")
            final_ok = ok and not polish_failed
            updates["issues"] = merged
            updates["verification_ok"] = final_ok
            events.append(
                GraphToolEvent(
                    tool=tool,
                    ok=final_ok,
                    result="ok" if final_ok else "; ".join(merged),
                )
            )
        else:  # pragma: no cover - plan validator prevents unknown tools
            events.append(GraphToolEvent(tool=tool, ok=False, result="unknown tool"))
        updates["tool_events"] = events
        return updates

    def _route_after_tool(self, state: ScoutGraphState) -> str:
        queue = state.get("tool_queue") or []
        index = int(state.get("tool_index") or 0)
        events = state.get("tool_events") or []
        max_tool_calls = int(state.get("max_tool_calls") or self.max_tool_calls)
        if index < len(queue) and len(events) < max_tool_calls:
            return "tools"
        return "evaluator"

    def _evaluator(self, state: ScoutGraphState) -> ScoutGraphState:
        base = state.get("base_draft")
        candidate = state.get("candidate_draft") or base
        issues = list(state.get("issues") or [])
        if base is None or candidate is None:
            evaluation = DraftEvaluation(
                accept=False, quality=0, issues=["no draft generated"]
            )
            return {**state, "evaluation": evaluation, "evaluator_source": "deterministic"}

        polish_attempted = bool(state.get("polish_attempted"))
        polish_ok = bool(state.get("polish_ok"))
        verification_ok = state.get("verification_ok")

        if not polish_attempted:
            if verification_ok is True:
                evaluation = DraftEvaluation(accept=True, quality=100, issues=[])
            else:
                evaluation = DraftEvaluation(
                    accept=False,
                    quality=0,
                    issues=issues or ["deterministic verification did not pass"],
                )
            return {
                **state,
                "evaluation": evaluation,
                "evaluator_source": "deterministic",
            }

        if not polish_ok:
            evaluation = DraftEvaluation(
                accept=False, quality=0, issues=issues or ["polish did not complete"]
            )
            return {
                **state,
                "evaluation": evaluation,
                "evaluator_source": "deterministic",
            }

        if verification_ok is not True:
            evaluation = DraftEvaluation(
                accept=False,
                quality=0,
                issues=issues or ["deterministic verification did not pass"],
            )
            return {
                **state,
                "evaluation": evaluation,
                "evaluator_source": "deterministic",
            }

        if self.llm is None or candidate.mode != "llm":
            return {
                **state,
                "evaluation": DraftEvaluation(accept=True, quality=100, issues=[]),
                "evaluator_source": "deterministic",
            }

        user = (
            f"Base Dutch draft:\n{base.dutch}\n\n"
            f"Polished Dutch draft:\n{candidate.dutch}\n\n"
            f"Carrier facts JSON: {_profile_json(state['profile'])}\n"
            "Deterministic verification passed: all numbers, labels and the subject are "
            "preserved. Return your evaluation JSON."
        )
        model, traces, error = self._complete_structured(
            role="evaluator",
            prompt_name="scout.evaluator",
            prompt_version=1,
            system=_EVALUATOR_SYSTEM,
            user=user,
            schema=DraftEvaluation,
        )
        updates: ScoutGraphState = {
            **state,
            "trace_ids": self._append_traces(state, traces),
            "llm_attempted": bool(traces) or state.get("llm_attempted", False),
        }
        if not isinstance(model, DraftEvaluation):
            return {
                **updates,
                "evaluation": DraftEvaluation(
                    accept=True,
                    quality=80,
                    issues=[],
                ),
                "evaluator_source": "deterministic",
                "notice": _append_notice(state.get("notice"), f"evaluator fallback: {error}."),
            }
        model_issues = list(model.issues)
        if not model.accept and not model_issues:
            model_issues = ["evaluator rejected the polished draft"]
        evaluation = model.model_copy(update={"issues": model_issues[:5]})
        return {**updates, "evaluation": evaluation, "evaluator_source": "llm"}

    def _replanner(self, state: ScoutGraphState) -> ScoutGraphState:
        evaluation = state.get("evaluation")
        base = state.get("base_draft")
        candidate = state.get("candidate_draft")
        replans = int(state.get("replans") or 0)
        max_replans = int(state.get("max_replans") or self.max_replans)

        if evaluation is not None and evaluation.accept and candidate is not None:
            return {
                **state,
                "final_draft": candidate,
                "replan_requested": False,
            }

        issues = list(evaluation.issues) if evaluation is not None else ["evaluation missing"]
        if (
            replans < max_replans
            and base is not None
            and self.llm is not None
            and state.get("llm_attempted")
        ):
            feedback = issues[:5] or [
                "Improve clarity while preserving all facts, numbers and labels."
            ]
            return {
                **state,
                "replans": replans + 1,
                "feedback": feedback,
                "replan_requested": True,
                "plan": None,
                "evaluation": None,
                "candidate_draft": base,
                "polish_attempted": False,
                "polish_ok": False,
                "issues": [],
                "verification_ok": None,
                "evaluator_source": None,
            }

        if base is None:
            base = Drafter().draft(state["profile"], state["spec"], None)
        reason = "; ".join(issues) if issues else "draft was not accepted"
        fallback = base.model_copy(
            update={
                "mode": "deterministic",
                "notice": (
                    "LLM draft was rejected; deterministic draft used "
                    f"({reason})."
                ),
            }
        )
        return {
            **state,
            "final_draft": fallback,
            "replan_requested": False,
        }

    def _route_after_replanner(self, state: ScoutGraphState) -> str:
        return "planner" if state.get("replan_requested") else END

    def run(self, profile: CarrierProfile, spec: CampaignSpec) -> DraftGraphResult:
        initial: ScoutGraphState = {
            "profile": profile,
            "spec": spec,
            "assessment": None,
            "assessment_source": "",
            "plan": None,
            "plan_source": "",
            "tool_queue": [],
            "tool_index": 0,
            "tool_events": [],
            "trace_ids": [],
            "base_draft": None,
            "candidate_draft": None,
            "polish_attempted": False,
            "polish_ok": False,
            "issues": [],
            "verification_ok": None,
            "evaluation": None,
            "evaluator_source": None,
            "feedback": [],
            "replans": 0,
            "max_replans": self.max_replans,
            "max_tool_calls": self.max_tool_calls,
            "notice": None,
            "llm_attempted": False,
            "replan_requested": False,
            "final_draft": None,
        }
        final = self._graph.invoke(
            initial,
            config={"recursion_limit": max(40, 10 * (self.max_replans + 2))},
        )
        draft = final.get("final_draft") or Drafter().draft(profile, spec, None)
        assessment = final.get("assessment") or deterministic_assessment(profile, spec)
        return DraftGraphResult(
            draft=draft,
            assessment=assessment,
            evaluation=final.get("evaluation"),
            tool_events=tuple(final.get("tool_events") or ()),
            trace_ids=tuple(final.get("trace_ids") or ()),
            replans=int(final.get("replans") or 0),
            llm_attempted=bool(final.get("llm_attempted")),
            notice=final.get("notice"),
        )
