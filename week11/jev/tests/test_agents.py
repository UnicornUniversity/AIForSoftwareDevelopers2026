import json
import os
import unittest
from unittest import mock

try:
    import typesafe_sdk
except ImportError:  # the SDK is optional for the purely offline tests
    typesafe_sdk = None

from agents import (
    AStarAgent,
    AgentMemory,
    Decision,
    DeepSeekAgent,
    DeepSeekClient,
    DeepSeekError,
    JEV_CRITERIA,
    JevAgent,
    astar_actions,
    build_observation_payload,
)
from benchmark import run_agent
from config import ACTIONS, Settings
from maze import MazeEnvironment, Observation, generate_maze


def observation(condition="fully_observable", seed=42):
    spec = generate_maze(15, 15, seed=seed)
    env = MazeEnvironment(spec)
    obs = env.observe(condition, 2)
    obs.max_steps = 300
    return spec, obs


def apply_and_record(
    env,
    memory,
    action,
    source="test",
    condition="fully_observable",
    radius=2,
):
    """Mimic the runner: observe, record the decision, then record the result."""
    observation = env.observe(condition, radius)
    observation.max_steps = 300
    memory.update_observation(observation)
    origin = env.position
    result = env.apply_action(action)
    memory.record_result(
        Decision(action=action, source=source),
        result,
        origin,
    )
    return result


def high_confidence(_payload):
    return {
        "choice": "TURN_RIGHT",
        "confidence": 0.91,
        "probabilities": {"TURN_RIGHT": 0.91, "TURN_LEFT": 0.09},
        "model": "jev-1.14.0",
        "usage": {"input_tokens": 120, "output_tokens": 4},
    }


def low_confidence(_payload):
    return {
        "choice": "TURN_LEFT",
        "confidence": 0.35,
        "probabilities": {"TURN_LEFT": 0.35, "MOVE_FORWARD": 0.34, "TURN_RIGHT": 0.31},
        "model": "jev-1.14.0",
        "usage": {"input_tokens": 120, "output_tokens": 4},
    }


def deepseek_ok(_url, _headers, body, _timeout):
    assert body["model"] == "deepseek-flash"
    assert body["response_format"] == {"type": "json_object"}
    assert "JSON" in body["messages"][0]["content"]
    payload = json.loads(body["messages"][1]["content"])
    legal = payload.get("legal_actions") or list(ACTIONS)
    if "TURN_RIGHT" in legal:
        action = "TURN_RIGHT"
    elif "MOVE_FORWARD" in legal:
        action = "MOVE_FORWARD"
    elif "MOVE_BACKWARD" in legal:
        action = "MOVE_BACKWARD"
    else:
        action = legal[0]
    return {
        "model": "deepseek-flash",
        "usage": {"prompt_tokens": 210, "completion_tokens": 12},
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps(
                        {
                            "action": action,
                            "reason": "Choose a legal anti-stall action.",
                        }
                    )
                },
            }
        ],
    }


def deepseek_invalid(_url, _headers, _body, _timeout):
    return {
        "model": "deepseek-flash",
        "choices": [{"message": {"content": '{"action": "FLY"}'}}],
    }


