"""Turn the language model's identifiers into ontology classes, or reject them.

The language model is allowed to name only classes that exist in the loaded
ontology. Anything else — a plausible-sounding invented IRI, a misspelled term,
a synonym the ontology does not model — comes back as unresolved and drives a
clarification question. The model is never trusted to have made up a class.

Resolution accepts four spellings of the same class: ``pizza:MeatTopping``,
``app:BasilTopping``, the full IRI, and the local name or label in any case.
"""

from __future__ import annotations

from dataclasses import dataclass

from rdflib import Graph

from src.ontology.loader import (
    ancestors,
    class_iris,
    descendants,
    label_of,
    path_to_ancestor,
)
from src.vocabulary import APP, CATEGORY_CLASSES, PIZZA, local_name

TOPPING_ROOT = str(PIZZA.PizzaTopping)
PIZZA_ROOT = str(PIZZA.Pizza)


@dataclass(frozen=True)
class Resolution:
    term: str
    iri: str
    label: str
    prefixed: str
    kind: str
    path: tuple[str, ...]
    descendants: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "term": self.term,
            "iri": self.iri,
            "prefixed": self.prefixed,
            "label": self.label,
            "kind": self.kind,
            "path": list(self.path),
            "descendants": list(self.descendants),
        }


def _normalize(text: str) -> str:
    return "".join(char for char in text.lower() if char.isalnum())


def _singulars(normalized: str) -> set[str]:
    forms = {normalized}
    if normalized.endswith("es") and len(normalized) > 4:
        forms.add(normalized[:-2])
    if normalized.endswith("s") and len(normalized) > 3:
        forms.add(normalized[:-1])
    return forms


class ClassIndex:
    """Lookup table over every class in the ontology and the extension."""

    def __init__(self, graph: Graph):
        self.graph = graph
        self.classes = class_iris(graph)
        # A topping and a named pizza can share a word: pizza:Mushroom is a
        # named pizza, pizza:MushroomTopping is the topping. "mushrooms" in an
        # ingredient request means the topping, so topping classes win an
        # alias collision and pizzas are a weaker fallback.
        ordered = sorted(self.classes, key=lambda iri: (self._rank(iri), iri))
        self._by_name: dict[str, str] = {}
        for iri in ordered:
            for key in self._aliases(iri):
                self._by_name.setdefault(key, iri)

    def _rank(self, iri: str) -> int:
        return {"topping": 0, "pizza": 1}.get(self.kind(iri), 2)

    def _aliases(self, iri: str) -> set[str]:
        """Spellings a person or a model might use for this class."""
        name = local_name(iri)
        label = label_of(self.graph, iri)
        keys: set[str] = {name, label, _normalize(name), _normalize(label)}
        for text in list(keys):
            lowered = text.lower()
            for suffix in ("toppings", "topping"):
                if lowered.endswith(suffix):
                    keys.add(text[: -len(suffix)])
        for text in list(keys):
            keys |= _singulars(_normalize(text))
        return {key for key in keys if key}

    def has(self, iri: str) -> bool:
        return str(iri) in self.classes

    def label(self, iri: str) -> str:
        return label_of(self.graph, iri)

    def prefixed(self, iri: str) -> str:
        if str(iri).startswith(str(PIZZA)):
            return "pizza:" + local_name(iri)
        if str(iri).startswith(str(APP)):
            return "app:" + local_name(iri)
        return str(iri)

    def resolve(self, term: str) -> str | None:
        """Resolve one identifier, or return None. Never invents a class."""
        text = str(term).strip()
        if not text:
            return None
        for prefix, namespace in (("pizza:", PIZZA), ("app:", APP)):
            if text.lower().startswith(prefix):
                candidate = str(namespace) + text.split(":", 1)[1].strip()
                return candidate if self.has(candidate) else None
        if text.startswith("http://") or text.startswith("https://"):
            return text if self.has(text) else None
        text = text.strip("<>")
        if text in self.classes:
            return text
        for key in (text, _normalize(text)):
            if key in self._by_name:
                return self._by_name[key]
        for plural in _singulars(_normalize(text)):
            if plural in self._by_name:
                return self._by_name[plural]
        # Last resort: a distinctive fragment such as "seafood" inside
        # "MixedSeafoodTopping". Only accepted when exactly one class matches,
        # so an ambiguous word goes to clarification instead of a guess.
        needle = _normalize(text)
        if len(needle) >= 4:
            candidates = {
                iri for alias, iri in self._by_name.items() if needle in alias
            }
            if len(candidates) == 1:
                return candidates.pop()
        return None

    def kind(self, iri: str) -> str:
        parents = ancestors(self.graph, iri)
        if TOPPING_ROOT in parents:
            return "topping"
        if PIZZA_ROOT in parents:
            return "pizza"
        return "class"

    def path(self, iri: str) -> tuple[str, ...]:
        """Labels from the class up to PizzaTopping / Pizza."""
        for root in (TOPPING_ROOT, PIZZA_ROOT):
            found = path_to_ancestor(self.graph, iri, root)
            if found:
                return tuple(self.label(node) for node in found)
        return (self.label(iri),)

    def describe(self, term: str) -> Resolution | None:
        iri = self.resolve(term)
        if iri is None:
            return None
        return Resolution(
            term=str(term),
            iri=iri,
            label=self.label(iri),
            prefixed=self.prefixed(iri),
            kind=self.kind(iri),
            path=self.path(iri),
            descendants=tuple(
                sorted(
                    self.label(child)
                    for child in descendants(self.graph, iri, include_self=False)
                )
            ),
        )

    def resolve_all(self, terms: list[str]) -> tuple[list[str], list[str]]:
        """Split terms into resolved IRIs and unresolved originals."""
        resolved: list[str] = []
        unresolved: list[str] = []
        for term in terms:
            iri = self.resolve(term)
            if iri is None:
                if str(term) not in unresolved:
                    unresolved.append(str(term))
            elif iri not in resolved:
                resolved.append(iri)
        return resolved, unresolved

    def category_iris(self) -> list[str]:
        """The category classes offered to the model, in prompt order."""
        return [
            str(PIZZA[name]) for name in CATEGORY_CLASSES if self.has(str(PIZZA[name]))
        ]
