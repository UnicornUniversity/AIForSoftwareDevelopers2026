import unittest

from src.models import CONFIRMED, POSSIBLE, REJECTED

from tests.support import pipeline

DEMOS = [
    "I want a vegetarian pizza with cheese.",
    "I don't want meat, including ham and pepperoni.",
    "I want vegetarian pizza without olives or mushrooms.",
    "Is the House Pizza definitely vegetarian?",
    "Why isn't Pepperoni Pizza vegetarian?",
    "I want pizza without meat, but I don't know what some of the ingredients are.",
]


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline = pipeline()
        cls.traces = {text: cls.pipeline.ask(text) for text in DEMOS}

    def test_every_demo_runs_and_records_a_trace(self):
        for text, trace in self.traces.items():
            self.assertEqual(trace.user_input, text)
            self.assertTrue(trace.explanation, text)

    def test_inspector_sections_are_populated(self):
        trace = self.traces[DEMOS[0]]
        self.assertTrue(trace.interpretation_raw)
        self.assertTrue(trace.mapping_rows)
        self.assertTrue(trace.reasoning_rows)
        self.assertIn("SELECT", trace.sparql)
        self.assertTrue(trace.sparql_rows)

    def test_demo_four_reports_insufficient_information(self):
        trace = self.traces[DEMOS[3]]
        self.assertEqual(len(trace.evaluation.results), 1)
        self.assertEqual(trace.evaluation.results[0].state, POSSIBLE)

    def test_demo_five_explains_the_rejection(self):
        trace = self.traces[DEMOS[4]]
        result = trace.evaluation.results[0]
        self.assertEqual(result.state, REJECTED)
        self.assertIn("MeatTopping", result.violations[0])
        self.assertIn("NonVegetarianPizza", result.inferred_types)

    def test_demo_six_asks_instead_of_inventing(self):
        trace = self.traces[DEMOS[5]]
        self.assertIsNotNone(trace.clarification)
        self.assertEqual(trace.evaluation.results, [])
        self.assertEqual(trace.sparql_rows, [])

    def test_comparison_arm_is_labelled_and_separate(self):
        trace = self.pipeline.ask(DEMOS[0], compare=True)
        self.assertIsNotNone(trace.comparison)
        self.assertIn("llm_only", trace.comparison)
        self.assertNotEqual(trace.comparison["llm_only"], trace.explanation)


if __name__ == "__main__":
    unittest.main()
