"""System prompts for the eleven logical agent roles.

Prompts live here, never inside graph nodes. An agent module composes the user
message from validated upstream objects and calls the LLM with the matching
system prompt.
"""

from . import agents

__all__ = ["agents"]
