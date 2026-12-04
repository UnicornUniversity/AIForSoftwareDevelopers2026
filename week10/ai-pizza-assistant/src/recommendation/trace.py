"""Shape the Knowledge Inspector's rows from the pipeline's own objects.

Nothing here re-derives a decision: the rows are views of what the interpreter,
the query, the evaluator, and the reasoner actually produced. That keeps the
inspector honest when a student expands a section.
"""

from __future__ import annotations

from src.models import AnalysisTrace, Evaluation, Requirements
from src.ontology.loader import label_of
from src.ontology.mapping import ClassIndex


def mapping_rows(
    requirements: Requirements, index: ClassIndex
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for term, iri in requirements.mapping:
        description = index.describe(iri)
        if description is None:
            continue
        rows.append(
            {
                "user term": term,
                "class": description.prefixed,
                "iri": iri,
                "label": description.label,
                "kind": description.kind,
                "path": " → ".join(description.path),
                "descendants": ", ".join(description.descendants) or "—",
            }
        )
    for term in requirements.unmapped_terms:
        rows.append(
            {
                "user term": term,
                "class": "UNMAPPED",
                "iri": "—",
                "label": "not in the ontology",
                "kind": "unknown",
                "path": "clarification required",
                "descendants": "—",
            }
        )
    return rows


def reasoning_rows(evaluation: Evaluation, index: ClassIndex) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for result in evaluation.results:
        rows.append(
            {
                "recipe": result.recipe.label,
                "state": result.state,
                "complete": "true" if result.recipe.ingredients_complete else "false",
                "toppings": ", ".join(topping.label for topping in result.toppings) or "—",
                "asserted types": ", ".join(result.asserted_types) or "—",
                "inferred by HermiT": ", ".join(result.inferred_types) or "—",
                "application check": " ".join(result.violations + result.reasons) or "—",
            }
        )
    return rows


def query_rows(rows: list[dict], graph) -> list[dict[str, str]]:
    shaped: list[dict[str, str]] = []
    for row in rows:
        shaped.append(
            {
                "recipe": _show(row.get("recipe"), graph),
                "label": _show(row.get("label"), graph),
                "complete": _show(row.get("complete"), graph),
                "topping": _show(row.get("topping"), graph),
                "topping label": _show(row.get("toppingLabel"), graph),
                "topping class": _show(row.get("toppingClass"), graph),
            }
        )
    return shaped


def _show(value, graph) -> str:
    if value is None:
        return "—"
    text = str(value)
    if text.startswith("http://") or text.startswith("https://"):
        label = label_of(graph, text)
        short = text.rsplit("#", 1)[-1].rsplit("/", 1)[-1]
        return label if label != short else short
    return text


def build_trace(
    user_input: str,
    requirements: Requirements,
    interpretation_raw: dict,
    evaluation: Evaluation,
    sparql: str,
    rows: list[dict],
    explanation: str,
    index: ClassIndex,
    graph,
    comparison: dict[str, str] | None = None,
    clarification: str | None = None,
) -> AnalysisTrace:
    return AnalysisTrace(
        user_input=user_input,
        requirements=requirements,
        interpretation_raw=interpretation_raw,
        mapping_rows=mapping_rows(requirements, index),
        reasoning_rows=reasoning_rows(evaluation, index),
        sparql=sparql,
        sparql_rows=query_rows(rows, graph),
        evaluation=evaluation,
        explanation=explanation,
        comparison=comparison,
        clarification=clarification,
    )
