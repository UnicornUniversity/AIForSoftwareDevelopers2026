import unittest

from src.sparql.guardrails import run_query, validate_query
from src.sparql.presets import BY_KEY, PRESETS

from tests.support import bundle


def rows_for(key: str):
    return run_query(bundle().graph, BY_KEY[key].query)


class PresetTest(unittest.TestCase):
    def test_presets_are_documented_and_keyed_uniquely(self):
        keys = [preset.key for preset in PRESETS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(BY_KEY), set(keys))
        for preset in PRESETS:
            with self.subTest(preset=preset.key):
                self.assertTrue(preset.title)
                self.assertTrue(preset.question)
                self.assertTrue(preset.expected)
                self.assertIn("PREFIX pizza:", preset.query)

    def test_every_preset_passes_the_read_only_guardrail(self):
        for preset in PRESETS:
            with self.subTest(preset=preset.key):
                validate_query(preset.query)

    def test_every_preset_returns_rows(self):
        for preset in PRESETS:
            with self.subTest(preset=preset.key):
                self.assertTrue(rows_for(preset.key))

    def test_hierarchy_preset_finds_all_five_meat_toppings(self):
        labels = {str(row["label"]) for row in rows_for("meat-toppings")}
        self.assertEqual(
            labels,
            {
                "ChickenTopping",
                "HamTopping",
                "HotSpicedBeefTopping",
                "ParmaHamTopping",
                "PeperoniSausageTopping",
            },
        )

    def test_inference_and_rejection_presets_agree_with_the_evaluator(self):
        vegetarian = {str(row["label"]) for row in rows_for("inferred-vegetarian")}
        self.assertEqual(len(vegetarian), 6)
        self.assertIn("Margherita", vegetarian)
        self.assertNotIn("House Pizza (incomplete list)", vegetarian)

        chain = rows_for("pepperoni-chain")
        self.assertEqual(len(chain), 1)
        self.assertEqual(str(chain[0]["classLabel"]), "PeperoniSausageTopping")
        self.assertEqual(str(chain[0]["parentLabel"]), "MeatTopping")

        self.assertEqual(rows_for("ask-meat"), [{"ask": True}])

    def test_completeness_presets_match_the_catalog(self):
        catalog = rows_for("catalog")
        self.assertEqual(len(catalog), 12)
        counts = {
            str(row["label"]): str(row["toppings"]) for row in catalog
        }
        self.assertEqual(counts["House Pizza (incomplete list)"], "2")

        incomplete = {str(row["label"]) for row in rows_for("incomplete-recipes")}
        self.assertEqual(
            incomplete,
            {"Chef's Special (incomplete list)", "House Pizza (incomplete list)"},
        )


if __name__ == "__main__":
    unittest.main()
