import json
import unittest

from src.config import FIXTURES_DIR
from src.llm.client import DeepSeekClient, FixtureClient, LLMError, LLMRequest
from src.llm.explainer import explain, invented_ingredients, llm_only_answer
from src.llm.interpreter import interpret, validate_payload
from src.models import CONFIRMED
from src.vocabulary import APP, PIZZA

from tests.support import index, pipeline, vegetarian_requirements

FIXTURES = FIXTURES_DIR / "demos.json"
DEMO_ONE = "I want a vegetarian pizza with cheese."
REQUIRED_KEYS = {
    "exclude_categories",
    "require_categories",
    "excluded_ingredients",
    "required_ingredients",
    "unmapped_terms",
    "clarification_question",
    "target_recipe",
}


class StaticClient:
    name = "static"
    available = True

    def __init__(self, answer: str):
        self.answer = answer

    def complete(self, request: LLMRequest) -> str:
        return self.answer


class FixtureContractTest(unittest.TestCase):
    def test_every_interpreter_fixture_matches_the_schema_and_resolves(self):
        data = json.loads(FIXTURES.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"interpreter", "explainer", "llm_only"})
        for prompt, payload in data["interpreter"].items():
            self.assertTrue(REQUIRED_KEYS <= set(payload), prompt)
            requirements = validate_payload(
                payload, index(), pipeline().recipes()
            )
            if payload["clarification_question"]:
                # The deliberately vague fixture must stay ungrounded.
                self.assertTrue(requirements.needs_clarification, prompt)
            else:
                self.assertFalse(requirements.unmapped_terms, prompt)

    def test_fixture_client_reports_a_missing_key_loudly(self):
        client = FixtureClient.from_file(FIXTURES)
        with self.assertRaises(LLMError):
            client.complete(
                LLMRequest(stage="interpreter", system="", user="no such prompt")
            )

    def test_interpreter_validates_a_known_payload(self):
        client = FixtureClient.from_file(FIXTURES)
        interpretation = interpret(DEMO_ONE, client, index(), pipeline().recipes())
        self.assertIsNone(interpretation.error)
        self.assertEqual(
            set(interpretation.requirements.exclude_categories),
            {str(PIZZA.MeatTopping), str(PIZZA.FishTopping)},
        )
        self.assertEqual(
            interpretation.requirements.require_categories,
            (str(PIZZA.CheeseTopping),),
        )

    def test_interpreter_sends_invented_classes_to_clarification(self):
        payload = {
            "exclude_categories": ["pizza:MeatTopping"],
            "require_categories": [],
            "excluded_ingredients": ["pizza:UnicornTopping"],
            "required_ingredients": [],
            "unmapped_terms": [],
            "clarification_question": None,
            "target_recipe": None,
        }
        client = StaticClient(json.dumps(payload))
        interpretation = interpret("no unicorn", client, index(), [])
        requirements = interpretation.requirements
        self.assertEqual(requirements.excluded_ingredients, ())
        self.assertIn("pizza:UnicornTopping", requirements.unmapped_terms)
        self.assertIsNotNone(requirements.clarification_question)

    def test_unparseable_answer_becomes_a_clarification(self):
        interpretation = interpret("hello", StaticClient("not json"), index(), [])
        self.assertIsNotNone(interpretation.error)
        self.assertIsNotNone(interpretation.requirements.clarification_question)


class ProviderTest(unittest.TestCase):
    def test_deepseek_without_a_key_is_unavailable_and_never_calls_out(self):
        client = DeepSeekClient(api_key="")
        self.assertFalse(client.available)
        with self.assertRaises(LLMError):
            client.complete(LLMRequest(stage="interpreter", system="", user="x"))

    def test_llm_only_answer_uses_the_same_client(self):
        text = llm_only_answer("anything", StaticClient("plain answer"), "anything")
        self.assertEqual(text, "plain answer")

    def test_llm_only_without_provider_is_not_simulated(self):
        text = llm_only_answer("anything", None, "anything")
        self.assertIn("needs a configured provider", text)


class ExplainerGroundingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace = pipeline().ask(DEMO_ONE)
        cls.evaluation = cls.trace.evaluation

    def test_invented_ingredient_is_detected(self):
        found = invented_ingredients(
            "Try the Margherita; it also has anchovies.", self.evaluation, index()
        )
        self.assertIn("anchovies", found)

    def test_class_names_are_not_mistaken_for_ingredients(self):
        found = invented_ingredients(
            "HamTopping is a subclass of MeatTopping.", self.evaluation, index()
        )
        self.assertEqual(found, [])

    def test_ungrounded_answer_is_replaced_by_the_template(self):
        answer = explain(
            self.evaluation,
            vegetarian_requirements(require_categories=(str(PIZZA.CheeseTopping),)),
            StaticClient("Margherita contains anchovies."),
            index(),
            key=DEMO_ONE,
        )
        self.assertIn("Confirmed", answer)
        self.assertIn("replaced by this grounded summary", answer)

    def test_fixture_explanation_is_used_when_grounded(self):
        client = FixtureClient.from_file(FIXTURES)
        answer = explain(
            self.evaluation,
            vegetarian_requirements(require_categories=(str(PIZZA.CheeseTopping),)),
            client,
            index(),
            key=DEMO_ONE,
        )
        self.assertIn("Margherita", answer)
        self.assertNotIn("replaced", answer)

    def test_states_in_the_trace_are_the_evaluation_states(self):
        self.assertTrue(self.evaluation.results)
        self.assertTrue(
            any(result.state == CONFIRMED for result in self.evaluation.results)
        )
        self.assertTrue(
            any(r.recipe.label.startswith("Za'atar") for r in self.evaluation.results)
        )


if __name__ == "__main__":
    unittest.main()
