from __future__ import annotations

import json
from typing import Any

import pytest
from observability.config import LLMSettings
from observability.llm import ChatRequest, ChatResult, LLMRuntime, ToolCall
from observability.tracer import Tracer
from partner_scout.drafter import Drafter
from partner_scout.graph import (
    DraftPlan,
    ScoutDraftGraph,
    deterministic_assessment,
    verify_draft,
)
from partner_scout.schemas import (
    CampaignSpec,
    CarrierProfile,
    RouteOption,
    TargetRoute,
)


def make_profile(**overrides: Any) -> CarrierProfile:
    values: dict[str, Any] = {
        "site_id": "test-site",
        "company": "Test Transport BV",
        "city": "Rotterdam",
        "domain": "testtransport.test",
        "contact_email": "planning@testtransport.test",
        "routes": [RouteOption(origin="Rotterdam", destination="Prague")],
        "groupage": True,
        "capacity_m3": 80.0,
        "lead_time_days": 2,
        "frequency": "twice weekly",
        "rate_eur_per_m3": 42.0,
    }
    values.update(overrides)
    return CarrierProfile(**values)


def make_spec() -> CampaignSpec:
    return CampaignSpec(
        target_country="NL",
        target_routes=[TargetRoute(origin="Rotterdam", destination="Prague")],
    )


def _kind_for(request: ChatRequest) -> str:
    system = request.messages[0].content or ""
    if "classify a fictional Dutch carrier" in system:
        return "classifier"
    if "plan the tools" in system:
        return "planner"
    if "edit a Dutch business email" in system:
        return "drafter"
    if "evaluate whether a polished" in system:
        return "evaluator"
    return "unknown"


def _base_dutch_from_user(request: ChatRequest) -> str:
    user = request.messages[1].content or ""
    start = user.index("Base Dutch draft:\n") + len("Base Dutch draft:\n")
    end = user.index("\n\nCarrier facts JSON:")
    return user[start:end]


def make_result(payload: dict | str) -> ChatResult:
    content = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return ChatResult(
        content=content,
        tool_calls=(),
        model="deepseek-chat",
        input_tokens=25,
        output_tokens=15,
    )


class FakeBackend:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.requests: list[ChatRequest] = []
        self.kinds: list[str] = []

    def chat(self, request: ChatRequest, *, api_key: str, timeout_seconds: float) -> ChatResult:
        self.requests.append(request)
        kind = _kind_for(request)
        self.kinds.append(kind)
        return self.handler(kind, request, self.kinds.count(kind))


def make_runtime(tmp_path, handler) -> tuple[LLMRuntime, FakeBackend]:
    backend = FakeBackend(handler)
    settings = LLMSettings(
        base_url="https://api.deepseek.test/v1",
        api_key="sk-test",
        model="deepseek-chat",
        trace_file=tmp_path / "traces.jsonl",
    )
    runtime = LLMRuntime(settings, backend=backend)
    return runtime, backend


def happy_handler(kind: str, request: ChatRequest, call_number: int) -> ChatResult:
    if kind == "classifier":
        return make_result(
            {
                "tier": "STRONG",
                "focus": ["confirm binding rate and capacity"],
                "rationale": "Exact lane, groupage and capacity match.",
            }
        )
    if kind == "planner":
        return make_result(
            {
                "tools": ["build_base_draft", "polish_dutch", "verify_numbers"],
                "review_focus": ["confirm binding rate"],
            }
        )
    if kind == "drafter":
        base = _base_dutch_from_user(request)
        return make_result({"dutch": base + "\n\nMet vriendelijke groet."})
    if kind == "evaluator":
        return make_result({"accept": True, "quality": 92, "issues": []})
    raise AssertionError(f"unexpected prompt kind: {kind}")


def test_plan_validator_normalizes_allowlisted_tools() -> None:
    plan = DraftPlan(tools=["polish_dutch", "unknown_tool", "build_base_draft"])
    assert plan.tools == ["build_base_draft", "polish_dutch", "verify_numbers"]
    with pytest.raises(ValueError):
        DraftPlan(tools=["polish_dutch"])


