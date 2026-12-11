import copy
import unittest

from agents import AStarAgent
from benchmark import AGENT_LABELS, AGENT_ORDER, run_agent
from config import Settings
from maze import generate_maze
from visualization import (
    dead_end_cells,
    discovered_cells,
    environment_at,
    frame_state,
    playback_max_step,
    render_grid,
    render_playback_html,
    render_reference_html,
    visible_cells,
)


def make_run(condition="fully_observable", seed=7, dynamic=False):
    settings = Settings(
        condition=condition,
        seed=seed,
        max_steps=500 if dynamic else 400,
        visibility_radius=2,
        dynamic_change_interval=10,
    )
    spec = generate_maze(
        15,
        15,
        seed,
        dynamic=dynamic,
        dynamic_change_interval=10,
        max_steps=settings.max_steps,
    )
    base = run_agent("astar", AStarAgent(), spec, settings)
    agents = {}
    for key in AGENT_ORDER:
        result = copy.deepcopy(base)
        result["label"] = AGENT_LABELS[key]
        agents[key] = result
    return {
        "run_id": f"test-{condition}-{seed}",
        "condition": condition,
        "settings": settings.as_dict(),
        "maze": spec.to_dict(),
        "agents": agents,
        "notes": [],
    }


class VisibilityTests(unittest.TestCase):
    def test_manhattan_radius(self):
        cells = visible_cells((5, 5), 2, 15, 15)
        self.assertIn((5, 5), cells)
        self.assertIn((5, 7), cells)
        self.assertIn((7, 5), cells)
        self.assertIn((6, 6), cells)
        self.assertNotIn((5, 8), cells)  # distance 3
        self.assertNotIn((8, 5), cells)  # distance 3
        self.assertNotIn((3, 3), cells)  # distance 4

    def test_discovered_cells_none_for_full_observation(self):
        run = make_run("fully_observable")
        result = run["agents"]["astar"]
        self.assertIsNone(
            discovered_cells(result, run["maze"], "fully_observable", 2, 10)
        )

    def test_discovered_area_expands_with_the_path(self):
        run = make_run("partially_observable", seed=7)
        result = run["agents"]["astar"]
        early = discovered_cells(result, run["maze"], "partially_observable", 2, 0)
        later = discovered_cells(
            result, run["maze"], "partially_observable", 2, len(result["actions"])
        )
        self.assertGreaterEqual(len(early), 3)
        self.assertGreater(len(later), len(early))
        self.assertIn(tuple(run["maze"]["target"]), later)


class EnvironmentTests(unittest.TestCase):
    def test_dynamic_event_is_applied_on_the_next_step(self):
        run = make_run("dynamic", seed=3, dynamic=True)
        maze = run["maze"]
        self.assertGreater(len(maze["events"]), 0)
        event = maze["events"][0]
        cell = tuple(event["cell"])
        at_step = event["at_step"]

        before_walls, _, _, _ = environment_at(maze, at_step)
        after_walls, _, _, after_events = environment_at(maze, at_step + 1)
        if event["change"] == "closed":
            self.assertNotIn(cell, before_walls)
            self.assertIn(cell, after_walls)
        else:
            self.assertIn(cell, before_walls)
            self.assertNotIn(cell, after_walls)
        self.assertIn(cell, after_events)

    def test_dynamic_visual_classes(self):
        grid = render_grid(
            width=5,
            height=5,
            walls={(0, 0)},
            dynamic_walls={(1, 1)},
            opened_walls={(1, 3)},
            discovered=None,
            position=(2, 2),
            facing="NORTH",
            target=(4, 4),
            target_known=True,
            start=(1, 0),
            visited={(1, 3)},
            dead_ends=set(),
            last_cells={(2, 2)},
            event_cells={(1, 1)},
            cell=12,
        )
        self.assertIn("jev-cell jev-dynwall", grid)
        self.assertIn(">◆", grid)
        self.assertIn("jev-event", grid)
        self.assertIn("jev-opened", grid)
        self.assertIn('jev-cell jev-agent jev-last">↑', grid)