class PayloadTests(unittest.TestCase):
    def test_canonical_action_order(self):
        self.assertEqual(
            list(ACTIONS),
            ["MOVE_FORWARD", "MOVE_BACKWARD", "TURN_LEFT", "TURN_RIGHT", "STOP"],
        )
        self.assertEqual(list(JEV_CRITERIA), list(ACTIONS))

    def test_payload_shape(self):
        _spec, obs = observation()
        memory = AgentMemory()
        memory.update_observation(obs)
        payload = build_observation_payload(obs, memory)
        self.assertEqual(payload["blocked_moves"], ["MOVE_FORWARD", "MOVE_BACKWARD"])
        self.assertEqual(
            payload["legal_actions"], ["TURN_LEFT", "TURN_RIGHT", "STOP"]
        )
        self.assertEqual(len(payload["maze"]["map"]), 15)
        self.assertEqual(len(payload["maze"]["map_columns"]), 15)
        self.assertEqual(len(payload["maze"]["map_rows_numbered"]), 15)
        self.assertEqual(payload["maze"]["target"], [13, 13])
        self.assertEqual(payload["step"], 1)
        self.assertEqual(payload["steps_remaining"], 300)
        # At (1,1) facing NORTH: left/west and right/east are the start's sides.
        self.assertEqual(
            payload["local_view"],
            {
                "ahead": "wall",
                "behind": "wall",
                "left": "wall",
                "right": "open",
            },
        )
        self.assertEqual(payload["recent_history"], [])
        self.assertIsNone(payload["previous_cell"])
        self.assertIsNone(payload["stuck_warning"])
        self.assertEqual(payload["excluded_actions"], [])
        self.assertEqual(len(payload["navigation_rules"]), 7)
        self.assertEqual(payload["memory"]["visited_count"], 1)
        self.assertEqual(payload["memory"]["current_cell_attempts"], {})
        self.assertFalse(payload["memory"]["current_cell_is_dead_end"])
        self.assertEqual(
            payload["memory"]["known_wall_count"]
            + payload["memory"]["known_free_count"],
            225,
        )
        self.assertIsNone(payload["memory_warning"])
        self.assertIn("o = visited open", payload["maze"]["legend"])

    def test_stuck_warning_and_relative_view(self):
        spec = generate_maze(15, 15, seed=42)
        env = MazeEnvironment(spec)
        memory = AgentMemory()
        for _ in range(3):
            apply_and_record(env, memory, "TURN_RIGHT")  # end facing WEST
        obs = env.observe("fully_observable", 2)
        obs.max_steps = 300
        memory.update_observation(obs)

        payload = build_observation_payload(obs, memory)
        self.assertIsNotNone(payload["stuck_warning"])
        self.assertIn("changes your position", payload["stuck_warning"])
        self.assertEqual(len(payload["recent_history"]), 3)
        self.assertTrue(
            all(item["action"] == "TURN_RIGHT" for item in payload["recent_history"])
        )
        # Facing WEST: behind is east/open; ahead, left and right are walls.
        self.assertEqual(
            payload["local_view"],
            {
                "ahead": "wall",
                "behind": "open",
                "left": "wall",
                "right": "wall",
            },
        )
        self.assertEqual(payload["blocked_moves"], ["MOVE_FORWARD"])
        self.assertIn("MOVE_BACKWARD", payload["legal_actions"])
        self.assertNotIn("TURN_LEFT", payload["legal_actions"])
        self.assertNotIn("TURN_RIGHT", payload["legal_actions"])
        self.assertIn("TURN_LEFT", payload["excluded_actions"])
        self.assertIn("TURN_RIGHT", payload["excluded_actions"])
        self.assertIsNone(payload["previous_cell"])  # only turns so far

    def test_previous_cell_and_ping_pong_warning(self):
        # Seed 7: the start is a one-cell-wide vertical corridor.  The agent must
        # move backward (south) and then continue south, not return north.
        spec = generate_maze(15, 15, seed=7)
        env = MazeEnvironment(spec)
        memory = AgentMemory()
        apply_and_record(env, memory, "MOVE_BACKWARD")
        obs = env.observe("fully_observable", 2)
        obs.max_steps = 300
        memory.update_observation(obs)

        payload = build_observation_payload(obs, memory)
        self.assertEqual(payload["previous_cell"], [1, 1])
        self.assertEqual(payload["local_view"]["ahead"], "open")
        self.assertEqual(payload["local_view"]["behind"], "open")
        self.assertIsNone(payload["stuck_warning"])
        # Both moves are open; the move back toward previous_cell is excluded.
        self.assertNotIn("MOVE_FORWARD", payload["legal_actions"])
        self.assertIn("MOVE_FORWARD", payload["excluded_actions"])
        self.assertIn("MOVE_BACKWARD", payload["legal_actions"])

        apply_and_record(env, memory, "MOVE_FORWARD")  # undo: return to start
        obs = env.observe("fully_observable", 2)
        obs.max_steps = 300
        memory.update_observation(obs)
        payload = build_observation_payload(obs, memory)
        self.assertEqual(payload["previous_cell"], [2, 1])
        self.assertIsNotNone(payload["stuck_warning"])
        self.assertIn("immediately returned", payload["stuck_warning"])

    def test_backtrack_move_excluded_when_a_side_turn_is_open(self):
        # Seed 7: start -> (2,1) -> (3,1), facing NORTH.  Forward is the way
        # back; the cell behind is a wall, but the right/east side is open.
        # The move back must be excluded so the agent turns toward the side.
        spec = generate_maze(15, 15, seed=7)
        env = MazeEnvironment(spec)
        memory = AgentMemory()
        apply_and_record(env, memory, "MOVE_BACKWARD")
        apply_and_record(env, memory, "MOVE_BACKWARD")
        obs = env.observe("fully_observable", 2)
        obs.max_steps = 300
        memory.update_observation(obs)

        payload = build_observation_payload(obs, memory)
        self.assertEqual(obs.position, (3, 1))
        self.assertEqual(payload["previous_cell"], [2, 1])
        self.assertEqual(
            payload["local_view"],
            {
                "ahead": "open",
                "behind": "wall",
                "left": "wall",
                "right": "open",
            },
        )
        self.assertNotIn("MOVE_FORWARD", payload["legal_actions"])
        self.assertIn("MOVE_FORWARD", payload["excluded_actions"])
        self.assertIn("TURN_RIGHT", payload["legal_actions"])


