"""Turn the evaluation trace into prose without letting it invent facts.

The model sees only the recipes, toppings, states, and reasons that the
pipeline produced. Its answer is checked against the known topping vocabulary:
naming an ingredient that is not in the retrieved facts replaces the answer
with the deterministic template. The template is also the whole answer when no
provider is configured.
"""

from __future__ import annotations

import re

from src.llm.client import LLMClient, LLMError, LLMRequest
from src.models import CONFIRMED, POSSIBLE, REJECTED, Evaluation, Requirements
from src.ontology.loader import ancestors
from src.ontology.mapping import ClassIndex
from src.vocabulary import CATEGORY_CLASSES, local_name

SYSTEM_PROMPT = """\
You explain pizza recommendations that were produced by an ontology and a
reasoner. Use only the facts in the message. Do not name any ingredient that is
not listed for a recipe, and do not claim that an unknown ingredient is absent.
Explain the state of each pizza:
- CONFIRMED MATCH means the list is complete and every requirement is met.
- POSSIBLE MATCH / INSUFFICIENT INFORMATION means nothing known violates the
  request, but the information is not complete enough to confirm it.
- REJECTED means a known ingredient or a provably unmet requirement violates
  the request; say which one.
Be concise (3-6 sentences), concrete, and do not use markdown tables."""


def explain(
    evaluation: Evaluation,
    requirements: Requirements,
    client: LLMClient | None,
    index: ClassIndex,
    key: str,
) -> str:
    if client is None or not client.available or not evaluation.results:
        return fallback_explanation(evaluation, requirements)

    request = LLMRequest(
        stage="explainer",
        system=SYSTEM_PROMPT,
        user=facts_block(evaluation, requirements),
        key=key,
    )
    try:
        answer = client.complete(request).strip()
    except LLMError:
        return fallback_explanation(evaluation, requirements)

    invented = invented_ingredients(answer, evaluation, index, requirements)
    if invented:
        return (
            fallback_explanation(evaluation, requirements)
            + "\n\n_(The model mentioned ingredients that are not in the "
            + "retrieved facts: "
            + ", ".join(invented)
            + ", so its wording was replaced by this grounded summary.)_"
        )
    return answer


def invented_ingredients(
    text: str,
    evaluation: Evaluation,
    index: ClassIndex,
    requirements: Requirements | None = None,
) -> list[str]:
    """Known topping names in the prose that are absent from every fact row.

    Class names are removed before the scan: "HamTopping" is a legitimate
    reference to the hierarchy, and its substring "ham" is not a claim that a
    rejected recipe contains ham.

    The ontology labels its classes with their local names ("AnchoviesTopping"),
    so each topping is also scanned under its ingredient wording ("anchovies",
    "mixed seafood"). Topping ancestors and the requested categories are allowed
    too: saying "contains a cheese topping" is grounded when cheese was required.
    """
    cleaned = _strip_class_names(text, index)
    allowed = {result.recipe.label.lower() for result in evaluation.results}
    for result in evaluation.results:
        for topping in result.toppings:
            allowed.add(topping.label.lower())
            allowed |= _display_names(topping.label)
            for parent in ancestors(index.graph, topping.iri):
                allowed |= _display_names(index.label(parent))
    if requirements is not None:
        for iri in (
            *requirements.exclude_categories,
            *requirements.require_categories,
            *requirements.excluded_ingredients,
            *requirements.required_ingredients,
        ):
            allowed.add(index.label(iri).lower())
            allowed |= _display_names(index.label(iri))

    found: list[str] = []
    for iri in index.classes:
        if index.kind(iri) != "topping" or local_name(iri) in CATEGORY_CLASSES:
            continue
        for name in _display_names(index.label(iri)):
            if len(name) < 4 or name in ("pizza topping",):
                continue
            if name in allowed:
                continue
            if re.search(rf"\b{re.escape(name)}\b", cleaned):
                found.append(name)
    return sorted(set(found))


def _display_names(label: str) -> set[str]:
    """Ingredient wording of a class label: "AnchoviesTopping" -> "anchovies"."""
    name = label.strip()
    lowered = name.lower()
    for suffix in ("toppings", "topping"):
        if lowered.endswith(suffix) and len(name) > len(suffix):
            name = name[: -len(suffix)]
            break
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return {name.lower(), spaced.lower()}


