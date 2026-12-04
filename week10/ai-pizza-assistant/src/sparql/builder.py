"""Build the SPARQL used to retrieve recipes for validated requirements.

Only validated class IRIs are interpolated, never raw model text. The query
retrieves facts and applies the constraints that can be decided by the graph:
an excluded class removes a recipe that certainly has a topping under it, and a
required class keeps only recipes that certainly have one.

Vegetarian is deliberately not a SPARQL filter here. `pizza:VegetarianPizza` is
defined through negation, so a recipe whose list is incomplete simply has no
such type - filtering on it would silently drop the POSSIBLE matches and hide
the open-world lesson. The evaluator applies that rule after retrieval and
labels the state. The query comments say so, because the inspector shows the
exact text.
"""

from __future__ import annotations

from src.config import MAX_ROWS
from src.models import Requirements
from src.vocabulary import PIZZA, PREFIX_HEADER, local_name


def _iri(iri: str) -> str:
    return f"<{iri}>"


def build_query(requirements: Requirements, max_rows: int = MAX_ROWS) -> str:
    lines: list[str] = [
        PREFIX_HEADER.rstrip("\n"),
        "",
        "# Generated from validated requirements; no model text is interpolated.",
    ]

    if requirements.target_recipe:
        lines.append(f"# Target recipe: {local_name(requirements.target_recipe)}")
    for iri in requirements.exclude_categories:
        lines.append(f"# excluded category:  {local_name(iri)}")
    for iri in requirements.excluded_ingredients:
        lines.append(f"# excluded ingredient: {local_name(iri)}")
    for iri in requirements.require_categories:
        lines.append(f"# required category:  {local_name(iri)}")
    for iri in requirements.required_ingredients:
        lines.append(f"# required ingredient: {local_name(iri)}")
    if _asks_vegetarian(requirements):
        lines.append(
            "# vegetarian: evaluated after retrieval (OWA), not a FILTER - an "
            "incomplete recipe has no VegetarianPizza type in the inferred graph"
        )

    lines += [
        "",
        "SELECT DISTINCT ?recipe ?label ?complete ?topping ?toppingLabel ?toppingClass",
        "WHERE {",
        "  ?recipe a app:Recipe ;",
        "          rdfs:label ?label ;",
        "          app:ingredientsComplete ?complete .",
        "  OPTIONAL {",
        "    ?recipe pizza:hasTopping ?topping .",
        "    OPTIONAL { ?topping rdfs:label ?toppingLabel }",
        "    OPTIONAL { ?topping a ?toppingClass . FILTER(isIRI(?toppingClass)) }",
        "  }",
    ]

    if requirements.target_recipe:
        # A targeted question wants the recipe even when it violates something;
        # the evaluator explains the violation.
        lines.append(f"  VALUES ?recipe {{ {_iri(requirements.target_recipe)} }}")
    else:
        for iri in _constraints(requirements):
            lines.append(
                "  FILTER NOT EXISTS { ?recipe pizza:hasTopping ?excluded . "
                f"?excluded a/rdfs:subClassOf* {_iri(iri)} . }}"
            )
        for iri in _requirements(requirements):
            lines.append(
                "  FILTER EXISTS { ?recipe pizza:hasTopping ?required . "
                f"?required a/rdfs:subClassOf* {_iri(iri)} . }}"
            )

    lines += [
        "}",
        "ORDER BY ?label ?topping",
        f"LIMIT {int(max_rows)}",
    ]
    return "\n".join(lines)


def _constraints(requirements: Requirements) -> list[str]:
    seen: list[str] = []
    for iri in (*requirements.exclude_categories, *requirements.excluded_ingredients):
        if iri not in seen:
            seen.append(iri)
    return seen


def _requirements(requirements: Requirements) -> list[str]:
    seen: list[str] = []
    for iri in (*requirements.require_categories, *requirements.required_ingredients):
        if iri not in seen:
            seen.append(iri)
    return seen


def _asks_vegetarian(requirements: Requirements) -> bool:
    """A vegetarian request is expressed as excluding meat and fish."""
    excluded = set(requirements.exclude_categories)
    return {str(PIZZA.MeatTopping), str(PIZZA.FishTopping)} <= excluded
