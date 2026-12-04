"""IRIs and names shared by every component.

The Pizza Ontology namespace is unusual: the fragment marker follows a file
name ending in ``.owl``, so the namespace is .../pizza.owl# and the local name
comes after the ``#``.
"""

from __future__ import annotations

from rdflib import Namespace

ONTOLOGY_URL = "https://protege.stanford.edu/ontologies/pizza/pizza.owl"

PIZZA = Namespace("http://www.co-ode.org/ontologies/pizza/pizza.owl#")
APP = Namespace("https://example.org/ai-pizza-assistant#")

PREFIX_HEADER = """PREFIX pizza: <http://www.co-ode.org/ontologies/pizza/pizza.owl#>
PREFIX app:   <https://example.org/ai-pizza-assistant#>
PREFIX rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:   <http://www.w3.org/2001/XMLSchema#>
"""

# Classes the application and its prompts rely on.
CORE_CLASSES = {
    "Pizza",
    "PizzaTopping",
    "NamedPizza",
    "VegetarianPizza",
    "NonVegetarianPizza",
    "MeatTopping",
    "FishTopping",
    "CheeseTopping",
    "VegetableTopping",
    "HerbSpiceTopping",
    "FruitTopping",
    "NutTopping",
    "SauceTopping",
}

# The user-facing category classes offered to the language model.
CATEGORY_CLASSES = (
    "MeatTopping",
    "FishTopping",
    "CheeseTopping",
    "VegetableTopping",
    "HerbSpiceTopping",
    "FruitTopping",
    "NutTopping",
    "SauceTopping",
)


def local_name(iri: str) -> str:
    """Return the short name of an IRI (after ``#`` or the last ``/``)."""
    text = str(iri)
    return text.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def is_pizza_iri(iri: str) -> bool:
    return str(iri).startswith(str(PIZZA))


def is_app_iri(iri: str) -> bool:
    return str(iri).startswith(str(APP))
