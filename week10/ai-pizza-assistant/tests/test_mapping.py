import unittest

from src.llm.interpreter import validate_payload
from src.ontology.loader import class_iris, load_bundle
from src.ontology.mapping import ClassIndex
from src.vocabulary import APP, PIZZA

from tests.support import index


class ResolutionTest(unittest.TestCase):
    def test_prefixed_local_and_label_forms_resolve_to_the_same_class(self):
        for term in ("pizza:MeatTopping", "MeatTopping", "meat topping", "meat"):
            self.assertEqual(index().resolve(term), str(PIZZA.MeatTopping), term)

    def test_plural_ingredient_resolves(self):
        self.assertEqual(index().resolve("olives"), str(PIZZA.OliveTopping))
        self.assertEqual(index().resolve("mushrooms"), str(PIZZA.MushroomTopping))

    def test_extension_class_is_found(self):
        self.assertEqual(index().resolve("basil"), str(APP.BasilTopping))

    def test_invented_and_wrong_namespace_classes_are_refused(self):
        for term in ("pizza:InventedTopping", "pizza:BasilTopping", "app:NotAClass"):
            self.assertIsNone(index().resolve(term), term)

    def test_invalid_iri_is_refused(self):
        self.assertIsNone(index().resolve("http://example.org/nope#HamTopping"))


class HierarchyTest(unittest.TestCase):
    def test_meat_descendants_come_from_the_ontology(self):
        classes = class_iris(load_bundle().graph)
        meat = index().describe("pizza:MeatTopping")
        self.assertIsNotNone(meat)
        self.assertIn(str(PIZZA.HamTopping), classes)
        self.assertIn("HamTopping", meat.descendants)
        self.assertIn("PeperoniSausageTopping", meat.descendants)

    def test_path_shows_the_subclass_chain(self):
        ham = index().describe("pizza:HamTopping")
        self.assertEqual(ham.path[0], "HamTopping")
        self.assertIn("MeatTopping", ham.path)
        self.assertEqual(ham.path[-1], "PizzaTopping")

    def test_recipe_class_is_a_pizza(self):
        recipe = index().describe("app:Recipe")
        self.assertEqual(recipe.kind, "pizza")
        self.assertEqual(recipe.path[-1], "Pizza")


class PayloadValidationTest(unittest.TestCase):
    def test_unknown_identifiers_never_become_requirements(self):
        requirements = validate_payload(
            {
                "exclude_categories": ["pizza:MeatTopping"],
                "require_categories": ["pizza:CheeseTopping"],
                "excluded_ingredients": ["pizza:InventedTopping"],
                "required_ingredients": [],
                "unmapped_terms": ["unicorn cheese"],
                "clarification_question": None,
            },
            index(),
            [],
        )
        self.assertEqual(requirements.exclude_categories, (str(PIZZA.MeatTopping),))
        self.assertEqual(requirements.require_categories, (str(PIZZA.CheeseTopping),))
        self.assertEqual(requirements.excluded_ingredients, ())
        self.assertIn("pizza:InventedTopping", requirements.unmapped_terms)
        self.assertIn("unicorn cheese", requirements.unmapped_terms)
        self.assertTrue(requirements.needs_clarification)
        self.assertIn("could not map", requirements.clarification_question)

    def test_target_recipe_resolves_by_label_or_local_name(self):
        recipes = [(str(APP.recipe_house), "House Pizza (incomplete list)")]
        by_local = validate_payload({"target_recipe": "recipe_house"}, index(), recipes)
        by_label = validate_payload(
            {"target_recipe": "House Pizza (incomplete list)"}, index(), recipes
        )
        self.assertEqual(by_local.target_recipe, str(APP.recipe_house))
        self.assertEqual(by_label.target_recipe, str(APP.recipe_house))

    def test_unknown_target_is_sent_to_clarification(self):
        requirements = validate_payload(
            {"target_recipe": "recipe_does_not_exist"}, index(), []
        )
        self.assertIsNone(requirements.target_recipe)
        self.assertIn("recipe_does_not_exist", requirements.unmapped_terms)

    def test_requirements_round_trip_through_json(self):
        requirements = validate_payload(
            {"exclude_categories": ["pizza:MeatTopping"], "target_recipe": None},
            index(),
            [],
        )
        data = requirements.as_dict()
        self.assertEqual(data["exclude_categories"], [str(PIZZA.MeatTopping)])
        self.assertTrue(all(isinstance(item, str) for item in data["mapping"][0].values()))


if __name__ == "__main__":
    unittest.main()