class DeadEndTests(unittest.TestCase):
    def test_dead_end_requires_every_neighbour_to_be_known(self):
        width = height = 5
        free = {(1, 1), (1, 2), (1, 3), (1, 4)}
        walls = {
            (r, c)
            for r in range(height)
            for c in range(width)
            if (r, c) not in free
        }
        target = (1, 4)
        visited = {(1, 1), (1, 2), (1, 3)}

        # (1,1) has one exit (east) and it is visited: a dead end.
        # (1,2) has two open neighbours: a corridor, not a dead end.
        self.assertEqual(
            dead_end_cells(None, visited, walls, width, height, target),
            {(1, 1)},
        )
        # Without the surrounding walls in the discovered map, the partial
        # agent cannot confirm a dead end yet.
        self.assertEqual(
            dead_end_cells(visited, visited, walls, width, height, target),
            set(),
        )
        discovered = visited | {(0, 1), (2, 1), (0, 2), (2, 2), (1, 0)}
        self.assertEqual(
            dead_end_cells(discovered, visited, walls, width, height, target),
            {(1, 1)},
        )

    def test_playback_marks_a_known_dead_end(self):
        run = make_run("fully_observable", seed=7)
        # Seed 7's A* path starts by leaving the one-cell start corridor; the
        # start cell then has no unvisited exit and is a known dead end.
        html = render_playback_html(run, 1)
        self.assertIn("jev-deadend", html)
        self.assertIn("Dead end", html)

    def test_memory_and_playback_dead_ends_agree(self):
        run = make_run("partially_observable", seed=7)
        result = run["agents"]["astar"]
        final_step = len(result["actions"])
        frame = frame_state(run, "astar", final_step)
        memory_dead_ends = {
            tuple(cell) for cell in result["memory"]["dead_ends"]
        }
        self.assertEqual(frame["dead_ends"], memory_dead_ends)

    def test_live_view_marks_waiting_running_and_finished(self):
        run = make_run("fully_observable", seed=7)
        live = copy.deepcopy(run)
        live["live"] = True
        jev = live["agents"]["jev"]
        jev["actions"] = jev["actions"][:5]
        jev["path"] = jev["path"][:6]
        jev["status"] = "running"
        deepseek = live["agents"]["deepseek"]
        deepseek["actions"] = []
        deepseek["path"] = [list(live["maze"]["start"])]
        deepseek["status"] = "waiting"
        # A* keeps its completed success result.

        html = render_playback_html(live, 5, live=True)
        self.assertIn("Live run", html)
        self.assertIn("Waiting", html)
        self.assertIn("Running", html)
        self.assertIn("Success", html)
        self.assertIn("Agent step 5", html)


class PlaybackHtmlTests(unittest.TestCase):
    def test_partial_maps_hide_unknown_cells_and_expand(self):
        run = make_run("partially_observable", seed=7)
        html0 = render_playback_html(run, 0)
        html20 = render_playback_html(run, 20)
        self.assertIn("jev-unknown", html0)
        self.assertGreater(
            html0.count('class="jev-cell jev-unknown"'),
            html20.count('class="jev-cell jev-unknown"'),
        )
        self.assertIn('class="jev-cell jev-agent">↑', html0)
        self.assertIn("Ready", html0)  # at replay step 0 nothing has started
        self.assertIn("Jev + DeepSeek", html0)
        self.assertIn("DeepSeek", html0)
        self.assertIn("A*", html0)
        self.assertIn("Agent step", html0)

    def test_reference_reveals_the_complete_maze(self):
        run = make_run("partially_observable", seed=7)
        reference = render_reference_html(run, 0)
        playback = render_playback_html(run, 0)
        self.assertNotIn('class="jev-cell jev-unknown"', reference)
        self.assertIn('class="jev-cell jev-target">★', reference)
        self.assertIn("Reference map", reference)
        self.assertIn("never used by any agent", reference)
        # The agent-specific map still has hidden cells.
        self.assertIn('class="jev-cell jev-unknown"', playback)

    def test_finished_agent_is_frozen_in_its_panel(self):
        run = make_run("fully_observable", seed=7)
        short = copy.deepcopy(run["agents"]["astar"])
        short["actions"] = short["actions"][:10]
        short["path"] = short["path"][:11]
        short["steps"] = 10
        short["status"] = "stopped"
        short["label"] = AGENT_LABELS["jev"]
        run["agents"]["jev"] = short

        frame = frame_state(run, "jev", global_step=20)
        self.assertEqual(frame["agent_step"], 10)
        self.assertEqual(tuple(short["path"][10]), frame["position"])
        html = render_playback_html(run, 20)
        self.assertIn("Finished at step 10", html)
        self.assertIn("independent copy is frozen", html)
        self.assertEqual(playback_max_step(run), len(run["agents"]["astar"]["actions"]))

    def test_last_action_and_step_counter_are_visible(self):
        run = make_run("fully_observable", seed=7)
        html = render_playback_html(run, 5)
        self.assertIn("Step 5", html)
        self.assertIn("jev-agent jev-last", html)
        self.assertIn("Agent step 5/", html)


if __name__ == "__main__":
    unittest.main()
