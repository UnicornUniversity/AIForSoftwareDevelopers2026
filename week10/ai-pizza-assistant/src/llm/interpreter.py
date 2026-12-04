"""Natural language -> validated requirements.

The model proposes identifiers; this module decides whether they exist. A
proposal that does not resolve is never silently dropped and never becomes a
made-up class: it goes into ``unmapped_terms`` and forces a clarification. The
JSON schema is the one in the project brief, with ``target_recipe`` added for
the "is this pizza vegetarian?" demonstrations.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from src.llm.client import LLMClient, LLMError, LLMRequest
from src.models import Requirements
from src.ontology.loader import label_of
from src.ontology.mapping import ClassIndex
from src.vocabulary import local_name

SYSTEM_PROMPT = """\
You convert a customer's pizza request into strict JSON for a knowledge-graph
application. You are a language interface only: you do not decide which pizzas
match, and you never invent ontology classes.

Rules:
- Use only identifiers from the supplied ontology list. Copy them exactly.
- Categories are broad classes (for example pizza:CheeseTopping). Use them when
  the customer names a category such as cheese, meat, seafood, vegetables.
- Ingredients are specific topping classes (for example pizza:OliveTopping).
- "vegetarian" means exclude_categories must contain both pizza:MeatTopping and
  pizza:FishTopping.
- If a term is not in the list and you are not confident, put the customer's
  wording in unmapped_terms instead of guessing.
- target_recipe is set only when the customer asks about one named pizza.
- Reply with JSON only, no prose and no markdown fences."""

SCHEMA = {
    "exclude_categories": ["pizza:MeatTopping"],
    "require_categories": ["pizza:CheeseTopping"],
    "excluded_ingredients": ["pizza:OliveTopping"],
    "required_ingredients": [],
    "unmapped_terms": [],
    "clarification_question": None,
    "target_recipe": None,
}


@dataclass
class Interpretation:
    requirements: Requirements
    raw: dict = field(default_factory=dict)
    error: str | None = None


def interpret(
    text: str,
    client: LLMClient,
    index: ClassIndex,
    recipes: list[tuple[str, str]],
) -> Interpretation:
    request = LLMRequest(
        stage="interpreter",
        system=SYSTEM_PROMPT,
        user=_user_prompt(text, index, recipes),
        json_mode=True,
        key=text,
    )
    try:
        answer = client.complete(request)
    except LLMError as exc:
        return Interpretation(
            requirements=Requirements(clarification_question=str(exc)),
            raw={"error": str(exc), "stage": "interpreter"},
            error=str(exc),
        )

    try:
        payload = json.loads(_strip_fences(answer))
        if not isinstance(payload, dict):
            raise ValueError("the response is not a JSON object")
    except (ValueError, json.JSONDecodeError) as exc:
        return Interpretation(
            requirements=Requirements(
                clarification_question="I could not read the interpretation. "
                "Could you rephrase the request?"
            ),
            raw={"error": str(exc), "raw": answer, "stage": "interpreter"},
            error=str(exc),
        )

    requirements = validate_payload(payload, index, recipes)
    return Interpretation(requirements=requirements, raw=payload)


def validate_payload(
    payload: dict,
    index: ClassIndex,
    recipes: list[tuple[str, str]],
) -> Requirements:
    """Turn a model payload into requirements that only name real classes."""
    mapping: list[tuple[str, str]] = []
    unmapped: list[str] = []

    def resolve_terms(field_name: str) -> tuple[str, ...]:
        values = payload.get(field_name) or []
        if isinstance(values, str):
            values = [values]
        resolved: list[str] = []
        for value in values:
            term = str(value).strip()
            if not term:
                continue
            iri = index.resolve(term)
            if iri is None:
                if term not in unmapped:
                    unmapped.append(term)
                continue
            if iri not in resolved:
                resolved.append(iri)
            mapping.append((term, iri))
        return tuple(resolved)

    exclude_categories = resolve_terms("exclude_categories")
    require_categories = resolve_terms("require_categories")
    excluded_ingredients = resolve_terms("excluded_ingredients")
    required_ingredients = resolve_terms("required_ingredients")

    raw_unmapped = payload.get("unmapped_terms") or []
    if isinstance(raw_unmapped, str):
        raw_unmapped = [raw_unmapped]
    for term in raw_unmapped:
        term = str(term).strip()
        if term and term not in unmapped and index.resolve(term) is None:
            unmapped.append(term)

    target = payload.get("target_recipe")
    target_iri = _resolve_recipe(target, recipes) if target else None
    if target and target_iri is None:
        term = str(target).strip()
        if term and term not in unmapped:
            unmapped.append(term)
    if target_iri:
        mapping.append((str(target), target_iri))

    clarification = payload.get("clarification_question")
    if clarification is not None:
        clarification = str(clarification).strip() or None
    if unmapped and clarification is None:
        clarification = (
            "I could not map these terms to the pizza ontology: "
            + ", ".join(unmapped)
            + ". Could you name the ingredient or category differently?"
        )

    return Requirements(
        exclude_categories=exclude_categories,
        require_categories=require_categories,
        excluded_ingredients=excluded_ingredients,
        required_ingredients=required_ingredients,
        unmapped_terms=tuple(unmapped),
        clarification_question=clarification,
        mapping=tuple(mapping),
        target_recipe=target_iri,
    )


def _resolve_recipe(term: str, recipes: list[tuple[str, str]]) -> str | None:
    text = str(term).strip()
    for iri, label in recipes:
        if text in (iri, label, local_name(iri), f"app:{local_name(iri)}"):
            return iri
    lowered = text.lower()
    matches = [iri for iri, label in recipes if label.lower() == lowered]
    return matches[0] if len(matches) == 1 else None


def _strip_fences(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    without_first = stripped.split("\n", 1)[1] if "\n" in stripped else ""
    return without_first.rsplit("```", 1)[0].strip()


def _user_prompt(text: str, index: ClassIndex, recipes: list[tuple[str, str]]) -> str:
    categories = index.category_iris()
    topping_lines = []
    for iri in sorted(index.classes):
        if index.kind(iri) != "topping":
            continue
        if local_name(iri) in ("PizzaTopping", "VegetarianTopping", "NonVegetarianTopping"):
            continue
        topping_lines.append(f"- {index.prefixed(iri)} — {label_of(index.graph, iri)}")
    recipe_lines = [f"- {local_name(iri)} — {label}" for iri, label in recipes]

    return "\n".join(
        [
            "Categories (use for broad requirements):",
            *[f"- {index.prefixed(iri)} — {index.label(iri)}" for iri in categories],
            "",
            "Topping classes (use for specific ingredients):",
            *topping_lines,
            "",
            "Recipes in the catalog (only for target_recipe):",
            *recipe_lines,
            "",
            "Response schema:",
            json.dumps(SCHEMA, indent=2),
            "",
            "Customer request:",
            text,
        ]
    )
