import unittest

from src.models import CONFIRMED, POSSIBLE, REJECTED, Requirements
from src.vocabulary import APP, PIZZA

from tests.support import evaluate_query, vegetarian_requirements


def by_label(evaluation) -> dict:
    return {result.recipe.label: result for result in evaluation.results}


class OpenWorldTest(unittest.TestCase):
    def test_incomplete_recipe_is_never_confirmed(self):
        evaluation, _ = evaluate_query(
            vegetarian_requirements(target_recipe=str(APP.recipe_house))
        )
        house = evaluation.results[0]
        self.assertEqual(house.state, POSSIBLE)
        self.assertFalse(house.recipe.ingredients_complete)
        self.assertTrue(any("incomplete" in reason for reason in house.reasons))

    def test_complete_vegetarian_recipe_is_confirmed(self):
        evaluation, _ = evaluate_query(
            vegetarian_requirements(target_recipe=str(APP.recipe_margherita))
        )
        self.assertEqual(evaluation.results[0].state, CONFIRMED)

    def test_known_meat_is_rejected_with_the_hierarchy_path(self):
        evaluation, _ = evaluate_query(
            vegetarian_requirements(target_recipe=str(APP.recipe_pepperoni))
        )
        pepperoni = evaluation.results[0]
        self.assertEqual(pepperoni.state, REJECTED)
        self.assertTrue(pepperoni.violations)
        self.assertIn("PeperoniSausageTopping", pepperoni.violations[0])
        self.assertIn("MeatTopping", pepperoni.violations[0])
        self.assertIn("NonVegetarianPizza", pepperoni.inferred_types)

    def test_unclassified_topping_blocks_confirmation_even_when_complete(self):
        evaluation, _ = evaluate_query(
            vegetarian_requirements(target_recipe=str(APP.recipe_zaatar))
        )
        zaatar = evaluation.results[0]
        self.assertTrue(zaatar.recipe.ingredients_complete)
        self.assertEqual(zaatar.state, POSSIBLE)
        self.assertTrue(any("does not state" in reason for reason in zaatar.reasons))

    def test_incomplete_but_compatible_recipe_is_possible(self):
        evaluation, _ = evaluate_query(
            Requirements(
                require_categories=(str(PIZZA.CheeseTopping),),
                target_recipe=str(APP.recipe_chefs_special),
            )
        )
        self.assertEqual(evaluation.results[0].state, POSSIBLE)

    def test_provably_unmet_requirement_rejects_a_complete_recipe(self):
        evaluation, _ = evaluate_query(
            Requirements(
                require_categories=(str(PIZZA.FruitTopping),),
                target_recipe=str(APP.recipe_margherita),
            )
        )
        margherita = evaluation.results[0]
        self.assertEqual(margherita.state, REJECTED)
        self.assertTrue(
            any(
                "contains no" in item and "Fruit" in item
                for item in margherita.violations
            )
        )

    def test_reasoner_types_are_reported_next_to_application_rules(self):
        evaluation, _ = evaluate_query(
            vegetarian_requirements(target_recipe=str(APP.recipe_margherita))
        )
        margherita = evaluation.results[0]
        self.assertIn("VegetarianPizza", margherita.inferred_types)
        self.assertTrue(any("Recipe" in name for name in margherita.asserted_types))
        self.assertTrue(margherita.toppings)


class DemoSetTest(unittest.TestCase):
    def test_vegetarian_with_cheese_states(self):
        evaluation, _ = evaluate_query(
            vegetarian_requirements(require_categories=(str(PIZZA.CheeseTopping),))
        )
        results = by_label(evaluation)
        self.assertEqual(results["Margherita"].state, CONFIRMED)
        self.assertEqual(results["House Pizza (incomplete list)"].state, POSSIBLE)
        self.assertEqual(results["Za'atar Garden"].state, POSSIBLE)

    def test_vegetarian_set_contains_no_known_meat_recipe(self):
        evaluation, _ = evaluate_query(vegetarian_requirements())
        labels = {result.recipe.label for result in evaluation.results}
        self.assertNotIn("Pepperoni", labels)
        self.assertNotIn("Prosciutto", labels)
        self.assertNotIn("Frutti di Mare", labels)

    def test_no_result_is_marked_confirmed_with_an_incomplete_list(self):
        evaluation, _ = evaluate_query(vegetarian_requirements())
        for result in evaluation.results:
            if not result.recipe.ingredients_complete:
                self.assertEqual(result.state, POSSIBLE)
            if result.state == REJECTED:
                self.assertTrue(result.violations)


if __name__ == "__main__":
    unittest.main()