class MemoryTests(unittest.TestCase):
    def test_memory_tracks_visited_known_actions_and_dead_ends(self):
        spec = generate_maze(15, 15, seed=42)
        env = MazeEnvironment(spec)
        memory = AgentMemory()
        apply_and_record(env, memory, "TURN_RIGHT")
        apply_and_record(env, memory, "MOVE_FORWARD")

        self.assertIn((1, 1), memory.visited)
        self.assertIn((1, 2), memory.visited)
        self.assertIn((1, 1), memory.known)
        self.assertIn((0, 1), memory.known)  # a wall
        self.assertEqual(len(memory.actions), 2)
        self.assertEqual(memory.actions[0]["origin"], [1, 1])
        self.assertEqual(memory.actions[0]["action"], "TURN_RIGHT")
        self.assertEqual(memory.actions[1]["position"], [1, 2])
        self.assertTrue(memory.actions[1]["moved"])
        self.assertEqual(memory.attempted[(1, 1)]["EAST"], "moved")
        self.assertIn((1, 1), memory.dead_ends)

        snapshot = memory.snapshot(current=env.position)
        self.assertIn("visited_cells", snapshot)
        self.assertIn("known_walls", snapshot)
        self.assertIn("known_free", snapshot)
        self.assertIn("attempted_directions", snapshot)
        self.assertIn("dead_ends", snapshot)
        self.assertIn("revisits", snapshot)
        json.dumps(snapshot)  # must be persistable

    def test_memory_records_blocked_direction_and_revisit(self):
        spec = generate_maze(15, 15, seed=42)
        env = MazeEnvironment(spec)
        memory = AgentMemory()
        apply_and_record(env, memory, "MOVE_FORWARD")  # wall to the north
        self.assertEqual(memory.attempted[(1, 1)]["NORTH"], "wall")
        self.assertFalse(memory.actions[0]["moved"])
        self.assertEqual(memory.revisits, [])

        apply_and_record(env, memory, "TURN_RIGHT")
        apply_and_record(env, memory, "MOVE_FORWARD")  # (1,2)
        apply_and_record(env, memory, "TURN_LEFT")
        apply_and_record(env, memory, "TURN_LEFT")  # face WEST
        apply_and_record(env, memory, "MOVE_FORWARD")  # return to (1,1)
        self.assertEqual(len(memory.revisits), 1)
        self.assertEqual(memory.revisits[0]["to"], [1, 1])

    def test_prompt_summary_is_compact_and_only_observed(self):
        spec = generate_maze(15, 15, seed=7)
        env = MazeEnvironment(spec)
        memory = AgentMemory()
        apply_and_record(
            env,
            memory,
            "MOVE_BACKWARD",
            condition="partially_observable",
            radius=2,
        )
        final_obs = env.observe("partially_observable", 2)
        final_obs.max_steps = 300
        memory.update_observation(final_obs)
        summary = memory.prompt_summary(env.position)
        self.assertEqual(summary["visited_count"], len(memory.visited))
        self.assertEqual(
            summary["known_wall_count"] + summary["known_free_count"],
            len(memory.known),
        )
        self.assertLessEqual(len(summary["dead_ends"]), 10)
        self.assertTrue(
            all(tuple(cell) in memory.visited for cell in summary["dead_ends"])
        )
        json.dumps(summary)

    def test_partial_run_memory_contains_only_observed_cells(self):
        spec = generate_maze(15, 15, seed=7)
        settings = Settings(
            condition="partially_observable", seed=7, max_steps=400
        )
        result = run_agent("astar", AStarAgent(), spec, settings)
        memory = result["memory"]
        observed = {
            (row, col) for row, col, _status in result["observed_map_final"]
        }
        known = {
            tuple(cell) for cell in memory["known_walls"]
        } | {
            tuple(cell) for cell in memory["known_free"]
        }
        self.assertEqual(known, observed)
        visited = {tuple(cell) for cell in memory["visited_cells"]}
        self.assertTrue(visited <= known)
        self.assertTrue(
            {tuple(cell) for cell in memory["dead_ends"]} <= visited
        )
        json.dumps(memory)

    def test_two_memories_are_independent(self):
        spec = generate_maze(15, 15, seed=42)
        first_env = MazeEnvironment(spec)
        second_env = MazeEnvironment(spec)
        first = AgentMemory()
        second = AgentMemory()
        apply_and_record(first_env, first, "TURN_LEFT")  # stays at the start
        apply_and_record(second_env, second, "TURN_RIGHT")
        apply_and_record(second_env, second, "MOVE_FORWARD")  # visits (1,2)
        self.assertNotEqual(first.visited, second.visited)
        first.visited.add((9, 9))
        self.assertNotIn((9, 9), second.visited)


