import unittest

from src.reasoning.hermit import hermit_available, run_hermit
from src.reasoning.report import load_report
from src.vocabulary import APP, PIZZA


class CommittedReportTest(unittest.TestCase):
    """The app ships the reasoner output, so this runs without Java."""

    @classmethod
    def setUpClass(cls):
        cls.report = load_report()

    def test_report_is_available_and_consistent(self):
        self.assertTrue(self.report.available, self.report.error)
        self.assertTrue(self.report.consistent)
        self.assertIn("HermiT", self.report.reasoner)

    def test_the_two_deliberately_unsatisfiable_classes_are_reported(self):
        names = {iri.rsplit("#", 1)[-1] for iri in self.report.unsatisfiable_classes}
        self.assertEqual(names, {"IceCream", "CheeseyVegetableTopping"})

    def test_complete_vegetarian_recipe_is_inferred(self):
        inferred = self.report.inferred_types[str(APP.recipe_margherita)]
        self.assertIn(str(PIZZA.VegetarianPizza), inferred)
        self.assertNotIn(str(PIZZA.NonVegetarianPizza), inferred)

    def test_meat_recipe_is_inferred_non_vegetarian(self):
        inferred = self.report.inferred_types[str(APP.recipe_pepperoni)]
        self.assertIn(str(PIZZA.NonVegetarianPizza), inferred)
        self.assertNotIn(str(PIZZA.VegetarianPizza), inferred)

    def test_incomplete_and_unclassified_recipes_get_neither_verdict(self):
        for recipe in (APP.recipe_house, APP.recipe_zaatar):
            inferred = self.report.inferred_types[str(recipe)]
            self.assertNotIn(str(PIZZA.VegetarianPizza), inferred)
            self.assertNotIn(str(PIZZA.NonVegetarianPizza), inferred)


@unittest.skipUnless(hermit_available(), "owlready2 and Java are required")
class LiveHermiTTest(unittest.TestCase):
    def test_live_run_matches_the_committed_report(self):
        report = run_hermit()
        self.assertTrue(report.available, report.error)
        self.assertTrue(report.consistent)
        self.assertEqual(
            {iri.rsplit("#", 1)[-1] for iri in report.unsatisfiable_classes},
            {"IceCream", "CheeseyVegetableTopping"},
        )
        self.assertIn(
            str(PIZZA.VegetarianPizza),
            report.inferred_types[str(APP.recipe_margherita)],
        )
        self.assertIn(
            str(PIZZA.NonVegetarianPizza),
            report.inferred_types[str(APP.recipe_pepperoni)],
        )


if __name__ == "__main__":
    unittest.main()
