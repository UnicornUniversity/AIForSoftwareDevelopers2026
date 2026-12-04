"""Evaluate retrieved recipes under the open-world assumption.

SPARQL has already applied the constraints it can decide. This module decides
the three states, and it is where the open-world distinction is made explicit:

* A known topping under an excluded class is a violation -> REJECTED.
* A topping that is provably disjoint from the excluded class is fine.
* A topping whose class the ontology leaves open (app:UnclassifiedTopping) is
  neither: the application cannot claim absence -> at best POSSIBLE.
* An incomplete ingredient list can never reach CONFIRMED for a request that
  asks about a category the list does not cover.

The rules are application code, not OWL entailment. They are reported as such
next to the reasoner's inferred types.
"""

from __future__ import annotations

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF

from src.models import (
    CONFIRMED,
    POSSIBLE,
    REJECTED,
    Evaluation,
    Recipe,
    RecipeResult,
    ReasonerReport,
    Requirements,
    ToppingFact,
)
from src.ontology.disjointness import Disjointness
from src.ontology.loader import OntologyBundle, label_of, path_to_ancestor
from src.vocabulary import APP


class Semantics:
    """Class hierarchy and disjointness over the loaded graphs."""

    def __init__(self, graph: Graph):
        self.graph = graph
        self.disjointness = Disjointness(graph)

    def label(self, iri: str) -> str:
        return label_of(self.graph, iri)

    def is_kind_of(self, cls: str, ancestor: str) -> bool:
        path = path_to_ancestor(self.graph, cls, ancestor)
        return bool(path)

    def path_text(self, cls: str, ancestor: str) -> str:
        path = path_to_ancestor(self.graph, cls, ancestor)
        if not path:
            return f"{self.label(cls)} is not a {self.label(ancestor)}"
        return " → ".join(self.label(node) for node in path)

    def proven_disjoint(self, left: str, right: str) -> bool:
        return self.disjointness.proven_disjoint(left, right)


def collect_recipes(rows: list[dict]) -> list[Recipe]:
    """Group SPARQL rows into recipes, preserving the query's order."""
    recipes: dict[str, dict] = {}
    for row in rows:
        iri = str(row.get("recipe") or "")
        if not iri:
            continue
        entry = recipes.setdefault(
            iri,
            {
                "label": str(row.get("label") or iri),
                "complete": _as_bool(row.get("complete")),
                "toppings": {},
            },
        )
        topping = row.get("topping")
        if topping is None:
            continue
        topping_iri = str(topping)
        facts = entry["toppings"].setdefault(
            topping_iri, {"label": str(row.get("toppingLabel") or topping_iri), "classes": set()}
        )
        topping_class = row.get("toppingClass")
        if topping_class is not None:
            facts["classes"].add(str(topping_class))

    collected: list[Recipe] = []
    for iri, entry in recipes.items():
        collected.append(
            Recipe(
                iri=iri,
                label=entry["label"],
                topping_iris=tuple(entry["toppings"]),
                ingredients_complete=entry["complete"],
            )
        )
    return collected


def evaluate(
    requirements: Requirements,
    bundle: OntologyBundle,
    report: ReasonerReport,
    rows: list[dict],
) -> Evaluation:
    semantics = Semantics(bundle.graph)
    results = [
        evaluate_recipe(recipe, requirements, semantics, bundle, report)
        for recipe in collect_recipes(rows)
    ]
    notes = [f"Reasoner: {report.status_label}"]
    if not report.available:
        notes.append(
            "Precomputed HermiT inferences are unavailable; states below come "
            "from the documented application rules over asserted facts."
        )
    if requirements.needs_clarification:
        notes.append("Some terms could not be mapped; a clarification is required.")
    return Evaluation(results=results, reasoner=report, notes=notes)