def test_verify_draft_gates_numbers_labels_and_subject() -> None:
    profile = make_profile()
    spec = make_spec()
    base = Drafter().draft(profile, spec)
    assert verify_draft(base, base) == (True, [])

    extra = base.model_copy(update={"dutch": base.dutch + "\nExtra 99 m3"})
    ok, issues = verify_draft(base, extra)
    assert ok is False
    assert any("introduced numbers" in issue for issue in issues)

    no_label = base.model_copy(update={"dutch": base.dutch.replace("[SIMULATIE", "SIMULATION")})
    ok, issues = verify_draft(base, no_label)
    assert ok is False
    assert any("SIMULATIE" in issue for issue in issues)

    changed_subject = base.model_copy(update={"subject_nl": "Other subject"})
    ok, issues = verify_draft(base, changed_subject)
    assert ok is False
    assert any("subject" in issue for issue in issues)


def test_deterministic_assessment_tiers() -> None:
    spec = make_spec()
    assert deterministic_assessment(make_profile(), spec).tier == "STRONG"
    partial = make_profile(groupage=False)
    assert deterministic_assessment(partial, spec).tier == "PARTIAL"
    weak = make_profile(routes=[], groupage=False, capacity_m3=None, rate_eur_per_m3=None)
    assert deterministic_assessment(weak, spec).tier == "WEAK"


def test_full_reflection_loop_accepts_polished_draft(tmp_path) -> None:
    runtime, backend = make_runtime(tmp_path, happy_handler)
    result = ScoutDraftGraph(runtime).run(make_profile(), make_spec())

    assert result.draft.mode == "llm"
    assert "Met vriendelijke groet." in result.draft.dutch
    assert "[SIMULATIE" in result.draft.dutch
    assert "[SIMULATION" in result.draft.english
    assert result.draft.simulated is True
    assert result.assessment.tier == "STRONG"
    assert result.evaluation is not None and result.evaluation.accept is True
    assert [event.tool for event in result.tool_events] == [
        "build_base_draft",
        "polish_dutch",
        "verify_numbers",
    ]
    assert all(event.ok for event in result.tool_events)
    assert result.replans == 0
    assert result.llm_attempted is True
    assert len(result.trace_ids) == 4
    assert backend.kinds == ["classifier", "planner", "drafter", "evaluator"]
    assert all(request.json_mode for request in backend.requests)
    roles = {request.messages[0].content: request for request in backend.requests}
    assert len(roles) == 4

    records = Tracer(tmp_path / "traces.jsonl").read()
    assert [record.role for record in records] == [
        "classifier",
        "planner",
        "drafter",
        "evaluator",
    ]
    assert [record.prompt for record in records] == [
        "scout.classifier@v1",
        "scout.planner@v1",
        "scout.drafter@v1",
        "scout.evaluator@v1",
    ]
    assert all(record.component == "partner_scout" for record in records)
    assert all(record.status == "ok" for record in records)


def test_polish_number_violation_triggers_replan_and_second_attempt_succeeds(tmp_path) -> None:
    drafter_calls = {"count": 0}

    def handler(kind: str, request: ChatRequest, call_number: int) -> ChatResult:
        if kind == "drafter":
            drafter_calls["count"] += 1
            base = _base_dutch_from_user(request)
            if drafter_calls["count"] == 1:
                return make_result({"dutch": base + "\nExtra 99 m3"})
            return make_result({"dutch": base + "\n\nMet vriendelijke groet."})
        return happy_handler(kind, request, call_number)

    runtime, backend = make_runtime(tmp_path, handler)
    result = ScoutDraftGraph(runtime, max_replans=2).run(make_profile(), make_spec())

    assert drafter_calls["count"] == 2
    assert backend.kinds.count("planner") == 2
    assert backend.kinds.count("evaluator") == 1
    assert result.replans == 1
    assert result.draft.mode == "llm"
    assert "Met vriendelijke groet." in result.draft.dutch
    polish_events = [event for event in result.tool_events if event.tool == "polish_dutch"]
    assert [event.ok for event in polish_events] == [False, True]
    assert "introduced numbers" in polish_events[0].result


def test_evaluator_rejection_exhausts_replans_and_falls_back(tmp_path) -> None:
    def handler(kind: str, request: ChatRequest, call_number: int) -> ChatResult:
        if kind == "evaluator":
            return make_result(
                {"accept": False, "quality": 40, "issues": ["Dutch is unclear"]}
            )
        return happy_handler(kind, request, call_number)

    runtime, backend = make_runtime(tmp_path, handler)
    result = ScoutDraftGraph(runtime, max_replans=1).run(make_profile(), make_spec())

    assert backend.kinds.count("classifier") == 1
    assert backend.kinds.count("planner") == 2
    assert backend.kinds.count("drafter") == 2
    assert backend.kinds.count("evaluator") == 2
    assert result.replans == 1
    assert result.draft.mode == "deterministic"
    assert result.draft.notice is not None
    assert "rejected" in result.draft.notice
    assert "deterministic" in result.draft.notice
    assert "Dutch is unclear" in result.draft.notice
    assert len(result.trace_ids) == 7


