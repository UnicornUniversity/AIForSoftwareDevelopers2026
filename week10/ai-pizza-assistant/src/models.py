"""Small data objects shared by the pipeline.

Keeping these dataclasses separate from the modules that fill them makes the
LLM boundary and the reasoning boundary easy to test without a network.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CONFIRMED = "CONFIRMED MATCH"
POSSIBLE = "POSSIBLE MATCH / INSUFFICIENT INFORMATION"
REJECTED = "REJECTED"


@dataclass(frozen=True)
class Requirements:
    """Validated output of the natural-language interpreter."""

    exclude_categories: tuple[str, ...] = ()
    require_categories: tuple[str, ...] = ()
    excluded_ingredients: tuple[str, ...] = ()
    required_ingredients: tuple[str, ...] = ()
    unmapped_terms: tuple[str, ...] = ()
    clarification_question: str | None = None
    mapping: tuple[tuple[str, str], ...] = ()
    target_recipe: str | None = None

    @property
    def needs_clarification(self) -> bool:
        return bool(self.unmapped_terms or self.clarification_question)

    @property
    def is_empty(self) -> bool:
        return not any(
            (
                self.exclude_categories,
                self.require_categories,
                self.excluded_ingredients,
                self.required_ingredients,
            )
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "exclude_categories": list(self.exclude_categories),
            "require_categories": list(self.require_categories),
            "excluded_ingredients": list(self.excluded_ingredients),
            "required_ingredients": list(self.required_ingredients),
            "unmapped_terms": list(self.unmapped_terms),
            "clarification_question": self.clarification_question,
            "mapping": [{"term": term, "identifier": iri} for term, iri in self.mapping],
            "target_recipe": self.target_recipe,
        }


@dataclass
class ReasonerReport:
    """What HermiT (or the documented fallback) reported."""

    available: bool
    reasoner: str = "HermiT (owlready2)"
    consistent: bool | None = None
    unsatisfiable_classes: tuple[str, ...] = ()
    inferred_types: dict[str, tuple[str, ...]] = field(default_factory=dict)
    inferred_superclasses: dict[str, tuple[str, ...]] = field(default_factory=dict)
    error: str | None = None
    source: str = "not run"
    generated_at: str | None = None

    @property
    def status_label(self) -> str:
        if self.available:
            state = "consistent" if self.consistent else "INCONSISTENT"
            return f"{self.reasoner}: {state}"
        return f"reasoner unavailable ({self.error or 'not installed'})"

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "reasoner": self.reasoner,
            "consistent": self.consistent,
            "unsatisfiable_classes": list(self.unsatisfiable_classes),
            "inferred_types": {
                key: list(value) for key, value in self.inferred_types.items()
            },
            "inferred_superclasses": {
                key: list(value) for key, value in self.inferred_superclasses.items()
            },
            "error": self.error,
            "source": self.source,
            "generated_at": self.generated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReasonerReport":
        return cls(
            available=bool(data.get("available")),
            reasoner=str(data.get("reasoner", "HermiT (owlready2)")),
            consistent=data.get("consistent"),
            unsatisfiable_classes=tuple(data.get("unsatisfiable_classes", ())),
            inferred_types={
                str(key): tuple(value)
                for key, value in data.get("inferred_types", {}).items()
            },
            inferred_superclasses={
                str(key): tuple(value)
                for key, value in data.get("inferred_superclasses", {}).items()
            },
            error=data.get("error"),
            source=str(data.get("source", "report")),
            generated_at=data.get("generated_at"),
        )


@dataclass(frozen=True)
class ToppingFact:
    """One physical topping on one recipe, with its asserted classes."""

    iri: str
    label: str
    classes: tuple[str, ...]


@dataclass(frozen=True)
class Recipe:
    iri: str
    label: str
    topping_iris: tuple[str, ...]
    ingredients_complete: bool
    based_on_named_pizza: str | None = None


@dataclass
class RecipeResult:
    recipe: Recipe
    state: str
    reasons: list[str]
    violations: list[str]
    inferred_types: list[str]
    asserted_types: list[str]
    toppings: list[ToppingFact] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.recipe.label


@dataclass
class Evaluation:
    results: list[RecipeResult]
    reasoner: ReasonerReport
    notes: list[str] = field(default_factory=list)

    def by_state(self, state: str) -> list[RecipeResult]:
        return [result for result in self.results if result.state == state]


@dataclass
class AnalysisTrace:
    """Everything the Knowledge Inspector needs for one turn."""

    user_input: str
    requirements: Requirements
    interpretation_raw: dict[str, Any]
    mapping_rows: list[dict[str, Any]]
    reasoning_rows: list[dict[str, Any]]
    sparql: str
    sparql_rows: list[dict[str, Any]]
    evaluation: Evaluation
    explanation: str
    comparison: dict[str, str] | None = None
    clarification: str | None = None
