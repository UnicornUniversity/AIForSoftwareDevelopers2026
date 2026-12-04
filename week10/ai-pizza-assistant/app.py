"""Streamlit front end for the AI Pizza Assistant.

The UI never decides anything. It renders the trace the pipeline produced, so
the Knowledge Inspector shows the same objects the tests exercise.
"""

from __future__ import annotations

import hashlib
import html

import streamlit as st

from src.config import DEEPSEEK_API_KEY, DEEPSEEK_MODEL, EXPECTED_SHA256, PIZZA_ONTOLOGY_PATH
from src.llm.client import DeepSeekClient, demo_fixture_client
from src.models import CONFIRMED, POSSIBLE, REJECTED, AnalysisTrace
from src.pipeline import PizzaPipeline
from src.sparql.guardrails import UnsafeQueryError, run_query
from src.sparql.presets import BY_TITLE, PRESETS

DEMOS = [
    ("1. Vegetarian with cheese", "I want a vegetarian pizza with cheese."),
    ("2. Semantic hierarchy", "I don't want meat, including ham and pepperoni."),
    ("3. Exclusion rules", "I want vegetarian pizza without olives or mushrooms."),
    ("4. Open world", "Is the House Pizza definitely vegetarian?"),
    ("5. Explain a rejection", "Why isn't Pepperoni Pizza vegetarian?"),
    ("6. Unknown ingredients", "I want pizza without meat, but I don't know what some of the ingredients are."),
]

STATE_CLASS = {
    CONFIRMED: "confirmed",
    POSSIBLE: "possible",
    REJECTED: "rejected",
}


def main() -> None:
    st.set_page_config(page_title="AI Pizza Assistant", page_icon="🍕", layout="wide")
    _style()
    st.title("AI Pizza Assistant")
    st.caption("An AI application powered by ontologies and knowledge graphs.")

    mode, compare = _sidebar()
    pipeline = _pipeline(mode)
    if pipeline is None:
        return

    _demo_buttons()
    _handle_input(pipeline, compare)
    st.divider()
    _history()
    history = st.session_state.get("history", [])
    if history:
        _render_turn(history[-1], compare)
        _inspector(history[-1], pipeline)


def _sidebar() -> tuple[str, bool]:
    with st.sidebar:
        st.header("Runtime")
        has_key = bool(DEEPSEEK_API_KEY)
        st.write(f"Provider: **DeepSeek** · model `{DEEPSEEK_MODEL}`")
        st.write("API key: " + ("configured" if has_key else "**not configured**"))
        if not has_key:
            st.caption(
                "Copy `.env.example` to `.env` and set `DEEPSEEK_API_KEY` to use "
                "the live model. Offline demo mode replays recorded answers."
            )
        st.divider()
        offline = st.toggle(
            "Offline demo mode",
            value=not has_key,
            help="Replays recorded LLM answers from tests/fixtures/llm/demos.json.",
        )
        mode = "fixtures" if offline else "deepseek"
        compare = st.toggle(
            "Compare with LLM alone",
            value=False,
            help="Shows the same model answering without the ontology, labelled unverified.",
        )
        st.divider()
        pipeline = _pipeline(mode)
        if pipeline is not None:
            _status(pipeline)
        st.divider()
        if st.button("Clear conversation"):
            st.session_state.history = []
            st.rerun()
        st.caption("Six demo presets in the sidebar; type a request of your own below.")
    return mode, compare


def _status(pipeline: PizzaPipeline) -> None:
    st.subheader("Knowledge base")
    st.write(f"Ontology triples (asserted): **{pipeline.bundle.asserted_triple_count:,}**")
    st.write(f"Reasoner triples: **{pipeline.bundle.inferred_triple_count:,}**")
    if PIZZA_ONTOLOGY_PATH.exists():
        digest = hashlib.sha256(PIZZA_ONTOLOGY_PATH.read_bytes()).hexdigest()
        if digest == EXPECTED_SHA256:
            st.write("Original ontology: **verified** (SHA-256)")
        else:
            st.write("Original ontology: **checksum mismatch**")
    else:
        st.error("ontology/pizza.owl is missing. Run scripts/download_ontology.py.")
    report = pipeline.report
    st.write(f"Reasoner: **{report.status_label}**")
    if report.unsatisfiable_classes:
        st.caption(
            "Unsatisfiable by design: "
            + ", ".join(iri.rsplit("#", 1)[-1] for iri in report.unsatisfiable_classes)
        )
    if report.generated_at:
        st.caption(f"Inferences generated {report.generated_at} by {report.reasoner}.")


