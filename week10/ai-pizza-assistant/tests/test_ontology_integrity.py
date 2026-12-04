import hashlib
import unittest

from rdflib import Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from src.config import (
    CATALOG_PATH,
    EXPECTED_BYTES,
    EXPECTED_SHA256,
    EXPECTED_TRIPLES,
    EXTENSION_PATH,
    INFERRED_PATH,
    PIZZA_ONTOLOGY_PATH,
    REPORT_PATH,
)
from src.ontology.loader import (
    class_iris,
    load_bundle,
    parse_catalog,
    parse_extension,
    parse_pizza_ontology,
)
from src.vocabulary import APP, PIZZA, is_pizza_iri

REQUIRED_PIZZA_CLASSES = [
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
    "HamTopping",
    "PeperoniSausageTopping",
    "OliveTopping",
    "MushroomTopping",
    "TomatoTopping",
    "MozzarellaTopping",
    "ParmesanTopping",
    "GorgonzolaTopping",
    "MixedSeafoodTopping",
    "AnchoviesTopping",
]


class OriginalOntologyTest(unittest.TestCase):
    def test_file_is_the_verified_download(self):
        data = PIZZA_ONTOLOGY_PATH.read_bytes()
        self.assertEqual(len(data), EXPECTED_BYTES)
        self.assertEqual(hashlib.sha256(data).hexdigest(), EXPECTED_SHA256)

    def test_triple_count_matches_the_recorded_parse(self):
        self.assertEqual(len(parse_pizza_ontology()), EXPECTED_TRIPLES)

    def test_required_classes_exist(self):
        classes = class_iris(parse_pizza_ontology())
        for name in REQUIRED_PIZZA_CLASSES:
            self.assertIn(str(PIZZA[name]), classes, name)

    def test_vegetarian_pizza_is_defined_by_restriction_not_assertion(self):
        graph = parse_pizza_ontology()
        self.assertTrue(list(graph.objects(PIZZA.VegetarianPizza, OWL.equivalentClass)))
        # No named individual is asserted to be a VegetarianPizza in the source.
        self.assertFalse(
            list(graph.subjects(RDF.type, PIZZA.VegetarianPizza)),
            "the source should not assert VegetarianPizza anywhere",
        )

    def test_object_properties_used_by_the_app_exist(self):
        graph = parse_pizza_ontology()
        for name in ("hasTopping", "hasIngredient", "hasBase", "isToppingOf", "hasSpiciness"):
            self.assertIn((PIZZA[name], RDF.type, OWL.ObjectProperty), graph, name)


class ExtensionTest(unittest.TestCase):
    def test_extension_adds_no_statement_about_an_original_subject(self):
        extension = parse_extension()
        for subject in extension.subjects():
            self.assertFalse(
                isinstance(subject, URIRef) and is_pizza_iri(str(subject)),
                f"extension redefines an original IRI: {subject}",
            )

    def test_extension_documents_its_additions(self):
        extension = parse_extension()
        for cls_name in ("Recipe", "BasilTopping", "UnclassifiedTopping"):
            cls = APP[cls_name]
            self.assertIn((cls, RDF.type, OWL.Class), extension)
            self.assertTrue(
                list(extension.objects(cls, RDFS.comment)),
                f"{cls_name} needs an rdfs:comment saying it is an addition",
            )

    def test_extension_links_into_the_original_hierarchy(self):
        extension = parse_extension()
        self.assertIn((APP.Recipe, RDFS.subClassOf, PIZZA.Pizza), extension)
        self.assertIn((APP.BasilTopping, RDFS.subClassOf, PIZZA.HerbSpiceTopping), extension)
        self.assertIn(
            (APP.UnclassifiedTopping, RDFS.subClassOf, PIZZA.PizzaTopping), extension
        )


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = parse_catalog()
        cls.classes = class_iris(load_bundle().graph)

    def test_every_recipe_has_a_label_and_a_completeness_flag(self):
        recipes = list(self.catalog.subjects(RDF.type, APP.Recipe))
        self.assertGreaterEqual(len(recipes), 8)
        self.assertLessEqual(len(recipes), 12)
        for recipe in recipes:
            self.assertTrue(list(self.catalog.objects(recipe, RDFS.label)), recipe)
            flag = self.catalog.value(recipe, APP.ingredientsComplete)
            self.assertIsInstance(flag, Literal, recipe)
            self.assertIn(flag.toPython(), (True, False), recipe)

    def test_every_topping_class_exists_in_the_loaded_ontology(self):
        for topping in self.catalog.subjects(RDF.type, None):
            if not isinstance(topping, URIRef):
                continue  # blank nodes are the cardinality restrictions
            for cls in self.catalog.objects(topping, RDF.type):
                if isinstance(cls, URIRef) and cls != APP.Recipe:
                    self.assertIn(str(cls), self.classes, f"{topping} {cls}")

    def test_incomplete_recipes_have_no_cardinality_closure(self):
        for recipe in self.catalog.subjects(RDF.type, APP.Recipe):
            complete = self.catalog.value(recipe, APP.ingredientsComplete).toPython()
            restrictions = [
                node
                for node in self.catalog.objects(recipe, RDF.type)
                if node != APP.Recipe
            ]
            if complete:
                self.assertTrue(restrictions, f"{recipe} should be closed")
            else:
                self.assertFalse(restrictions, f"{recipe} must stay open")

    def test_toppings_belong_to_exactly_one_recipe(self):
        # hasTopping is inverse-functional in the source ontology; reusing an
        # individual across recipes makes the whole graph inconsistent.
        seen: dict[str, str] = {}
        for recipe, topping in self.catalog.subject_objects(PIZZA.hasTopping):
            key = str(topping)
            self.assertNotIn(key, seen, f"{key} is a topping of {seen.get(key)} and {recipe}")
            seen[key] = str(recipe)


class GeneratedArtifactsTest(unittest.TestCase):
    def test_report_and_inferred_triples_are_committed_and_parse(self):
        self.assertTrue(REPORT_PATH.exists(), "run scripts/build_inferences.py")
        self.assertTrue(INFERRED_PATH.exists(), "run scripts/build_inferences.py")
        self.assertGreater(len(load_bundle().inferred), 0)


if __name__ == "__main__":
    unittest.main()
