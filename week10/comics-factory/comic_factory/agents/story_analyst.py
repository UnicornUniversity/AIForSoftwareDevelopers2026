"""Agent 1 — Story Analyst."""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import StoryAnalysis
from .base import trim_source


class StoryAnalyst:
    role = "story_analyst"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def analyze(
        self, text: str, *, language: str = "en", title: str = ""
    ) -> StoryAnalysis:
        source, truncated = trim_source(text)
        user = (
            f"Set the analysis id to story-001.\n"
            f"OUTPUT LANGUAGE: {language}\n"
            f"KNOWN TITLE (may be empty): {title}\n"
            f"SOURCE TEXT IS {'PARTIALLY OMITTED' if truncated else 'COMPLETE'}.\n\n"
            f"--- ORIGINAL LITERARY TEXT ---\n{source}\n--- END ---"
        )
        analysis = request_model(
            self.llm,
            StoryAnalysis,
            system=prompts.story_analyst(),
            user=user,
            stage="story_analysis",
            temperature=0.2,
            max_tokens=8000,
        )
        analysis.source_truncated = truncated
        if language:
            analysis.language = language
        return analysis