def _strip_class_names(text: str, index: ClassIndex) -> str:
    """Remove class references such as "HamTopping" before the ingredient scan."""
    cleaned = text
    for name in sorted(
        {
            local_name(iri)
            for iri in index.classes
            if local_name(iri).lower().endswith("topping")
        },
        key=len,
        reverse=True,
    ):
        cleaned = re.sub(re.escape(name), " ", cleaned, flags=re.IGNORECASE)
    return cleaned


def facts_block(evaluation: Evaluation, requirements: Requirements) -> str:
    lines = ["Requirements as validated identifiers:"]
    if not requirements.as_dict()["mapping"] and requirements.is_empty:
        lines.append("- none (list the catalog)")
    for item in (
        *[f"- exclude category {label}" for label in requirements.exclude_categories],
        *[f"- require category {label}" for label in requirements.require_categories],
        *[f"- exclude ingredient {label}" for label in requirements.excluded_ingredients],
        *[f"- require ingredient {label}" for label in requirements.required_ingredients],
    ):
        lines.append(item)
    if requirements.target_recipe:
        lines.append(f"- target recipe {requirements.target_recipe}")

    lines.append("")
    lines.append("Recipes:")
    for result in evaluation.results:
        toppings = ", ".join(topping.label for topping in result.toppings) or "none"
        lines.append(
            f"- {result.recipe.label}: {result.state}. "
            f"Toppings: {toppings}. "
            f"Ingredient list complete: {result.recipe.ingredients_complete}. "
            f"Reasoner types: {', '.join(result.inferred_types) or 'none'}. "
            f"Reasons: {' '.join(result.violations + result.reasons)}"
        )
    if evaluation.reasoner.available:
        lines.append("")
        lines.append(f"Reasoner: {evaluation.reasoner.status_label}.")
    else:
        lines.append("")
        lines.append(
            "Reasoner artifacts unavailable; states come from the documented "
            "application rules."
        )
    return "\n".join(lines)


def fallback_explanation(evaluation: Evaluation, requirements: Requirements) -> str:
    if not evaluation.results:
        return (
            "No recipe in the catalog satisfies the request as stated. "
            + (
                "The excluded ingredients or categories remove every candidate."
                if not evaluation.reasoner.available
                else "SPARQL found no candidate recipe."
            )
        )

    groups = {
        CONFIRMED: [r for r in evaluation.results if r.state == CONFIRMED],
        POSSIBLE: [r for r in evaluation.results if r.state == POSSIBLE],
        REJECTED: [r for r in evaluation.results if r.state == REJECTED],
    }
    lines: list[str] = []
    if groups[CONFIRMED]:
        lines.append(
            "**Confirmed:** "
            + "; ".join(
                f"{r.recipe.label} ({', '.join(t.label for t in r.toppings)})"
                for r in groups[CONFIRMED]
            )
            + ". Their ingredient lists are complete and satisfy the request."
        )
    if groups[POSSIBLE]:
        lines.append(
            "**Possible, but not confirmed:** "
            + "; ".join(
                f"{r.recipe.label} ({', '.join(t.label for t in r.toppings) or 'no toppings listed'})"
                for r in groups[POSSIBLE]
            )
            + ". Nothing known contradicts the request, but the open-world "
            "assumption means the missing information cannot prove a negative."
        )
    if groups[REJECTED]:
        detail = []
        for result in groups[REJECTED]:
            reason = (
                result.violations[0] if result.violations else result.reasons[0]
            )
            detail.append(f"{result.recipe.label}: {reason}")
        lines.append("**Rejected:** " + " ".join(detail))

    if requirements.unmapped_terms:
        lines.append(
            "Some terms were not mapped to the ontology: "
            + ", ".join(requirements.unmapped_terms)
            + ", so they did not influence the result."
        )
    if not evaluation.reasoner.available:
        lines.append(
            "_HermiT artifacts were not available; application rules produced "
            "these states from asserted facts only._"
        )
    return "\n\n".join(lines)


def llm_only_answer(text: str, client: LLMClient | None, key: str) -> str:
    """The comparison arm: the same model, with no ontology and no catalog."""
    if client is None or not client.available:
        return (
            "The LLM-only comparison needs a configured provider. "
            "This answer is intentionally not simulated."
        )
    request = LLMRequest(
        stage="llm_only",
        system=(
            "You are a helpful pizza assistant. Answer the customer using your "
            "general knowledge. You have no menu, no ontology, and no database."
        ),
        user=text,
        key=key,
    )
    try:
        return client.complete(request).strip()
    except LLMError as exc:
        return f"The LLM-only comparison failed: {exc}"