def evaluate_recipe(
    recipe: Recipe,
    requirements: Requirements,
    semantics: Semantics,
    bundle: OntologyBundle,
    report: ReasonerReport,
) -> RecipeResult:
    toppings = _toppings(recipe, bundle.catalog)
    reasons: list[str] = []
    violations: list[str] = []
    uncertain: list[str] = []

    for excluded in (*requirements.exclude_categories, *requirements.excluded_ingredients):
        name = semantics.label(excluded)
        for topping in toppings:
            if any(semantics.is_kind_of(cls, excluded) for cls in topping.classes):
                path = next(
                    semantics.path_text(cls, excluded)
                    for cls in topping.classes
                    if semantics.is_kind_of(cls, excluded)
                )
                violations.append(
                    f"{topping.label} is a {name}: {path}."
                )
                break
        else:
            open_classes = [
                (topping, cls)
                for topping in toppings
                for cls in topping.classes
                if not semantics.proven_disjoint(cls, excluded)
            ]
            if open_classes:
                topping, cls = open_classes[0]
                uncertain.append(
                    f"{topping.label} is typed {semantics.label(cls)}, and the "
                    f"ontology does not state that it is not a {name}; absence "
                    "cannot be proven."
                )
            elif not toppings and not recipe.ingredients_complete:
                uncertain.append(
                    f"No toppings are recorded, and the ingredient list is "
                    f"incomplete, so a {name} cannot be ruled out."
                )

    for required in (*requirements.require_categories, *requirements.required_ingredients):
        name = semantics.label(required)
        found = next(
            (
                topping
                for topping in toppings
                if any(semantics.is_kind_of(cls, required) for cls in topping.classes)
            ),
            None,
        )
        if found is not None:
            path = next(
                semantics.path_text(cls, required)
                for cls in found.classes
                if semantics.is_kind_of(cls, required)
            )
            reasons.append(f"{found.label} satisfies {name}: {path}.")
            continue
        if not recipe.ingredients_complete:
            uncertain.append(
                f"The ingredient list is incomplete, so a {name} could be "
                f"present even though none is listed."
            )
            continue
        open_classes = [
            (topping, cls)
            for topping in toppings
            for cls in topping.classes
            if not semantics.proven_disjoint(cls, required)
        ]
        if open_classes:
            topping, cls = open_classes[0]
            uncertain.append(
                f"{topping.label} is typed {semantics.label(cls)}, and the "
                f"ontology does not state that it is not a {name}; absence "
                "cannot be proven."
            )
        else:
            violations.append(
                f"The complete ingredient list contains no {name}, so the "
                "requirement is not met."
            )

    if violations:
        state = REJECTED
    elif uncertain:
        state = POSSIBLE
        reasons.extend(uncertain)
    elif not recipe.ingredients_complete:
        state = POSSIBLE
        reasons.append(
            "The ingredient list is incomplete, so no negative requirement can "
            "be confirmed under the open-world assumption."
        )
    else:
        state = CONFIRMED
        reasons.append(
            "The ingredient list is complete; every topping is known and "
            "satisfies the stated requirements."
        )

    if not toppings:
        reasons.append("No pizza:hasTopping assertions are recorded for this recipe.")
    if recipe.ingredients_complete:
        reasons.append("app:ingredientsComplete is true.")
    else:
        reasons.append("app:ingredientsComplete is false (open world).")

    return RecipeResult(
        recipe=recipe,
        state=state,
        reasons=reasons,
        violations=violations,
        inferred_types=[semantics.label(iri) for iri in report.inferred_types.get(recipe.iri, ())],
        asserted_types=sorted(
            {
                semantics.label(str(cls))
                for cls in bundle.catalog.objects(URIRef(recipe.iri), RDF.type)
                if isinstance(cls, URIRef)
            }
        ),
        toppings=toppings,
    )


def _toppings(recipe: Recipe, catalog: Graph) -> list[ToppingFact]:
    facts: list[ToppingFact] = []
    for topping_iri in recipe.topping_iris:
        node = URIRef(topping_iri)
        classes = tuple(
            sorted(
                str(cls)
                for cls in catalog.objects(node, RDF.type)
                if isinstance(cls, URIRef)
            )
        )
        facts.append(
            ToppingFact(
                iri=topping_iri,
                label=label_of(catalog, topping_iri),
                classes=classes,
            )
        )
    return facts


def _as_bool(value) -> bool:
    if isinstance(value, Literal):
        return bool(value.toPython())
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1")
    return bool(value)
