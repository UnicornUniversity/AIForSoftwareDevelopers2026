"""Comic Factory — a guided, multi-agent production pipeline for comics.

The public entry points are:

    comic_factory.config        environment and tunables
    comic_factory.graph.workflow.build_workflow()
    comic_factory.storage.project_store.ProjectStore()

Agent implementations live in ``comic_factory.agents``; the orchestration that
runs them lives in ``comic_factory.graph``. Keep those two layers apart: an
agent never decides where it runs, and a graph node never contains a prompt.
"""

__version__ = "0.1.0"
