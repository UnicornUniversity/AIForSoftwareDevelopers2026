"""Agent 2 — Reference Analyst.

The user describes the desired visual style in words. This agent translates
that description into the structured fields the image prompts are built from.
No picture is uploaded or inspected, so the analysis does not depend on a
multimodal model or a palette heuristic.

When the description is empty the analysis is honest about it: the Creative
Director proposes an artistic direction from the story and the brief, and the
fields stay empty rather than inventing a look.
"""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import ReferenceAnalysis, StyleSpecification

# Longer style guides are trimmed so one document cannot crowd the prompt.
MAX_STYLE_CHARS = 12_000

_DEFAULT_AVOID = [
    "text, lettering, speech bubbles or logos inside the artwork",
    "photorealism or glossy 3D rendering unless the description asks for it",
]


def _clean_list(values: list[str], limit: int = 12) -> list[str]:
    cleaned: list[str] = []
    for value in values:
        value = value.strip()
        if value and value.lower() not in {item.lower() for item in cleaned}:
            cleaned.append(value)
    return cleaned[:limit]


class ReferenceAnalyst:
    role = "reference_analyst"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def analyze(
        self,
        style_description: str,
        *,
        brief: str = "",
    ) -> tuple[ReferenceAnalysis, StyleSpecification]:
        description = (style_description or "").strip()
        if len(description) > MAX_STYLE_CHARS:
            description = description[:MAX_STYLE_CHARS].rstrip() + "\n[style guide truncated]"

        if not description:
            analysis = ReferenceAnalysis(
                id="refs-001",
                brief=brief,
                style_description="",
                avoid=list(_DEFAULT_AVOID),
                analysis_method="text_only",
                notes=(
                    "No visual style description was supplied; art direction "
                    "comes from the Creative Direction and the story."
                ),
            )
            return analysis, analysis.synthesize("style-001")

        user = (
            "Set the analysis id to refs-001.\n"
            f"CREATIVE BRIEF:\n{brief.strip() or '(none)'}\n\n"
            f"VISUAL STYLE DESCRIPTION (the user's words, authoritative):\n"
            f"{description}\n\n"
            "Translate the style description into concrete art direction. "
            "Leave `style_description` as an empty string: the caller copies the "
            "user's text verbatim, so repeating it here only truncates the answer."
        )

        analysis = request_model(
            self.llm,
            ReferenceAnalysis,
            system=prompts.reference_analyst(),
            user=user,
            stage="reference_analysis",
            temperature=0.3,
            # Even if a model ignores the instruction and echoes the guide, a
            # full 12k-character description must not truncate the JSON.
            max_tokens=8000,
            extra_check=self._check,
        )

        # Structural fields are ours, not the model's, so downstream ids and
        # provenance stay predictable.
        analysis.id = "refs-001"
        analysis.brief = brief
        analysis.style_description = description
        analysis.analysis_method = "text_llm"
        analysis.palette = _clean_list(analysis.palette)
        avoid = _clean_list(analysis.avoid) or list(_DEFAULT_AVOID)
        # Lettering is rendered later, so text inside the artwork is never wanted
        # even if the model forgot to say so.
        if _DEFAULT_AVOID[0].lower() not in {item.lower() for item in avoid}:
            avoid.insert(0, _DEFAULT_AVOID[0])
        analysis.avoid = avoid[:12]
        if not analysis.composition_rules:
            analysis.composition_rules = [
                "one clear focal point per panel",
                "readable foreground, middle ground and background",
            ]
        return analysis, analysis.synthesize("style-001")

    @staticmethod
    def _check(analysis: ReferenceAnalysis) -> None:
        if not any(
            (
                analysis.medium.strip(),
                analysis.rendering.strip(),
                analysis.linework.strip(),
                analysis.palette,
                analysis.lighting.strip(),
                analysis.background.strip(),
                analysis.mood.strip(),
                analysis.composition_rules,
            )
        ):
            raise ValueError(
                "translate the style description into at least one of medium, "
                "rendering, linework, palette, lighting, background, mood or "
                "composition_rules"
            )
