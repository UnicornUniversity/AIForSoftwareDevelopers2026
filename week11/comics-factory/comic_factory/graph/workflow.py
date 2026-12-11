"""Assemble and compile the workflow.

    START → input_analysis → creative_gate ─┬→ story_production → storyboard_gate
                                            └→ input_analysis (revise)
    storyboard_gate → asset_production → asset_gate ─┬→ image_production
                                                     ├→ asset_production (regen)
                                                     └→ END
    image_production → artwork_gate ─┬→ assembly_qa → END
                                     ├→ image_production (regen)
                                     └→ artwork_gate (nothing selected)

The story, storyboard, script and layout are shared. Every selected style gets
its own assets, panels, pages and PDF downstream.
"""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from ..services import Services
from .checkpoints import memory_checkpointer
from .nodes import make_nodes
from .state import ComicState


def project_config(project_id: str) -> dict[str, Any]:
    """Thread id = project id, so a project resumes exactly where it stopped."""
    return {
        "configurable": {"thread_id": project_id},
        "recursion_limit": 80,
    }


def _after_node(target: str):
    def route(state: ComicState) -> str:
        return target if state.get("next_action") == target else END

    return route


def _gate_route(state: ComicState) -> str:
    return str(state.get("next_action") or END)


def build_workflow(
    services: Services,
    checkpointer: BaseCheckpointSaver | None = None,
):
    """Compile the graph. Pass a SQLite saver in the app; tests use memory."""
    nodes = make_nodes(services)
    builder = StateGraph(ComicState)

    for name, node in nodes.items():
        builder.add_node(name, node)

    builder.add_edge(START, "input_analysis")
    builder.add_conditional_edges(
        "input_analysis",
        _after_node("creative_gate"),
        {"creative_gate": "creative_gate", END: END},
    )

    builder.add_conditional_edges(
        "creative_gate",
        _gate_route,
        {
            "input_analysis": "input_analysis",
            "story_production": "story_production",
            "end": END,
            END: END,
        },
    )

    builder.add_conditional_edges(
        "story_production",
        _after_node("storyboard_gate"),
        {"storyboard_gate": "storyboard_gate", END: END},
    )

    builder.add_conditional_edges(
        "storyboard_gate",
        _gate_route,
        {
            "story_production": "story_production",
            "asset_production": "asset_production",
            "end": END,
            END: END,
        },
    )

    builder.add_conditional_edges(
        "asset_production",
        _after_node("asset_gate"),
        {"asset_gate": "asset_gate", END: END},
    )

    builder.add_conditional_edges(
        "asset_gate",
        _gate_route,
        {
            "asset_production": "asset_production",
            "asset_gate": "asset_gate",
            "image_production": "image_production",
            "end": END,
            END: END,
        },
    )

    builder.add_conditional_edges(
        "image_production",
        _after_node("artwork_gate"),
        {"artwork_gate": "artwork_gate", END: END},
    )

    builder.add_conditional_edges(
        "artwork_gate",
        _gate_route,
        {
            "artwork_gate": "artwork_gate",
            "image_production": "image_production",
            "assembly_qa": "assembly_qa",
            "end": END,
            END: END,
        },
    )

    builder.add_edge("assembly_qa", END)

    return builder.compile(
        checkpointer=checkpointer or memory_checkpointer(),
        name="comic_factory",
    )


def pending_interrupt(snapshot: Any) -> Any | None:
    """Return the payload of a waiting interrupt, across LangGraph versions."""
    tasks = getattr(snapshot, "tasks", ()) or ()
    for task in tasks:
        interrupts = getattr(task, "interrupts", ()) or ()
        if interrupts:
            return interrupts[0].value
    interrupts = getattr(snapshot, "interrupts", None)
    if interrupts:
        try:
            return interrupts[0].value
        except Exception:
            return None
    return None
