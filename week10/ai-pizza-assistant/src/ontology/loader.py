"""Load the original ontology, the extension, and the catalog into RDFLib.

The original file is parsed, never rewritten. Inferred triples (when a reasoner
has exported them) are kept in a separate graph so the UI can distinguish
asserted from inferred knowledge.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from src.config import (
    CATALOG_PATH,
    EXTENSION_PATH,
    INFERRED_PATH,
    PIZZA_ONTOLOGY_PATH,
)
from src.vocabulary import PIZZA, local_name


@dataclass
class OntologyBundle:
    pizza: Graph
    extension: Graph
    catalog: Graph
    inferred: Graph
    graph: Graph

    @property
    def asserted_triple_count(self) -> int:
        return len(self.pizza) + len(self.extension) + len(self.catalog)

    @property
    def inferred_triple_count(self) -> int:
        return len(self.inferred)


def parse_file(path: Path, fmt: str | None = None) -> Graph:
    graph = Graph()
    graph.parse(path, format=fmt)
    return graph


def parse_pizza_ontology(path: Path = PIZZA_ONTOLOGY_PATH) -> Graph:
    if not Path(path).exists():
        raise FileNotFoundError(
            f"{path} is missing. Run `python scripts/download_ontology.py` first."
        )
    return parse_file(Path(path), "xml")


def parse_extension(path: Path = EXTENSION_PATH) -> Graph:
    return parse_file(Path(path), "xml")


def parse_catalog(path: Path = CATALOG_PATH) -> Graph:
    return parse_file(Path(path), "turtle")


def parse_inferred(path: Path = INFERRED_PATH) -> Graph:
    graph = Graph()
    if Path(path).exists():
        graph.parse(path, format="turtle")
    return graph


def load_bundle(include_inferred: bool = True) -> OntologyBundle:
    pizza = parse_pizza_ontology()
    extension = parse_extension()
    catalog = parse_catalog()
    inferred = parse_inferred() if include_inferred else Graph()

    graph = Graph()
    for part in (pizza, extension, catalog, inferred):
        for triple in part:
            graph.add(triple)

    return OntologyBundle(
        pizza=pizza,
        extension=extension,
        catalog=catalog,
        inferred=inferred,
        graph=graph,
    )


def class_iris(graph: Graph) -> set[str]:
    """Every class IRI that appears as a class or as a superclass object."""
    found: set[str] = set()
    for subject in graph.subjects(RDF.type, OWL.Class):
        if isinstance(subject, URIRef):
            found.add(str(subject))
    for subject, obj in graph.subject_objects(RDFS.subClassOf):
        if isinstance(subject, URIRef):
            found.add(str(subject))
        if isinstance(obj, URIRef):
            found.add(str(obj))
    for subject in graph.subjects(OWL.equivalentClass, None):
        if isinstance(subject, URIRef):
            found.add(str(subject))
    return found


def label_of(graph: Graph, iri: str, fallback: str | None = None) -> str:
    node = URIRef(iri)
    for predicate in (RDFS.label, URIRef("http://www.w3.org/2004/02/skos/core#prefLabel")):
        for label in graph.objects(node, predicate):
            if isinstance(label, Literal) and (label.language in (None, "en")):
                return str(label)
    return fallback or local_name(iri)


def direct_subclasses(graph: Graph) -> dict[str, set[str]]:
    """parent -> direct child classes, ignoring blank-node restrictions."""
    children: dict[str, set[str]] = {}
    for child, parent in graph.subject_objects(RDFS.subClassOf):
        if isinstance(child, URIRef) and isinstance(parent, URIRef):
            children.setdefault(str(parent), set()).add(str(child))
    return children


def descendants(graph: Graph, iri: str, include_self: bool = True) -> set[str]:
    children = direct_subclasses(graph)
    seen: set[str] = {str(iri)} if include_self else set()
    stack = [str(iri)]
    while stack:
        node = stack.pop()
        for child in children.get(node, ()):  # pragma: no branch - tiny sets
            if child not in seen:
                seen.add(child)
                stack.append(child)
    return seen


def ancestors(graph: Graph, iri: str, include_self: bool = True) -> set[str]:
    found: set[str] = {str(iri)} if include_self else set()
    stack = [str(iri)]
    while stack:
        node = stack.pop()
        for parent in graph.objects(URIRef(node), RDFS.subClassOf):
            if isinstance(parent, URIRef) and str(parent) not in found:
                found.add(str(parent))
                stack.append(str(parent))
    return found


def path_to_ancestor(graph: Graph, child: str, ancestor: str) -> list[str]:
    """Shortest subclass path child -> ... -> ancestor, or [] if none."""
    target = str(ancestor)
    if str(child) == target:
        return [target]
    queue: list[list[str]] = [[str(child)]]
    seen = {str(child)}
    while queue:
        path = queue.pop(0)
        node = path[-1]
        for parent in graph.objects(URIRef(node), RDFS.subClassOf):
            if not isinstance(parent, URIRef):
                continue
            key = str(parent)
            if key in seen:
                continue
            next_path = path + [key]
            if key == target:
                return next_path
            seen.add(key)
            queue.append(next_path)
    return []


def topping_classes(graph: Graph) -> set[str]:
    """All classes under pizza:PizzaTopping (plus the class itself)."""
    return descendants(graph, PIZZA.PizzaTopping, include_self=True)


def is_topping_label(graph: Graph, iri: str) -> bool:
    return str(iri) in topping_classes(graph)
