"""Run HermiT over the original ontology, extension, and catalog.

This module is a build-time tool. The Streamlit app and the offline tests read
the artifacts it writes (``data/reasoning_report.json`` and
``data/inferred_triples.ttl``), so they do not need Java or owlready2.

owlready2 does not parse Turtle, so the merged graph is first serialized as
N-Triples in a gitignored intermediate file.
"""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from src.config import (
    CATALOG_PATH,
    EXTENSION_PATH,
    PIZZA_ONTOLOGY_PATH,
    REASONING_INPUT_PATH,
)
from src.models import ReasonerReport
from src.ontology.loader import parse_catalog, parse_extension, parse_pizza_ontology


def hermit_available() -> bool:
    return (
        importlib.util.find_spec("owlready2") is not None
        and shutil.which("java") is not None
    )


def build_reasoning_input(
    pizza_path: Path = PIZZA_ONTOLOGY_PATH,
    extension_path: Path = EXTENSION_PATH,
    catalog_path: Path = CATALOG_PATH,
) -> Graph:
    graph = Graph()
    for part in (
        parse_pizza_ontology(pizza_path),
        parse_extension(extension_path),
        parse_catalog(catalog_path),
    ):
        for triple in part:
            graph.add(triple)
    return graph


def _superclasses_of(cls) -> set:
    """Named superclasses of an owlready2 class, transitive."""
    found = set()
    stack = [cls]
    while stack:
        node = stack.pop()
        for parent in getattr(node, "is_a", ()):
            if getattr(parent, "iri", None) and parent not in found:
                found.add(parent)
                stack.append(parent)
    return found


def _named(entities) -> set[str]:
    """Full IRIs of named classes only (restrictions have no .iri)."""
    found: set[str] = set()
    for entity in entities:
        iri = getattr(entity, "iri", None)
        if not iri:
            continue
        if iri in (
            "http://www.w3.org/2002/07/owl#Thing",
            "http://www.w3.org/2002/07/owl#Nothing",
        ):
            continue
        found.add(str(iri))
    return found


def run_hermit(
    pizza_path: Path = PIZZA_ONTOLOGY_PATH,
    extension_path: Path = EXTENSION_PATH,
    catalog_path: Path = CATALOG_PATH,
    input_path: Path = REASONING_INPUT_PATH,
) -> ReasonerReport:
    """Run HermiT and return a report. Never raises for a missing reasoner."""
    if not hermit_available():
        missing = []
        if importlib.util.find_spec("owlready2") is None:
            missing.append("owlready2")
        if shutil.which("java") is None:
            missing.append("java")
        return ReasonerReport(
            available=False,
            error="missing " + " and ".join(missing),
            source="not run",
        )

    graph = build_reasoning_input(pizza_path, extension_path, catalog_path)
    input_path.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n" matters: owlready2's format sniffing checks the character
    # before the first newline, and a Windows "\r\n" makes it read the file as
    # RDF/XML.
    with input_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(graph.serialize(format="nt"))

    import owlready2

    from src.vocabulary import APP

    world = owlready2.World()
    # A plain filesystem path, not .as_uri(): owlready2 mishandles file:///C:/...
    # on Windows and ends up opening "/C:/...".
    onto = world.get_ontology(str(input_path)).load()

    recipe_iri = str(APP.Recipe)
    recipe_class = next(
        (cls for cls in onto.classes() if getattr(cls, "iri", None) == recipe_iri),
        None,
    )
    if recipe_class is None:  # pragma: no cover - guarded by the integrity tests
        return ReasonerReport(
            available=True,
            consistent=None,
            error=f"{recipe_iri} is not defined by the extension",
            source="HermiT not run",
        )

    recipe_individuals = list(recipe_class.instances())
    asserted_types = {
        individual.iri: _named(individual.is_a)
        for individual in recipe_individuals
        if getattr(individual, "iri", None)
    }
    asserted_superclasses = {
        cls.iri: _named(cls.is_a) for cls in onto.classes() if getattr(cls, "iri", None)
    }

    consistent: bool | None = True
    error: str | None = None
    try:
        owlready2.sync_reasoner(world, infer_property_values=True, debug=0)
    except owlready2.OwlReadyInconsistentOntologyError:
        consistent = False
    except Exception as exc:  # Java crash, unsupported axiom, timeout, ...
        return ReasonerReport(
            available=True,
            consistent=None,
            error=f"{type(exc).__name__}: {exc}",
            source="HermiT failed",
        )

    # owlready2's Individual.is_a does not list every inferred type when the
    # class is defined through owl:equivalentClass, so ask each class for its
    # instances instead. The class hierarchy above app:Recipe entails a few
    # types for every recipe; those are not reasoner discoveries and are
    # subtracted so the report shows only new knowledge.
    trivial = {
        str(cls.iri)
        for cls in _superclasses_of(recipe_class)
        if getattr(cls, "iri", None)
    }

    inferred_by_recipe: dict[str, set[str]] = {iri: set() for iri in asserted_types}
    for cls in onto.classes():
        class_iri = getattr(cls, "iri", None)
        if not class_iri or str(class_iri) in trivial:
            continue
        for individual in cls.instances():
            iri = getattr(individual, "iri", None)
            if iri in inferred_by_recipe:
                inferred_by_recipe[iri].add(str(class_iri))

    inferred_types: dict[str, tuple[str, ...]] = {}
    for iri, found in inferred_by_recipe.items():
        new = sorted(found - asserted_types.get(iri, set()))
        if new:
            inferred_types[iri] = tuple(new)

    inferred_superclasses: dict[str, tuple[str, ...]] = {}
    for cls in onto.classes():
        iri = getattr(cls, "iri", None)
        if not iri:
            continue
        before = asserted_superclasses.get(iri, set())
        after = _named(cls.is_a)
        new = sorted(after - before)
        if new:
            inferred_superclasses[str(iri)] = tuple(new)

    unsatisfiable = sorted(
        str(cls.iri)
        for cls in world.inconsistent_classes()
        if getattr(cls, "iri", None)
        and not str(cls.iri).endswith("#Nothing")
    )

    return ReasonerReport(
        available=True,
        reasoner="HermiT (owlready2)",
        consistent=consistent,
        unsatisfiable_classes=tuple(unsatisfiable),
        inferred_types=inferred_types,
        inferred_superclasses=inferred_superclasses,
        error=error,
        source="HermiT via owlready2",
    )


def inferred_triples(report: ReasonerReport) -> Graph:
    """A small, readable TTL graph of the inferences the app displays."""
    graph = Graph()
    for individual, types in report.inferred_types.items():
        for class_iri in types:
            graph.add((URIRef(individual), RDF.type, URIRef(class_iri)))
    for cls, superclasses in report.inferred_superclasses.items():
        for parent in superclasses:
            graph.add((URIRef(cls), RDFS.subClassOf, URIRef(parent)))
    return graph