class JevHybridTests(unittest.TestCase):
    def test_high_confidence_is_accepted_without_escalation(self):
        _spec, obs = observation()
        agent = JevAgent(Settings(), jev_call=high_confidence)
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "jev")
        self.assertEqual(decision.action, "TURN_RIGHT")
        self.assertIsNone(decision.escalation)
        self.assertEqual(agent.api_calls, {"jev": 1, "deepseek": 0})
        self.assertEqual(len(agent.latencies["jev"]), 1)
        self.assertEqual(agent.latencies["deepseek"], [])
        self.assertEqual(agent.models["jev"], "jev-1.14.0")
        self.assertEqual(agent.usage["jev_input_tokens"], 120)

    def test_illegal_jev_action_escalates_even_with_high_confidence(self):
        _spec, obs = observation()

        def blocked_high(_payload):
            return {
                "choice": "MOVE_FORWARD",  # wall at the start
                "confidence": 0.95,
                "probabilities": {"MOVE_FORWARD": 0.95, "TURN_RIGHT": 0.05},
                "model": "jev-1.14.0",
                "usage": {"input_tokens": 100, "output_tokens": 3},
            }

        agent = JevAgent(
            Settings(),
            jev_call=blocked_high,
            deepseek=DeepSeekClient(transport=deepseek_ok),
        )
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "deepseek")
        self.assertEqual(decision.action, "TURN_RIGHT")
        self.assertIn("not legal here", decision.escalation["reason"])
        self.assertFalse(decision.escalation["jev_action_legal"])
        self.assertEqual(decision.escalation["outcome"], "deepseek_action_used")

    def test_low_confidence_escalates_to_deepseek(self):
        _spec, obs = observation()
        agent = JevAgent(
            Settings(),
            jev_call=low_confidence,
            deepseek=DeepSeekClient(transport=deepseek_ok),
        )
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "deepseek")
        self.assertEqual(decision.action, "TURN_RIGHT")
        self.assertIsNotNone(decision.escalation)
        self.assertIn("below the threshold 0.60", decision.escalation["reason"])
        self.assertEqual(decision.escalation["outcome"], "deepseek_action_used")
        self.assertEqual(agent.api_calls, {"jev": 1, "deepseek": 1})
        self.assertEqual(len(agent.latencies["jev"]), 1)
        self.assertEqual(len(agent.latencies["deepseek"]), 1)
        self.assertEqual(agent.models["deepseek"], "deepseek-flash")

    def test_threshold_is_configurable(self):
        _spec, obs = observation()
        agent = JevAgent(
            Settings(jev_confidence_threshold=0.30),
            jev_call=low_confidence,
        )
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "jev")
        self.assertIsNone(decision.escalation)

    def test_jev_failure_escalates(self):
        _spec, obs = observation()

        def broken(_payload):
            raise RuntimeError("service unavailable")

        agent = JevAgent(
            Settings(),
            jev_call=broken,
            deepseek=DeepSeekClient(transport=deepseek_ok),
        )
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "deepseek")
        self.assertIn("Jev call failed", decision.escalation["reason"])
        self.assertIn("service unavailable", decision.escalation["detail"])

    def test_deepseek_failure_falls_back_to_jev(self):
        _spec, obs = observation()
        agent = JevAgent(
            Settings(),
            jev_call=low_confidence,
            deepseek=DeepSeekClient(transport=deepseek_invalid),
        )
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "jev")
        self.assertEqual(decision.action, "TURN_LEFT")
        self.assertEqual(
            decision.escalation["outcome"], "deepseek_failed_fallback_to_jev"
        )


