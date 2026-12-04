"""Read-only SPARQL queries used for teaching and exploration.

The same presets feed three callers so the demos never have to trust a
query printed elsewhere:

- the Knowledge Inspector in ``app.py`` (load into the editable query box);
- ``scripts/sparql_tour.py`` (print and run from the terminal);
- ``tests/test_presets.py`` (guard against drift).

Every query is bounded by the guardrail in ``guardrails.py`` and runs against
the merged graph: the unmodified Pizza Ontology, the documented extension, the
catalog, and the committed HermiT inferences. No preset touches the network.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.vocabulary import PREFIX_HEADER


@dataclass(frozen=True)
class Preset:
    """One named teaching query."""

    key: str
    title: str
    question: str
    expected: str
    query: str


def _query(body: str) -> str:
    return f"{PREFIX_HEADER}\n{body.strip()}\n"


PRESETS: tuple[Preset, ...] = (
    Preset(
        key="catalog",
        title="0. The catalog at a glance",
        question="What is in the catalog, and which lists are complete?",
        expected=(
            "12 rows. Chef's Special and House Pizza are the only complete=false rows."
        ),
        query=_query(
            """
SELECT ?label ?complete (COUNT(?topping) AS ?toppings) WHERE {
  ?recipe a app:Recipe ;
          rdfs:label ?label ;
          app:ingredientsComplete ?complete .
  OPTIONAL { ?recipe pizza:hasTopping ?topping }
}
GROUP BY ?recipe ?label ?complete
ORDER BY ?label
"""
        ),
    ),
    Preset(
        key="meat-toppings",
        title="1. Every kind of meat (hierarchy)",
        question="Which topping classes inherit from MeatTopping?",
        expected=(
            "5 rows: Chicken, Ham, Hot spiced beef, Parma ham, Peperoni sausage. "
            "None of them says 'meat' in its name."
        ),
        query=_query(
            """
SELECT ?topping ?label WHERE {
  ?topping rdfs:subClassOf* pizza:MeatTopping ;
           rdfs:label ?label .
  FILTER (LANG(?label) = "en")
  FILTER (?topping != pizza:MeatTopping)
}
ORDER BY ?label
"""
        ),
    ),
    Preset(
        key="meat-recipes",
        title="2. Recipes that actually contain meat",
        question="Which recipes contain at least one meat topping?",
        expected="2 rows: Pepperoni and Prosciutto.",
        query=_query(
            """
SELECT DISTINCT ?recipe ?label WHERE {
  ?recipe a app:Recipe ;
          rdfs:label ?label ;
          pizza:hasTopping ?topping .
  ?topping a/rdfs:subClassOf* pizza:MeatTopping .
}
ORDER BY ?label
"""
        ),
    ),
    Preset(
        key="inferred-vegetarian",
        title="3. Inferred vegetarian pizzas",
        question="Which recipes did HermiT classify as VegetarianPizza?",
        expected=(
            "6 rows: Funghi, Giardiniera, Margherita, Olive & Onion, Quattro Formaggi, "
            "Vegetarian Special. The type is inferred, not asserted."
        ),
        query=_query(
            """
# No recipe asserts this type. HermiT derives it from the topping classes
# and the closure axiom on each complete ingredient list.
SELECT ?recipe ?label WHERE {
  ?recipe a pizza:VegetarianPizza ;
          rdfs:label ?label .
}
ORDER BY ?label
"""
        ),
    ),
    Preset(
        key="pepperoni-chain",
        title="4. Why Pepperoni is not vegetarian",
        question="Which class and superclass make the Pepperoni recipe non-vegetarian?",
        expected="1 row: Pepperoni → PeperoniSausageTopping → MeatTopping.",
        query=_query(
            """
SELECT ?ingredient ?classLabel ?parentLabel WHERE {
  ?recipe rdfs:label "Pepperoni" ;
          pizza:hasTopping ?topping .
  ?topping rdfs:label ?ingredient ;
           rdf:type ?class .
  ?class rdfs:subClassOf* pizza:MeatTopping .
  FILTER (?class != pizza:MeatTopping)
  ?class rdfs:label ?classLabel .
  FILTER (LANG(?classLabel) = "en")
  ?class rdfs:subClassOf ?parent .
  FILTER (isIRI(?parent))
  ?parent rdfs:label ?parentLabel .
  FILTER (LANG(?parentLabel) = "en")
}
"""
        ),
    ),
    Preset(
        key="ask-meat",
        title="5. Ask the graph a yes/no question",
        question="Is PeperoniSausageTopping a kind of MeatTopping?",
        expected="1 row with ask=true. ASK returns a boolean, not a table.",
        query=_query(
            """
ASK { pizza:PeperoniSausageTopping rdfs:subClassOf* pizza:MeatTopping }
"""
        ),
    ),
    Preset(
        key="house-toppings",
        title="6. Count the toppings of one recipe",
        question="How many toppings does House Pizza list?",
        expected="1 row: count=2. The list is also marked incomplete.",
        query=_query(
            """
SELECT (COUNT(?topping) AS ?count) WHERE {
  app:recipe_house pizza:hasTopping ?topping .
}
"""
        ),
    ),
    Preset(
        key="incomplete-recipes",
        title="7. Recipes with an incomplete ingredient list",
        question="Which recipes have an incomplete ingredient list?",
        expected="2 rows: Chef's Special and House Pizza.",
        query=_query(
            """
SELECT ?recipe ?label WHERE {
  ?recipe a app:Recipe ;
          app:ingredientsComplete false ;
          rdfs:label ?label .
}
ORDER BY ?label
"""
        ),
    ),
)

BY_KEY: dict[str, Preset] = {preset.key: preset for preset in PRESETS}
BY_TITLE: dict[str, Preset] = {preset.title: preset for preset in PRESETS}