@st.cache_resource(show_spinner="Loading ontologies...")
def _pipeline(mode: str) -> PizzaPipeline | None:
    try:
        if mode == "fixtures":
            return PizzaPipeline.load(client=demo_fixture_client())
        return PizzaPipeline.load(client=DeepSeekClient())
    except Exception as exc:  # missing ontology, bad TTL, ...
        st.error(f"Could not load the knowledge base: {type(exc).__name__}: {exc}")
        return None


def _demo_buttons() -> None:
    st.write("**Demo presets**")
    columns = st.columns(3)
    for index, (label, prompt) in enumerate(DEMOS):
        with columns[index % 3]:
            if st.button(label, width="stretch"):
                st.session_state.pending = prompt
                st.rerun()


def _handle_input(pipeline: PizzaPipeline, compare: bool) -> None:
    st.session_state.setdefault("history", [])
    text = st.text_input(
        "Customer request",
        placeholder="e.g. I want a vegetarian pizza with cheese.",
        label_visibility="collapsed",
    )
    send = st.button("Send", type="primary")

    pending = st.session_state.pop("pending", None)
    prompt = pending or (text.strip() if send and text.strip() else "")
    if not prompt:
        return

    with st.spinner("Interpreting, querying the graph, and evaluating..."):
        trace = pipeline.ask(prompt, compare=compare)
    st.session_state.history.append(trace)


def _history() -> None:
    # The latest turn is rendered by _render_turn; earlier turns stay compact.
    for trace in st.session_state.history[:-1]:
        with st.chat_message("user"):
            st.write(trace.user_input)
        with st.chat_message("assistant"):
            st.markdown(trace.explanation)
            _counts(trace)


def _render_turn(trace: AnalysisTrace, compare: bool) -> None:
    with st.chat_message("user"):
        st.write(trace.user_input)
    with st.chat_message("assistant"):
        if trace.clarification:
            st.warning(trace.clarification)
        else:
            _counts(trace)
            for result in trace.evaluation.results:
                _card(result)
        st.markdown(trace.explanation)
        if compare and trace.comparison:
            st.divider()
            left, right = st.columns(2)
            with left:
                st.subheader("LLM alone — unverified")
                st.caption("Same model, no ontology, no catalog, no traceability.")
                st.write(trace.comparison["llm_only"])
            with right:
                st.subheader("Ontology-augmented")
                st.caption("Identifiers validated; states come from the graph and rules.")
                st.markdown(trace.explanation)


def _counts(trace: AnalysisTrace) -> None:
    results = trace.evaluation.results
    confirmed = sum(1 for result in results if result.state == CONFIRMED)
    possible = sum(1 for result in results if result.state == POSSIBLE)
    rejected = sum(1 for result in results if result.state == REJECTED)
    st.markdown(
        f"**{len(results)}** recipes retrieved · "
        f"<span class='badge confirmed'>{confirmed} confirmed</span> "
        f"<span class='badge possible'>{possible} possible</span> "
        f"<span class='badge rejected'>{rejected} rejected</span>",
        unsafe_allow_html=True,
    )


def _card(result) -> None:
    css = STATE_CLASS.get(result.state, "possible")
    chips = " ".join(
        f"<span class='chip'>{html.escape(topping.label)}</span>"
        for topping in result.toppings
    )
    complete = (
        "complete ingredient list"
        if result.recipe.ingredients_complete
        else "incomplete ingredient list"
    )
    reasons = "".join(
        f"<li>{html.escape(text)}</li>" for text in result.violations + result.reasons
    )
    inferred = ", ".join(result.inferred_types) or "none"
    st.markdown(
        f"""
<div class="card">
  <div class="card-head">
    <span class="pizza">{html.escape(result.recipe.label)}</span>
    <span class="badge {css}">{html.escape(result.state)}</span>
  </div>
  <div class="meta">{html.escape(complete)} · HermiT inferred types: {html.escape(inferred)}</div>
  <div class="chips">{chips or "<span class='chip'>no toppings listed</span>"}</div>
  <ul class="reasons">{reasons}</ul>
</div>
""",
        unsafe_allow_html=True,
    )