@unittest.skipUnless(typesafe_sdk is not None, "typesafe-sdk is not installed")
class TypeSafeSdkIntegrationTests(unittest.TestCase):
    def test_jev_uses_official_sdk_contract(self):
        _spec, obs = observation()

        class FakeAnswer:
            choice = "TURN_RIGHT"
            confidence = 0.88
            probabilities = {"TURN_RIGHT": 0.88, "TURN_LEFT": 0.12}

        class FakeUsage:
            input_tokens = 321
            output_tokens = 7

        class FakeResponse:
            model = "jev-1.14.0"
            usage = FakeUsage()
            choices = {"action": FakeAnswer()}

        class FakeClient:
            last = None

            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.closed = False
                FakeClient.last = self

            def system_one(self, state, questions, model):
                self.state = state
                self.question = questions["action"]
                self.requested_model = model
                return FakeResponse()

            def close(self):
                self.closed = True

        with mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": "test-key"}):
            with mock.patch.object(typesafe_sdk, "TypeSafeClient", FakeClient):
                agent = JevAgent(Settings())
                decision = agent.decide(obs)
                agent.close()

        client = FakeClient.last
        self.assertIsNotNone(client)
        self.assertEqual(client.kwargs["model"], "jev-1.14.0")
        self.assertEqual(client.kwargs["base_url"], "https://api.typesafe.ai")
        self.assertEqual(client.kwargs["retry"].max_retries, 0)
        self.assertEqual(client.requested_model, "jev-1.14.0")
        self.assertEqual(list(client.question.criteria), list(ACTIONS))
        self.assertEqual(client.question.type, "choice")
        self.assertIn("maze", client.state)
        self.assertEqual(
            client.state["legal_actions"], ["TURN_LEFT", "TURN_RIGHT", "STOP"]
        )
        self.assertEqual(decision.source, "jev")
        self.assertEqual(decision.action, "TURN_RIGHT")
        self.assertEqual(agent.models["jev"], "jev-1.14.0")
        self.assertEqual(agent.usage["jev_input_tokens"], 321)
        self.assertTrue(client.closed)


class DeepSeekTests(unittest.TestCase):
    def test_valid_response_is_parsed_and_normalized(self):
        result = DeepSeekClient(transport=deepseek_ok).decide(
            {"legal_actions": list(ACTIONS)}
        )
        self.assertEqual(result["action"], "TURN_RIGHT")
        self.assertEqual(result["model"], "deepseek-flash")
        self.assertIn("legal", result["reason"])

    def test_invalid_action_is_rejected(self):
        with self.assertRaises(DeepSeekError):
            DeepSeekClient(transport=deepseek_invalid).decide(
                {"legal_actions": list(ACTIONS)}
            )

    def test_blocked_move_is_rejected_when_not_legal(self):
        def blocked(_url, _headers, _body, _timeout):
            return {
                "model": "deepseek-flash",
                "choices": [
                    {"message": {"content": '{"action": "MOVE_FORWARD"}'}}
                ],
            }

        with self.assertRaises(DeepSeekError):
            DeepSeekClient(transport=blocked).decide(
                {"legal_actions": ["TURN_LEFT", "STOP"]}
            )

    def test_empty_content_is_rejected(self):
        def empty(_url, _headers, _body, _timeout):
            return {
                "model": "deepseek-flash",
                "choices": [
                    {"finish_reason": "stop", "message": {"content": "   "}}
                ],
            }

        with self.assertRaises(DeepSeekError):
            DeepSeekClient(transport=empty).decide({"legal_actions": list(ACTIONS)})

    def test_non_json_content_is_rejected(self):
        def not_json(_url, _headers, _body, _timeout):
            return {
                "model": "deepseek-flash",
                "choices": [{"message": {"content": "move forward"}}],
            }

        with self.assertRaises(DeepSeekError):
            DeepSeekClient(transport=not_json).decide(
                {"legal_actions": list(ACTIONS)}
            )

    def test_deepseek_agent_uses_its_own_memory(self):
        spec, obs = observation()
        agent = DeepSeekAgent(client=DeepSeekClient(transport=deepseek_ok))
        decision = agent.decide(obs)
        self.assertEqual(decision.source, "deepseek")
        self.assertEqual(decision.action, "TURN_RIGHT")
        self.assertEqual(agent.memory.size, len(obs.visible))
        self.assertEqual(len(agent.latencies["deepseek"]), 1)


