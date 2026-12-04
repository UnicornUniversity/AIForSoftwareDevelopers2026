import unittest

from src.models import Requirements
from src.sparql.builder import build_query
from src.sparql.guardrails import UnsafeQueryError, run_query, validate_query
from src.vocabulary import APP, PIZZA

from tests.support import bundle, vegetarian_requirements


def labels(rows) -> set[str]:
    return {str(row["label"]) for row in rows}


class BuilderTest(unittest.TestCase):
    def test_query_is_a_single_select_with_a_limit(self):
        query = build_query(Requirements())
        self.assertIn("SELECT DISTINCT", query)
        self.assertIn("LIMIT", query)
        self.assertNotIn("INSERT", query.upper())

    def test_exclusion_uses_a_property_path_not_keyword_matching(self):
        query = build_query(Requirements(exclude_categories=(str(PIZZA.MeatTopping),)))
        self.assertIn("rdfs:subClassOf*", query)
        self.assertIn(str(PIZZA.MeatTopping), query)

    def test_target_recipe_selects_only_that_recipe(self):
        rows = run_query(
            bundle().graph,
            build_query(Requirements(target_recipe=str(APP.recipe_pepperoni))),
        )
        self.assertEqual(labels(rows), {"Pepperoni"})


class DemoQueryTest(unittest.TestCase):
    def test_vegetarian_with_cheese_drops_known_meat_and_fish(self):
        requirements = vegetarian_requirements(
            require_categories=(str(PIZZA.CheeseTopping),)
        )
        rows = run_query(bundle().graph, build_query(requirements))
        found = labels(rows)
        for rejected in ("Pepperoni", "Prosciutto", "Frutti di Mare"):
            self.assertNotIn(rejected, found)
        for expected in ("Margherita", "Quattro Formaggi", "House Pizza (incomplete list)"):
            self.assertIn(expected, found)

    def test_hierarchy_demo_excludes_ham_and_pepperoni(self):
        requirements = Requirements(
            exclude_categories=(str(PIZZA.MeatTopping),),
            excluded_ingredients=(
                str(PIZZA.HamTopping),
                str(PIZZA.PeperoniSausageTopping),
            ),
        )
        rows = run_query(bundle().graph, build_query(requirements))
        found = labels(rows)
        self.assertNotIn("Pepperoni", found)
        self.assertNotIn("Prosciutto", found)
        self.assertIn("Margherita", found)

    def test_multiple_exclusions_combine(self):
        requirements = vegetarian_requirements(
            excluded_ingredients=(str(PIZZA.OliveTopping), str(PIZZA.MushroomTopping))
        )
        rows = run_query(bundle().graph, build_query(requirements))
        found = labels(rows)
        self.assertNotIn("Olive & Onion", found)
        self.assertNotIn("Funghi", found)
        self.assertIn("Margherita", found)


class GuardrailTest(unittest.TestCase):
    def test_write_queries_are_refused(self):
        for bad in (
            "INSERT DATA { <urn:a> <urn:b> <urn:c> }",
            "DELETE WHERE { ?s ?p ?o }",
            "SELECT * WHERE { SERVICE <http://example.org> { ?s ?p ?o } }",
            "LOAD <http://example.org/x.ttl>",
        ):
            with self.assertRaises(UnsafeQueryError, msg=bad):
                validate_query(bad)

    def test_limit_is_appended_when_missing(self):
        safe = validate_query("SELECT ?s WHERE { ?s ?p ?o }")
        self.assertIn("LIMIT", safe)

    def test_an_empty_query_is_refused(self):
        with self.assertRaises(UnsafeQueryError):
            validate_query("   ")

    def test_ask_returns_a_boolean_row(self):
        query = (
            f"PREFIX pizza: <{PIZZA}>\n"
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            "ASK { pizza:PeperoniSausageTopping rdfs:subClassOf* pizza:MeatTopping }"
        )
        self.assertEqual(run_query(bundle().graph, query), [{"ask": True}])

    def test_construct_returns_triple_rows(self):
        query = (
            f"PREFIX app: <{APP}>\n"
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            "CONSTRUCT { ?recipe rdfs:label ?label } WHERE {\n"
            "  ?recipe a app:Recipe ; rdfs:label ?label\n"
            "}"
        )
        rows = run_query(bundle().graph, query)
        self.assertTrue(rows)
        self.assertEqual(set(rows[0]), {"subject", "predicate", "object"})


if __name__ == "__main__":
    unittest.main()