def _load_preset(turn: int, generated: str) -> None:
    """Copy the selected teaching query, or the generated query, into the editor."""
    preset = BY_TITLE.get(st.session_state.get(f"inspector-preset-{turn}", ""))
    st.session_state[f"inspector-query-{turn}"] = (
        preset.query if preset is not None else generated
    )


def _inspector(trace: AnalysisTrace, pipeline: PizzaPipeline) -> None:
    st.header("Knowledge Inspector")
    st.caption("Every section is the actual object used in the pipeline, not a retelling.")

    with st.expander("1. User Input", expanded=False):
        st.write(trace.user_input)

    with st.expander("2. LLM Interpretation", expanded=False):
        st.json(trace.interpretation_raw)

    with st.expander("3. Ontology Mapping", expanded=False):
        st.dataframe(trace.mapping_rows, width="stretch", hide_index=True)
        st.caption(
            "Properties used: `rdf:type`, `rdfs:label`, `pizza:hasTopping` (with "
            "`rdfs:subClassOf*` for hierarchy checks), `app:ingredientsComplete`."
        )

    with st.expander("4. Reasoning", expanded=False):
        report = trace.evaluation.reasoner
        st.write(f"**{report.status_label}** · source: {report.source}")
        if report.unsatisfiable_classes:
            st.write(
                "Unsatisfiable classes reported by the reasoner: "
                + ", ".join(iri.rsplit("#", 1)[-1] for iri in report.unsatisfiable_classes)
            )
        for note in trace.evaluation.notes:
            st.caption(note)
        st.dataframe(trace.reasoning_rows, width="stretch", hide_index=True)

    with st.expander("5. SPARQL Query", expanded=False):
        turn = len(st.session_state.get("history", []))
        preset_key = f"inspector-preset-{turn}"
        query_key = f"inspector-query-{turn}"
        choices = ["Generated query for this turn", *(preset.title for preset in PRESETS)]
        choice = st.selectbox(
            "Teaching query",
            choices,
            key=preset_key,
            on_change=_load_preset,
            args=(turn, trace.sparql or ""),
            help="Pick a named query to load it into the editor, then press Run query.",
        )
        preset = BY_TITLE.get(choice)
        if preset is not None:
            st.caption(f"{preset.question} **Expected:** {preset.expected}")
        if query_key not in st.session_state:
            st.session_state[query_key] = trace.sparql or ""
        query = st.text_area(
            "Query",
            key=query_key,
            height=280,
            label_visibility="collapsed",
        )
        if st.button("Run query", type="primary", key=f"inspector-run-{turn}"):
            try:
                rows = run_query(pipeline.bundle.graph, query)
            except UnsafeQueryError as exc:
                st.error(f"Refused: {exc}")
            except Exception as exc:  # malformed SPARQL, unknown prefix, ...
                st.error(f"{type(exc).__name__}: {exc}")
            else:
                if rows:
                    st.dataframe(rows, width="stretch", hide_index=True)
                    st.caption(f"{len(rows)} row(s).")
                else:
                    st.info("The query returned no rows.")

    with st.expander("6. Query Results", expanded=False):
        st.dataframe(trace.sparql_rows, width="stretch", hide_index=True)

    with st.expander("7. Final LLM Response", expanded=False):
        st.markdown(trace.explanation)


def _style() -> None:
    st.markdown(
        """
<style>
.card {
  border: 1px solid rgba(148, 163, 184, .35);
  border-radius: 12px;
  padding: 14px 18px;
  margin-bottom: 12px;
  background: rgba(148, 163, 184, .06);
}
.card-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.pizza { font-size: 1.05rem; font-weight: 650; }
.meta { color: #64748b; font-size: .82rem; margin: 4px 0 8px; }
.badge { padding: 3px 10px; border-radius: 999px; font-size: .72rem; font-weight: 700;
         letter-spacing: .02em; white-space: nowrap; }
.badge.confirmed { background: #dcfce7; color: #14532d; }
.badge.possible  { background: #fef3c7; color: #78350f; }
.badge.rejected  { background: #fee2e2; color: #7f1d1d; }
.chip { display: inline-block; background: rgba(148, 163, 184, .18);
        border-radius: 999px; padding: 2px 10px; margin: 2px 4px 2px 0; font-size: .8rem; }
.chips { margin-bottom: 6px; }
.reasons { margin: 6px 0 0 18px; padding: 0; font-size: .86rem; }
.reasons li { margin-bottom: 3px; }
</style>
""",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