class AStarTests(unittest.TestCase):
    def test_astar_never_plans_through_unknown_cells(self):
        known = {(1, 1): "open", (1, 2): "open"}  # (1, 3) is unknown
        plan = astar_actions(
            known,
            width=5,
            height=5,
            start=(1, 1),
            facing="EAST",
            goals={(1, 4)},
        )
        self.assertIsNone(plan)

    def test_astar_explores_when_target_is_visible_but_disconnected(self):
        obs = Observation(
            condition="partially_observable",
            width=5,
            height=5,
            position=(1, 1),
            facing="NORTH",
            target=(1, 4),
            start=(1, 1),
            step=0,
            max_steps=100,
            visible={
                (1, 1): "open",
                (1, 2): "open",
                (1, 4): "open",
                (0, 1): "wall",
                (2, 1): "wall",
                (1, 0): "wall",
            },
            front_open=False,
            back_open=False,
        )
        decision = AStarAgent().decide(obs)
        self.assertEqual(decision.source, "astar")
        self.assertNotEqual(decision.action, "STOP")
        self.assertIn("frontier", decision.reason)

    def test_astar_solves_fully_observable_maze(self):
        spec = generate_maze(15, 15, 42)
        result = run_agent("astar", AStarAgent(), spec, Settings())
        self.assertEqual(result["status"], "success")
        self.assertGreater(result["steps"], 0)
        self.assertEqual(result["final_position"], list(spec.target))
        json.dumps(result)  # must be persistable

    def test_astar_solves_partially_observable_maze(self):
        spec = generate_maze(15, 15, 7)
        result = run_agent(
            "astar",
            AStarAgent(),
            spec,
            Settings(condition="partially_observable", seed=7, max_steps=400),
        )
        self.assertEqual(result["status"], "success")
        self.assertGreater(result["steps"], 35)  # exploration costs extra steps

    def test_astar_reports_live_steps(self):
        spec = generate_maze(15, 15, 42)
        snapshots = []

        def on_step(key, actions, path, status, step):
            snapshots.append(
                (key, status, step, len(actions), len(path))
            )

        result = run_agent(
            "astar",
            AStarAgent(),
            spec,
            Settings(),
            on_step=on_step,
        )
        self.assertEqual(result["status"], "success")
        self.assertTrue(snapshots)
        self.assertEqual(snapshots[-1][0], "astar")
        self.assertEqual(snapshots[-1][1], "success")
        self.assertEqual(snapshots[-1][2], result["steps"])
        self.assertEqual(snapshots[-1][3], result["steps"])
        self.assertEqual(snapshots[-1][4], result["steps"] + 1)

    def test_astar_replans_in_dynamic_maze(self):
        spec = generate_maze(
            15,
            15,
            3,
            dynamic=True,
            dynamic_change_interval=10,
            max_steps=500,
        )
        result = run_agent(
            "astar",
            AStarAgent(),
            spec,
            Settings(
                condition="dynamic",
                seed=3,
                max_steps=500,
                dynamic_change_interval=10,
            ),
        )
        self.assertEqual(result["status"], "success")
        self.assertGreater(len(result["events_applied"]), 0)


if __name__ == "__main__":
    unittest.main()