def test_invalid_structured_output_retries_once_then_falls_back(tmp_path) -> None:
    def handler(kind: str, request: ChatRequest, call_number: int) -> ChatResult:
        if kind == "classifier":
            return make_result("not json at all")
        return happy_handler(kind, request, call_number)

    runtime, backend = make_runtime(tmp_path, handler)
    result = ScoutDraftGraph(runtime).run(make_profile(), make_spec())

    assert backend.kinds.count("classifier") == 2
    assert result.assessment.tier == "STRONG"
    assert result.notice is not None and "classifier fallback" in result.notice
    # two invalid classifier responses are still traced
    assert len([tid for tid in result.trace_ids]) == 5
    assert result.draft.mode == "llm"


def test_invalid_structured_output_recovers_on_retry(tmp_path) -> None:
    def handler(kind: str, request: ChatRequest, call_number: int) -> ChatResult:
        if kind == "classifier":
            if call_number == 1:
                return make_result('{"tier": "AMAZING"}')
            return make_result(
                {"tier": "WEAK", "focus": ["confirm target lanes"], "rationale": "retry ok"}
            )
        return happy_handler(kind, request, call_number)

    runtime, backend = make_runtime(tmp_path, handler)
    result = ScoutDraftGraph(runtime).run(make_profile(), make_spec())

    assert backend.kinds.count("classifier") == 2
    assert result.assessment.tier == "WEAK"
    assert result.assessment.rationale == "retry ok"
    assert result.draft.mode == "llm"


def test_unavailable_llm_falls_back_without_raising(tmp_path) -> None:
    from observability.config import ConfigurationError

    class RefusingBackend:
        def __init__(self) -> None:
            self.calls = 0

        def chat(self, request, *, api_key, timeout_seconds):
            self.calls += 1
            raise ConfigurationError("LLM_API_KEY is required for non-loopback endpoints.")

    backend = RefusingBackend()
    settings = LLMSettings(
        base_url="https://api.deepseek.test/v1",
        api_key="",
        model="deepseek-chat",
        trace_file=tmp_path / "traces.jsonl",
    )
    runtime = LLMRuntime(settings, backend=backend)
    result = ScoutDraftGraph(runtime).run(make_profile(), make_spec())

    assert result.draft.mode == "deterministic"
    assert result.draft.notice is not None
    assert "deterministic" in result.draft.notice.lower()
    assert result.replans == 0
    assert result.llm_attempted is False
    assert backend.calls > 0


def test_graph_without_llm_returns_deterministic_draft() -> None:
    result = ScoutDraftGraph(None).run(make_profile(), make_spec())
    assert result.draft.mode == "deterministic"
    assert result.trace_ids == ()
    assert result.replans == 0
    assert [event.tool for event in result.tool_events] == [
        "build_base_draft",
        "polish_dutch",
        "verify_numbers",
    ]
    assert [event.ok for event in result.tool_events] == [True, False, False]


def test_max_tool_calls_caps_the_tool_loop(tmp_path) -> None:
    runtime, _backend = make_runtime(tmp_path, happy_handler)
    result = ScoutDraftGraph(runtime, max_replans=1, max_tool_calls=1).run(
        make_profile(), make_spec()
    )
    assert len(result.tool_events) <= 1
    assert result.draft.mode == "deterministic"
    assert result.draft.notice is not None
    assert "deterministic" in result.draft.notice
    assert result.draft.simulated is True


def test_llm_tool_calls_are_not_used_for_graph_structured_output(tmp_path) -> None:
    """The graph uses JSON mode, not function calling."""

    def handler(kind: str, request: ChatRequest, call_number: int) -> ChatResult:
        result = happy_handler(kind, request, call_number)
        return ChatResult(
            content=result.content,
            tool_calls=(ToolCall(id="tc", name="unused", arguments="{}"),),
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )

    runtime, backend = make_runtime(tmp_path, handler)
    ScoutDraftGraph(runtime).run(make_profile(), make_spec())
    assert all(request.tools == () for request in backend.requests)
