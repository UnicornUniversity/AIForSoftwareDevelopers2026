"""Read the ontology's disjointness axioms.

Disjointness is what lets the application prove that a known topping is *not*
in an excluded category. Without it, "TomatoTopping is not a MeatTopping" would
be a guess. The original ontology states the topping categories are pairwise
disjoint, and that is exactly the fact the evaluator leans on.
"""

from __future__ import annotations

from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF

from src.ontology.loader import ancestors


def disjoint_groups(graph: Graph) -> list[frozenset[str]]:
    groups: list[frozenset[str]] = []
    for subject in graph.subjects(RDF.type, OWL.AllDisjointClasses):
        members = _list_members(graph, graph.value(subject, OWL.members))
        if len(members) >= 2:
            groups.append(frozenset(members))
    for left, right in graph.subject_objects(OWL.disjointWith):
        if isinstance(left, URIRef) and isinstance(right, URIRef):
            groups.append(frozenset({str(left), str(right)}))
    return groups


def _list_members(graph: Graph, node) -> list[str]:
    members: list[str] = []
    seen = set()
    while node is not None and node != RDF.nil and node not in seen:
        seen.add(node)
        first = graph.value(node, RDF.first)
        if isinstance(first, URIRef):
            members.append(str(first))
        node = graph.value(node, RDF.rest)
    return members


class Disjointness:
    """Ancestor-aware disjointness: a subclass inherits its parent's exclusion."""

    def __init__(self, graph: Graph):
        self.graph = graph
        self.groups = disjoint_groups(graph)

    def proven_disjoint(self, left: str, right: str) -> bool:
        """True when no individual can be in both classes.

        The two classes must be excluded by *different* members of a disjoint
        group. Sharing an ancestor is not enough: every topping shares
        pizza:PizzaTopping, and PizzaTopping itself is a member of a disjoint
        group with Pizza and PizzaBase.
        """
        left_ancestors = ancestors(self.graph, left)
        right_ancestors = ancestors(self.graph, right)
        for group in self.groups:
            left_hits = left_ancestors & group
            right_hits = right_ancestors & group
            if any(a != b for a in left_hits for b in right_hits):
                return True
        return False
