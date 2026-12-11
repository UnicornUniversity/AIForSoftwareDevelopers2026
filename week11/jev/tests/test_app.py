import tempfile
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

import benchmark
from agents import DeepSeekAgent, DeepSeekClient, JevAgent
from tests.test_agents import deepseek_ok, low_confidence


class DashboardRunTests(unittest.TestCase):
    def test_run_benchmark_renders_the_completed_run(self):
        """Pressing Run benchmark must store and display the finished run
        without any saved-run selector in the sidebar.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def fake_jev(settings):
                return JevAgent(
                    settings,
                    jev_call=low_confidence,
                    deepseek=DeepSeekClient(transport=deepseek_ok),
                )

            def fake_deepseek():
                return DeepSeekAgent(
                    client=DeepSeekClient(transport=deepseek_ok)
                )

            with mock.patch.object(benchmark, "JevAgent", fake_jev):
                with mock.patch.object(
                    benchmark, "DeepSeekAgent", fake_deepseek
                ):
                    with mock.patch.object(benchmark, "RESULTS_DIR", root):
                        at = AppTest.from_file(
                            str(
                                Path(__file__).resolve().parents[1]
                                / "app.py"
                            ),
                            default_timeout=240,
                        )
                        at.run()
                        self.assertFalse(at.exception)

                        # There is no saved-run selector any more.
                        labels = [box.label for box in at.selectbox]
                        self.assertNotIn("Select a saved run", labels)

                        max_steps = next(
                            slider
                            for slider in at.slider
                            if slider.label == "Maximum steps"
                        )
                        max_steps.set_value(50).run()

                        next(
                            button
                            for button in at.button
                            if button.label == "Run benchmark"
                        ).click().run()

            self.assertFalse(at.exception, [str(e) for e in at.exception])
            self.assertIsNotNone(at.session_state["current_run"])
            labels = [button.label for button in at.button]
            self.assertIn("▶ Start", labels)
            self.assertIn("⏭ Step", labels)
            self.assertIn("⏮ Restart", labels)

            deltas = [metric.delta for metric in at.metric]
            self.assertTrue(
                any("steps" in delta and " s" in delta for delta in deltas),
                deltas,
            )
            summary = [
                frame
                for frame in at.dataframe
                if "Wall-clock time (s)" in list(frame.value.columns)
            ]
            self.assertTrue(summary)
            self.assertIn(
                "Steps to target", list(summary[0].value.columns)
            )


if __name__ == "__main__":
    unittest.main()
