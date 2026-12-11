import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import benchmark
from agents import DeepSeekAgent, DeepSeekClient, JevAgent
from config import Settings
from tests.test_agents import deepseek_ok, low_confidence


class BenchmarkIntegrationTests(unittest.TestCase):
    def test_full_run_saves_json_and_keeps_agents_independent(self):
        def fake_jev(settings):
            return JevAgent(
                settings,
                jev_call=low_confidence,
                deepseek=DeepSeekClient(transport=deepseek_ok),
            )

        def fake_deepseek():
            return DeepSeekAgent(client=DeepSeekClient(transport=deepseek_ok))

        live_snapshots = []
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(benchmark, "JevAgent", fake_jev):
                with mock.patch.object(benchmark, "DeepSeekAgent", fake_deepseek):
                    with mock.patch.object(benchmark, "RESULTS_DIR", Path(tmp)):
                        payload = benchmark.run_benchmark(
                            Settings(max_steps=100, seed=42),
                            on_live=lambda live_run, step, max_steps: (
                                live_snapshots.append(
                                    (live_run, step, max_steps)
                                )
                            ),
                        )

            self.assertEqual(payload["condition"], "fully_observable")
            self.assertEqual(set(payload["agents"]), {"jev", "deepseek", "astar"})
            self.assertEqual(payload["agents"]["astar"]["status"], "success")

            jev = payload["agents"]["jev"]
            self.assertGreater(jev["steps"], 0)
            self.assertGreater(len(jev["escalations"]), 0)
            self.assertEqual(jev["api_calls"]["jev"], jev["steps"])
            self.assertEqual(jev["api_calls"]["deepseek"], len(jev["escalations"]))
            self.assertTrue(
                all(a["source"] == "deepseek" for a in jev["actions"])
            )
            self.assertEqual(jev["models"]["jev"], "jev-1.14.0")
            self.assertEqual(jev["models"]["deepseek"], "deepseek-flash")
            self.assertEqual(
                jev["latency"]["jev"]["calls"], jev["api_calls"]["jev"]
            )
            self.assertEqual(
                jev["latency"]["deepseek"]["calls"],
                jev["api_calls"]["deepseek"],
            )
            self.assertEqual(
                len(jev["latency"]["jev"]["samples_seconds"]),
                jev["api_calls"]["jev"],
            )

            deepseek = payload["agents"]["deepseek"]
            self.assertGreater(deepseek["steps"], 0)
            self.assertTrue(
                all(a["source"] == "deepseek" for a in deepseek["actions"])
            )
            self.assertEqual(deepseek["models"]["deepseek"], "deepseek-flash")
            self.assertEqual(
                deepseek["latency"]["deepseek"]["calls"],
                deepseek["api_calls"]["deepseek"],
            )
            self.assertEqual(payload["agents"]["astar"]["latency"], {})

            saved = Path(payload["result_file"])
            self.assertTrue(saved.exists())
            data = json.loads(saved.read_text(encoding="utf-8"))
            self.assertEqual(data["run_id"], payload["run_id"])
            self.assertEqual(data["settings"]["max_steps"], 100)
            self.assertIn("events", data["maze"])

            # The agents were constructed from the same spec but kept separate
            # decision records and independent memories.
            self.assertTrue(
                all(a["escalation"] is None for a in deepseek["actions"])
            )
            self.assertEqual(data["agents"]["astar"]["status"], "success")
            self.assertIn("latency", data["agents"]["jev"])

            self.assertTrue(live_snapshots)
            first_live, first_step, first_max = live_snapshots[0]
            self.assertEqual(first_step, 0)
            self.assertEqual(first_max, 100)
            self.assertEqual(first_live["live_label"], "starting")
            self.assertTrue(
                all(
                    agent["status"] == "waiting"
                    for agent in first_live["agents"].values()
                )
            )
            self.assertTrue(
                any(
                    any(
                        agent["status"] == "running"
                        for agent in live_run["agents"].values()
                    )
                    for live_run, _step, _max in live_snapshots
                )
            )
            self.assertTrue(
                any(
                    live_run["agents"]["astar"]["status"] == "success"
                    for live_run, _step, _max in live_snapshots
                )
            )

    def test_latency_summary(self):
        summary = benchmark.latency_summary([0.1, 0.3, 0.2])
        self.assertEqual(summary["calls"], 3)
        self.assertAlmostEqual(summary["avg_seconds"], 0.2)
        self.assertAlmostEqual(summary["median_seconds"], 0.2)
        self.assertAlmostEqual(summary["min_seconds"], 0.1)
        self.assertAlmostEqual(summary["max_seconds"], 0.3)
        self.assertEqual(summary["samples_seconds"], [0.1, 0.3, 0.2])
        self.assertEqual(benchmark.latency_summary([]), {"calls": 0})

    def test_load_runs_reads_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = {"run_id": "first", "created_at": "1"}
            second = {"run_id": "second", "created_at": "2"}
            (root / "a.json").write_text(json.dumps(first), encoding="utf-8")
            (root / "b.json").write_text(json.dumps(second), encoding="utf-8")
            (root / "broken.json").write_text("{not json", encoding="utf-8")
            os.utime(root / "a.json", (1_000_000, 1_000_000))
            os.utime(root / "b.json", (2_000_000, 2_000_000))
            with mock.patch.object(benchmark, "RESULTS_DIR", root):
                runs = benchmark.load_runs()
            self.assertEqual([run["run_id"] for run in runs][:2], ["second", "first"])
            self.assertTrue(all("_path" in run for run in runs))


if __name__ == "__main__":
    unittest.main()
