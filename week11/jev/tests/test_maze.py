import unittest
from collections import deque

from config import Settings
from maze import MazeEnvironment, generate_maze


def reachable(walls, width, height, start, target):
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        if (r, c) == target:
            return True
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            cell = (r + dr, c + dc)
            if (
                0 <= cell[0] < height
                and 0 <= cell[1] < width
                and cell not in walls
                and cell not in seen
            ):
                seen.add(cell)
                queue.append(cell)
    return False


class MazeGenerationTests(unittest.TestCase):
    def test_generated_maze_is_reachable_and_bordered(self):
        spec = generate_maze(15, 15, seed=42)
        self.assertEqual(spec.start, (1, 1))
        self.assertEqual(spec.target, (13, 13))
        self.assertTrue(reachable(spec.walls, 15, 15, spec.start, spec.target))
        for c in range(15):
            self.assertIn((0, c), spec.walls)
            self.assertIn((14, c), spec.walls)
        for r in range(15):
            self.assertIn((r, 0), spec.walls)
            self.assertIn((r, 14), spec.walls)

    def test_same_seed_produces_identical_maze(self):
        first = generate_maze(15, 15, seed=7)
        second = generate_maze(15, 15, seed=7)
        self.assertEqual(first.walls, second.walls)
        self.assertEqual(first.events, second.events)

    def test_different_seed_produces_different_maze(self):
        first = generate_maze(15, 15, seed=7)
        second = generate_maze(15, 15, seed=8)
        self.assertNotEqual(first.walls, second.walls)

    def test_dynamic_events_keep_target_reachable(self):
        spec = generate_maze(
            15, 15, seed=3, dynamic=True, dynamic_change_interval=10, max_steps=300
        )
        walls = set(spec.walls)
        self.assertGreater(len(spec.events), 0)
        for event in sorted(spec.events, key=lambda e: e["at_step"]):
            cell = tuple(event["cell"])
            if event["change"] == "closed":
                walls.add(cell)
            else:
                walls.discard(cell)
            self.assertTrue(
                reachable(walls, 15, 15, spec.start, spec.target),
                f"event disconnected the maze: {event}",
            )


class ObservationTests(unittest.TestCase):
    def test_partial_observation_respects_radius(self):
        spec = generate_maze(15, 15, seed=42)
        env = MazeEnvironment(spec)
        observation = env.observe("partially_observable", radius=2)
        self.assertEqual(observation.position, spec.start)
        self.assertNotIn((13, 13), observation.visible)
        for (r, c) in observation.visible:
            self.assertLessEqual(abs(r - 1) + abs(c - 1), 2)
        self.assertIn(spec.start, observation.visible)

    def test_full_observation_contains_every_cell(self):
        spec = generate_maze(15, 15, seed=42)
        env = MazeEnvironment(spec)
        observation = env.observe("fully_observable", radius=2)
        self.assertEqual(len(observation.visible), 15 * 15)
        self.assertIn(spec.target, observation.visible)

    def test_each_environment_copy_is_independent(self):
        spec = generate_maze(15, 15, seed=42, dynamic=True, max_steps=120)
        first = MazeEnvironment(spec)
        second = MazeEnvironment(spec)
        for step in range(60):
            first.apply_events(step)
            second.apply_events(step)
        self.assertEqual(first.walls, second.walls)
        first.apply_action("TURN_LEFT")
        first.walls.add((3, 3))
        self.assertNotIn((3, 3), second.walls)
        self.assertEqual(second.facing, spec.start_orientation)


class MovementTests(unittest.TestCase):
    def setUp(self):
        self.spec = generate_maze(15, 15, seed=42)
        self.env = MazeEnvironment(self.spec)

    def test_turn_left_cycles_directions(self):
        self.assertEqual(self.env.facing, "NORTH")
        self.env.apply_action("TURN_LEFT")
        self.assertEqual(self.env.facing, "WEST")
        self.assertEqual(self.env.position, self.spec.start)

    def test_turn_right_cycles_directions(self):
        self.env.apply_action("TURN_RIGHT")
        self.assertEqual(self.env.facing, "EAST")

    def test_blocked_move_does_not_change_position(self):
        # The start is at (1,1); west and north are the border walls.
        self.env.apply_action("TURN_LEFT")
        before = self.env.position
        result = self.env.apply_action("MOVE_FORWARD")
        self.assertEqual(self.env.position, before)
        self.assertFalse(result.moved)
        self.assertIn("Blocked", result.description)

    def test_open_move_changes_position(self):
        # With seed 42 the cell east of the start is open.
        self.env.apply_action("TURN_RIGHT")
        result = self.env.apply_action("MOVE_FORWARD")
        self.assertTrue(result.moved)
        self.assertNotEqual(self.env.position, self.spec.start)

    def test_backward_movement_keeps_facing(self):
        facing = self.env.facing
        self.env.apply_action("MOVE_BACKWARD")
        self.assertEqual(self.env.facing, facing)


class SettingsTests(unittest.TestCase):
    def test_odd_dimensions_required(self):
        with self.assertRaises(ValueError):
            Settings(width=14, height=15)

    def test_threshold_bounds(self):
        with self.assertRaises(ValueError):
            Settings(jev_confidence_threshold=1.5)

    def test_default_threshold_is_documented_value(self):
        self.assertEqual(Settings().jev_confidence_threshold, 0.60)


if __name__ == "__main__":
    unittest.main()
