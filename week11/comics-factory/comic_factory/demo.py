"""Offline demo responder and the bundled demonstration story.

This is a *simulation*, not an analysis engine. In demo mode the UI shows a
banner saying so, and every story analysis records that its content is
scripted. It exists so a class can walk the whole pipeline — four approvals,
style variants, previews, selective regeneration, PDFs — with no keys and no
cost, and so the test suite can run the real graph end to end.

The responder reads the upstream JSON blocks out of each prompt and answers
with schema-valid objects, because the agents validate everything they get.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from .agents.layout_designer import fallback_layouts
from .config import PROJECT_ROOT
from .schemas import ComicConfiguration

DEMO_STORY_PATH = PROJECT_ROOT / "data" / "demo" / "little-red-riding-hood.txt"


def demo_story() -> tuple[str, str]:
    text = DEMO_STORY_PATH.read_text(encoding="utf-8")
    return text, "Little Red Riding Hood"


def _block(user: str, label: str) -> Any:
    match = re.search(rf"^{re.escape(label)}:\n(.+)$", user, re.MULTILINE)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _is_red_riding(text: str) -> bool:
    lower = text.lower()
    return "red riding" in lower or (
        "grandmother" in lower and "wolf" in lower and "basket" in lower
    )


def _summary(text: str, limit: int = 700) -> str:
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _cast(text: str) -> list[dict[str, Any]]:
    if _is_red_riding(text):
        return [
            {
                "id": "char-001",
                "name": "Little Red Riding Hood",
                "role": "protagonist",
                "age": "about ten",
                "description": "A cheerful child sent through the forest with a basket for her grandmother.",
                "appearance": ["red hooded cloak", "brown wicker basket", "simple dress"],
                "personality": ["curious", "kind", "a little careless"],
                "motivation": "deliver the basket and see her grandmother",
                "arc": "learns to notice danger and to trust her own senses",
                "origin": "source_text",
            },
            {
                "id": "char-002",
                "name": "The Wolf",
                "role": "antagonist",
                "age": "adult",
                "description": "A smooth-talking predator who tricks the child in the forest.",
                "appearance": ["long grey coat", "narrow yellow eyes", "sharp teeth"],
                "personality": ["patient", "charming", "cruel"],
                "motivation": "reach the cottage first",
                "arc": "exposed and defeated",
                "origin": "source_text",
            },
            {
                "id": "char-003",
                "name": "Grandmother",
                "role": "supporting",
                "age": "elderly",
                "description": "A frail woman living alone at the edge of the forest.",
                "appearance": ["white nightcap", "patchwork quilt", "round spectacles"],
                "personality": ["warm", "sharp-eyed"],
                "motivation": "see her granddaughter safely",
                "arc": "rescued",
                "origin": "source_text",
            },
            {
                "id": "char-004",
                "name": "The Woodcutter",
                "role": "supporting",
                "age": "middle-aged",
                "description": "A neighbour working nearby who answers the child's cry.",
                "appearance": ["leather apron", "axe on a belt", "broad shoulders"],
                "personality": ["steady", "brave"],
                "motivation": "protect the village",
                "arc": "arrives in time",
                "origin": "interpretation",
            },
        ]
    return [
        {
            "id": "char-001",
            "name": "The Traveller",
            "role": "protagonist",
            "age": "young adult",
            "description": "The person the story follows through its central journey.",
            "appearance": ["travel cloak", "worn boots", "a small satchel"],
            "personality": ["determined", "watchful"],
            "motivation": "reach the goal the story sets",
            "arc": "changes through the central crisis",
            "origin": "interpretation",
        },
        {
            "id": "char-002",
            "name": "The Companion",
            "role": "supporting",
            "age": "adult",
            "description": "A figure who travels alongside the protagonist.",
            "appearance": ["practical clothes", "a walking staff"],
            "personality": ["loyal", "wry"],
            "motivation": "help the traveller",
            "arc": "proves reliable under pressure",
            "origin": "interpretation",
        },
        {
            "id": "char-003",
            "name": "The Adversary",
            "role": "antagonist",
            "age": "adult",
            "description": "The force that stands against the journey.",
            "appearance": ["dark angular coat", "gloved hands"],
            "personality": ["cold", "calculating"],
            "motivation": "stop the traveller",
            "arc": "confronted at the climax",
            "origin": "interpretation",
        },
    ]


def _locations(text: str) -> list[dict[str, Any]]:
    if _is_red_riding(text):
        return [
            {"id": "loc-001", "name": "The Cottage", "description": "A small house at the forest edge.", "time_of_day": "morning", "visual_notes": "warm wood, a low fence"},
            {"id": "loc-002", "name": "The Forest Path", "description": "A winding trail under tall trees.", "time_of_day": "daytime", "visual_notes": "dappled light, deep green"},
            {"id": "loc-003", "name": "Grandmother's House", "description": "A lonely cottage among pines.", "time_of_day": "afternoon", "visual_notes": "stone walls, a crooked chimney"},
        ]
    return [
        {"id": "loc-001", "name": "The Starting Place", "description": "Where the journey begins.", "time_of_day": "morning", "visual_notes": "open sky"},
        {"id": "loc-002", "name": "The Wilds", "description": "The difficult middle of the journey.", "time_of_day": "daytime", "visual_notes": "rough terrain"},
        {"id": "loc-003", "name": "The Destination", "description": "Where the story resolves.", "time_of_day": "dusk", "visual_notes": "low warm light"},
    ]


def _events(text: str, cast: list[dict], locations: list[dict]) -> list[dict[str, Any]]:
    protagonist = cast[0]["id"]
    other = cast[1]["id"] if len(cast) > 1 else protagonist
    return [
        {"id": "evt-001", "summary": "The journey is set in motion.", "character_ids": [protagonist], "location_id": locations[0]["id"], "source_quote": "", "origin": "source_text"},
        {"id": "evt-002", "summary": "The protagonist enters unfamiliar ground.", "character_ids": [protagonist], "location_id": locations[1]["id"], "source_quote": "", "origin": "source_text"},
        {"id": "evt-003", "summary": "An encounter raises the danger.", "character_ids": [protagonist, other], "location_id": locations[1]["id"], "source_quote": "", "origin": "source_text"},
        {"id": "evt-004", "summary": "The crisis is reached.", "character_ids": [protagonist, other], "location_id": locations[2]["id"], "source_quote": "", "origin": "source_text"},
        {"id": "evt-005", "summary": "The story resolves.", "character_ids": [protagonist], "location_id": locations[2]["id"], "source_quote": "", "origin": "source_text"},
    ]


class DemoResponder:
    """Answer every agent stage with schema-valid simulated content."""

    def __call__(self, stage: str, key: str, user: str) -> Any:
        handler = getattr(self, f"_stage_{stage}", None)
        if handler is None:
            raise ValueError(f"demo responder has no stage {stage!r}")
        return handler(user)

    # ---------------------------------------------------------------- analysis
    def _stage_story_analysis(self, user: str) -> dict:
        language = "en"
        match = re.search(r"^OUTPUT LANGUAGE: (.+)$", user, re.MULTILINE)
        if match:
            language = match.group(1).strip()
        title_match = re.search(r"^KNOWN TITLE \(may be empty\): (.*)$", user, re.MULTILINE)
        known_title = (title_match.group(1).strip() if title_match else "") or ""
        source = user
        marker = re.search(
            r"--- ORIGINAL LITERARY TEXT ---\n(.*?)\n--- END ---", user, re.DOTALL
        )
        if marker:
            source = marker.group(1)
        cast = _cast(source)
        locations = _locations(source)
        events = _events(source, cast, locations)
        title = known_title or (source.strip().splitlines()[0][:80] if source.strip() else "Untitled")
        return {
            "id": "story-001",
            "title": title,
            "language": language,
            "summary": _summary(source),
            "setting": locations[1]["name"] if len(locations) > 1 else locations[0]["name"],
            "characters": cast,
            "locations": locations,
            "events": events,
            "conflicts": [
                "The protagonist must finish the journey.",
                "An opposing force wants the journey to fail.",
            ],
            "emotional_arc": [
                {"label": "ordinary calm", "description": "The world is familiar.", "act": 1},
                {"label": "unease", "description": "Something is wrong.", "act": 2},
                {"label": "fear", "description": "The crisis is unavoidable.", "act": 3},
                {"label": "relief", "description": "The danger passes.", "act": 4},
            ],
            "key_dialogue": [
                {"speaker": cast[0]["name"], "text": "I will not be late.", "context": "departure"}
            ],
            "causal_links": [
                {"cause": "The errand is given.", "effect": "The journey begins."},
                {"cause": "The encounter delays the traveller.", "effect": "The opposing force arrives first."},
            ],
            "narrative_structure": "linear, five-beat, crisis at the fourth beat",
            "interpretations": [
                "OFFLINE DEMO: this analysis is scripted by the demo responder, not "
                "derived from the supplied text. Character names come from a small "
                "built-in cast.",
            ],
            "source_truncated": "middle of the source omitted" in source,
        }

    def _stage_reference_analysis(self, user: str) -> dict:
        brief = ""
        if "CREATIVE BRIEF:\n" in user:
            brief = user.split("CREATIVE BRIEF:\n", 1)[1].split(
                "\n\nVISUAL STYLE DESCRIPTION", 1
            )[0].strip()
            if brief == "(none)":
                brief = ""
        marker = "VISUAL STYLE DESCRIPTION (the user's words, authoritative):\n"
        description = user.split(marker, 1)[1].strip() if marker in user else ""

        lower = description.lower()
        extra_avoid: list[str] = []
        if any(
            word in lower
            for word in ("cyberpunk", "neo-noir", "blade runner", "rain-soaked", "megacity")
        ):
            medium = "cinematic digital painting"
            rendering = "painterly neo-noir with rain, haze and photographic grain"
            linework = "soft painterly edges, no hard cartoon outlines"
            lighting = "motivated neon light reflected in wet streets and haze"
            palette = ["#070b12", "#1c2a33", "#d8b04a", "#e04fa3", "#38d6e0", "#6f4fa8"]
            mood = "melancholic, tense, morally grey"
            extra_avoid.append("clean minimalist futurism; legible signage or brand logos")
        elif any(
            word in lower
            for word in ("high fantasy", "dungeons", "adventuring", "tabletop", "sword and sorcery")
        ):
            medium = "traditional fantasy oil painting"
            rendering = "classical fantasy illustration with visible brushwork"
            linework = "painted edges with selective dark outlines"
            lighting = "dramatic natural light with warm highlights and deep shadows"
            palette = ["#3b4a32", "#6b5a3e", "#b8893b", "#7a2f2a", "#2c3e6b", "#e8dcc0"]
            mood = "heroic, mysterious, adventurous"
            extra_avoid.append("glossy 3D renders or modern cinematic CGI")
        elif any(word in lower for word in ("watercolour", "watercolor", "aquarelle", "wash")):
            medium, rendering = "watercolor", "wet washes with soft edges and paper texture"
            linework, lighting = "soft pencil outlines", "gentle diffused daylight"
            palette = ["#3b4a3f", "#8e9a6a", "#c9a66b", "#f2e8d5", "#7a3b2e"]
            mood = "warm, storybook, gentle"
        elif any(word in lower for word in ("noir", "black and white", "monochrome", "chiaroscuro")):
            medium, rendering = "ink illustration", "high-contrast chiaroscuro with heavy shadow"
            linework, lighting = "bold black ink", "hard directional light and deep shadow"
            palette = ["#0b0b0b", "#2b2b2b", "#6a6a6a", "#d8d4c8"]
            mood = "tense, cinematic, mysterious"
        elif any(word in lower for word in ("manga", "anime", "cel-shaded", "cel shaded")):
            medium, rendering = "manga ink and screentone", "cel-shaded with clean flat colour"
            linework, lighting = "crisp black ink lines", "bright flat lighting"
            palette = ["#171717", "#f5f5f5", "#d94f4f", "#3b6ea5"]
            mood = "energetic, expressive"
        else:
            medium = "digital illustration"
            rendering = "soft painterly shading with clean edges"
            linework = "thin dark outlines"
            lighting = "warm directional light"
            palette = ["#3b4a3f", "#c9a66b", "#8e4b3a", "#f2e8d5"]
            mood = "storybook, gentle tension"

        avoid = [
            "text, lettering, speech bubbles or logos inside the artwork",
            "photorealism or glossy 3D rendering",
            *extra_avoid,
        ]
        if "watercolor" not in medium and "watercolour" not in medium:
            avoid.append("muddy overworked colour")
        return {
            "id": "refs-001",
            "brief": brief,
            "style_description": description,
            "medium": medium,
            "rendering": rendering,
            "linework": linework,
            "palette": palette,
            "lighting": lighting,
            "background": "painted environments, low detail, clear depth",
            "mood": mood,
            "composition_rules": [
                "rule of thirds with one clear focal point",
                "clear foreground, middle ground and background",
            ],
            "avoid": avoid,
            "analysis_method": "text_llm",
            "notes": (
                "Simulated style reading: the offline demo maps keywords in the "
                "written description; a live model gives a fuller reading."
            ),
        }

    # ---------------------------------------------------------------- creative
    def _stage_creative_direction(self, user: str) -> dict:
        story = _block(user, "STORY ANALYSIS") or {}
        config = _block(user, "COMIC CONFIGURATION") or {}
        brief = _block(user, "CREATIVE BRIEF") or ""
        if brief == "(none)":
            brief = ""
        characters = story.get("characters", [])
        treatments = [
            {
                "character_id": character["id"],
                "treatment": f"Keep {character['name']} recognizable and consistent; "
                f"show the arc described as: {character.get('description', '')}",
            }
            for character in characters
            if character.get("role") != "background"
        ]
        constraints = [
            part.strip()
            for part in re.split(r"[.\n]", brief if isinstance(brief, str) else "")
            if part.strip()
        ][:6]
        ending = (
            "Preserve the original ending."
            if not any("ending" in item.lower() for item in constraints)
            else next(item for item in constraints if "ending" in item.lower())
        )
        return {
            "id": "direction-001",
            "source_story_id": "story-001",
            "style_id": "style-001",
            "concept": "A faithful, visually clear adaptation of the source, paced for a short comic.",
            "adaptation_strategy": "Keep every causal beat; compress travel and description into establishing panels.",
            "tone": "storybook adventure with a thread of tension",
            "intended_audience": config.get("audience", "general readers"),
            "artistic_direction": (
                "clear staging, readable silhouettes and one focal point per panel"
                if "style-neutral" in user
                else "warm painted illustration, clear silhouettes, readable staging"
            ),
            "ending_treatment": ending,
            "acceptable_changes": [
                "combine two adjacent events into one panel",
                "add a reaction panel for pacing",
                "compress dialogue",
            ],
            "storytelling_principles": [
                "show the danger before naming it",
                "keep dialogue under two sentences per bubble",
                "let one panel carry one beat",
                "end on the moral without a lecture",
            ],
            "character_treatment": treatments,
            "brief_constraints": constraints,
            "provenance": [
                {"origin": "source_text", "detail": "Story facts come from the analysis."},
                {"origin": "user_brief", "detail": brief if isinstance(brief, str) else ""},
                {"origin": "system", "detail": "Offline demo responder."},
            ],
        }

    # -------------------------------------------------------------- storyboard
    _SCENE_TITLES = [
        "The errand",
        "Into the forest",
        "The encounter",
        "The deception",
        "The crisis",
        "The rescue and aftermath",
    ]

    _BEAT_CYCLE = [
        "establishing",
        "dialogue",
        "action",
        "reaction",
        "action",
        "dialogue",
        "reaction",
        "climax",
    ]

    def _story_cast(self, story: dict) -> tuple[str, str, list[str]]:
        characters = story.get("characters", [])
        if not characters:
            raise ValueError("demo storyboard needs characters")
        protagonist = next(
            (c["id"] for c in characters if c.get("role") == "protagonist"),
            characters[0]["id"],
        )
        antagonist = next(
            (c["id"] for c in characters if c.get("role") == "antagonist"),
            characters[-1]["id"],
        )
        supporting = [c["id"] for c in characters if c.get("role") == "supporting"]
        return protagonist, antagonist, supporting

    def _scene_plan(self, story: dict, config: dict) -> list[dict]:
        protagonist, antagonist, supporting = self._story_cast(story)
        locations = story.get("locations", [])
        events = story.get("events", [])
        target_pages = int(config.get("target_pages", 6))
        # Roughly one scene per requested page, at most twelve.
        scene_count = min(12, max(1, target_pages))

        scenes = []
        for scene_index in range(1, scene_count + 1):
            title = self._SCENE_TITLES[(scene_index - 1) % len(self._SCENE_TITLES)]
            location = (
                locations[(scene_index - 1) % len(locations)] if locations else None
            )
            cast = [protagonist]
            if scene_index in (3, 4, 5) or scene_index == scene_count:
                cast.append(antagonist)
            if supporting and scene_index in (1, 2, 6):
                cast.append(supporting[0])
            cast = list(dict.fromkeys(cast))
            events_for_scene = (
                [events[scene_index - 1]["id"]]
                if events and scene_index - 1 < len(events)
                else []
            )
            scenes.append(
                {
                    "id": f"scene-{scene_index:03d}",
                    "index": scene_index,
                    "title": title,
                    "summary": f"{title}: the story advances at {location['name'] if location else 'the setting'}.",
                    "location_id": location["id"] if location else None,
                    "character_ids": cast,
                    "emotional_beat": ["calm", "unease", "tension", "fear", "crisis", "relief"][(scene_index - 1) % 6],
                    "source_event_ids": events_for_scene,
                }
            )
        return scenes

    def _panels_for_scenes(
        self, story: dict, config: dict, scenes: list[dict]
    ) -> list[dict]:
        protagonist = self._story_cast(story)[0]
        locations = story.get("locations", [])
        target_pages = int(config.get("target_pages", 6))
        scene_count = min(12, max(1, target_pages))
        # Roughly five panels per requested page, spread over at most twelve
        # scenes, and never fewer than three panels in a scene. The default
        # six-page demonstration therefore lands at 30 panels.
        per_scene = min(8, max(3, round(5 * target_pages / scene_count)))
        beats = self._BEAT_CYCLE[:per_scene]
        if per_scene == 3:
            beats = ["establishing", "action", "climax"]

        panels: list[dict] = []
        panel_number = 1
        for scene in scenes:
            title = scene.get("title", "")
            location = next(
                (
                    item
                    for item in locations
                    if item.get("id") == scene.get("location_id")
                ),
                None,
            )
            cast = list(scene.get("character_ids") or []) or [protagonist]
            for index, beat in enumerate(beats, start=1):
                panels.append(
                    {
                        "id": f"panel-{panel_number:03d}",
                        "scene_id": scene["id"],
                        "index": index,
                        "description": (
                            f"{title}: {cast[0]} at "
                            f"{location['name'] if location else 'the setting'}, "
                            f"{'establishing the place' if beat == 'establishing' else 'in the middle of the action' if beat == 'action' else 'reacting to what just happened' if beat == 'reaction' else 'speaking to the other character'}. "
                            f"Camera frames {index} of {per_scene}."
                        ),
                        "visual_focus": "faces and gesture",
                        "character_ids": cast,
                        "location_id": location["id"] if location else None,
                        "beat": beat,
                        "source_quote": "",
                    }
                )
                panel_number += 1
        return panels

    def _stage_storyboard(self, user: str) -> dict:
        story = _block(user, "STORY") or {}
        config = _block(user, "COMIC CONFIGURATION") or {}
        scenes = self._scene_plan(story, config)
        return {
            "id": "storyboard-001",
            "source_story_id": "story-001",
            "title": story.get("title", "Comic"),
            "summary": "A linear storyboard built from the source events.",
            "scenes": scenes,
            "panels": self._panels_for_scenes(story, config, scenes),
        }

    def _stage_storyboard_scenes(self, user: str) -> dict:
        story = _block(user, "STORY") or {}
        config = _block(user, "COMIC CONFIGURATION") or {}
        return {
            "id": "storyboard-001",
            "source_story_id": "story-001",
            "title": story.get("title", "Comic"),
            "summary": "A linear storyboard built from the source events.",
            "scenes": self._scene_plan(story, config),
        }

    def _stage_storyboard_panels(self, user: str) -> dict:
        story = _block(user, "STORY") or {}
        config = _block(user, "COMIC CONFIGURATION") or {}
        scenes = _block(user, "SCENES IN THIS BATCH") or []
        return {"panels": self._panels_for_scenes(story, config, scenes)}

    # ------------------------------------------------------------------ script
    _LINES = {
        "dialogue": ["We should keep moving.", "Did you hear that?", "Stay close to me.", "It is quieter than I expected."],
        "reaction": ["Oh no.", "This is not right.", "I knew something was wrong.", "Not again."],
        "action": ["Run!", "Come on!", "This way!", "Hold on!"],
        "climax": ["Now!", "We end this here.", "I am not afraid.", "Help! Somebody!"],
        "narration": ["The path narrows.", "The light fades.", "Something follows.", "At last, the door."],
        "resolution": ["It is over.", "You are safe now.", "Never again.", "Home at last."],
    }

    def _stage_comic_script(self, user: str) -> dict:
        panels = _block(user, "PANELS IN READING ORDER") or []
        config = _block(user, "COMIC CONFIGURATION") or {}
        density = config.get("dialogue_density", "medium")
        counter = 0
        blocks = []
        for entry in panels:
            lines = []
            beat = entry.get("beat", "action")
            cast = entry.get("characters") or []
            speaker = cast[0] if cast else None
            bank = self._LINES.get(beat, self._LINES["action"])
            pick = self._LINES["narration"][counter % len(self._LINES["narration"])]
            if beat in ("establishing", "transition"):
                counter += 1
                lines.append(
                    {
                        "id": f"dlg-{counter:03d}",
                        "panel_id": entry["id"],
                        "kind": "narration",
                        "text": pick,
                        "anchor": "top-left",
                        "tail": "none",
                    }
                )
            elif speaker:
                counter += 1
                lines.append(
                    {
                        "id": f"dlg-{counter:03d}",
                        "panel_id": entry["id"],
                        "kind": "thought" if beat == "reaction" and counter % 3 == 0 else "speech",
                        "speaker_id": speaker,
                        "text": bank[counter % len(bank)],
                        "anchor": "top-left" if counter % 2 else "top-right",
                        "tail": "down" if counter % 2 else "down-left",
                    }
                )
                if density == "high" and counter % 2 == 0:
                    counter += 1
                    lines.append(
                        {
                            "id": f"dlg-{counter:03d}",
                            "panel_id": entry["id"],
                            "kind": "sfx",
                            "text": "CRACK!",
                            "anchor": "bottom-right",
                            "tail": "none",
                            "emphatic": True,
                        }
                    )
            blocks.append({"panel_id": entry["id"], "lines": lines})
        return {
            "id": "script-001",
            "source_storyboard_id": "storyboard-001",
            "title": "Comic script",
            "logline": "The journey, in short lines.",
            "panels": blocks,
        }

    # ------------------------------------------------------------------- bible
    def _stage_visual_bible(self, user: str) -> dict:
        characters = _block(user, "CHARACTERS TO DEFINE") or []
        locations_in = _block(user, "LOCATIONS TO DEFINE") or []
        style = _block(user, "STYLE SPECIFICATION") or {}
        direction = _block(user, "CREATIVE DIRECTION") or {}
        style_text = json.dumps(style, ensure_ascii=False).lower()
        cyber = any(
            word in style_text
            for word in ("blade runner", "cyberpunk", "neo-noir", "rain-soaked", "megacity")
        )
        world = (
            "A rain-soaked, overcrowded future megacity of neon, steam and "
            "megablocks; the story's forest is a canyon of service alleys and "
            "elevated walkways."
            if cyber
            else ""
        )
        locations_out = []
        for location in locations_in:
            name = location.get("name", "")
            if cyber:
                lowered = name.lower()
                if "cottage" in lowered or "grandmother" in lowered:
                    new_name = "Grandmother's apartment in the megablock"
                    description = "A cramped unit lit by screens and a single sodium lamp."
                elif "forest" in lowered or "path" in lowered:
                    new_name = "Service alley beneath the arcology"
                    description = "A wet canyon of pipes, vents and stacked neon signs."
                else:
                    new_name = f"{name} (city block)"
                    description = location.get("description", "")
                locations_out.append(
                    {
                        "id": location["id"],
                        "name": new_name,
                        "description": description,
                        "time_of_day": location.get("time_of_day", "night"),
                        "visual_notes": "neon spill, rain, steam and dense vertical clutter",
                    }
                )
            else:
                locations_out.append(location)
        visuals = []
        for character in characters:
            name = character.get("name", "Character")
            role = character.get("role", "supporting")
            lower = name.lower()
            if cyber and ("red" in lower or "hood" in lower):
                clothing = (
                    "a red synthetic raincoat with a high collar and hood over a "
                    "grey dress; wet plastic sheen"
                )
                hair = "a sleek, glossy dark 1940s bob with soft waves"
                objects = "a scuffed courier case with a checked cloth tied to the handle"
                proportions = "child proportions, about 4.5 heads tall"
            elif cyber and "wolf" in lower:
                clothing = "no clothing; a bioengineered wolf"
                hair = "charcoal synthetic fur, amber eyes, a too-still face"
                objects = "nothing; a thin ID tag clipped to one ear"
                proportions = "lean and long-limbed, taller than a child"
            elif cyber and ("grandmother" in lower or "grand" in lower):
                clothing = "a knitted bed cap, a patchwork quilt over a faded gown"
                hair = "white hair under the cap; a breathing tube"
                objects = "a battered medical monitor and a clay cup"
                proportions = "small, slightly stooped"
            elif cyber and "woodcutter" in lower:
                clothing = "a heavy rubberised maintenance coat, gloves, wet boots"
                hair = "short beard, weathered face"
                objects = "an industrial cutter resting on one shoulder"
                proportions = "broad, solid frame"
            elif "red" in lower or "hood" in lower:
                clothing = "a knee-length red hooded cloak over a plain dress, sturdy shoes"
                hair = "dark braided hair, round honest face"
                objects = "a brown wicker basket with a cloth cover"
                proportions = "child proportions, about 4.5 heads tall"
            elif "wolf" in lower:
                clothing = "a long charcoal coat, no hat, narrow shoes"
                hair = "grey fur, long muzzle, yellow eyes"
                objects = "a walking cane he does not need"
                proportions = "tall and lean, longer limbs than a human"
            elif "grandmother" in lower or "grand" in lower:
                clothing = "a white nightcap, a patchwork quilt over a dark dress"
                hair = "white hair under the cap, round spectacles"
                objects = "a brass-rimmed lamp"
                proportions = "small, slightly stooped"
            elif "woodcutter" in lower:
                clothing = "a leather apron over a brown shirt, heavy boots"
                hair = "short beard, weathered face"
                objects = "an axe resting on the shoulder"
                proportions = "broad, solid frame"
            else:
                clothing = "practical period clothing in muted earth tones"
                hair = "simple hair, clear face"
                objects = "one small personal object"
                proportions = "naturalistic proportions"
            visuals.append(
                {
                    "character_id": character["id"],
                    "name": name,
                    "age": character.get("age", ""),
                    "physical_appearance": character.get("description", ""),
                    "body_proportions": proportions,
                    "clothing": clothing,
                    "hair_face": hair,
                    "distinctive_objects": objects,
                    "visual_attributes": f"consistently lit from the left; role: {role}",
                    "reference_status": "pending",
                }
            )
        return {
            "id": "bible-001",
            "source_story_id": "story-001",
            "style_id": "style-001",
            "global_rules": {
                "world": world,
                "rendering_style": style.get("rendering") or "warm painted storybook illustration",
                "linework": style.get("linework") or "thin dark outlines",
                "palette": style.get("palette") or ["#3b4a3f", "#c9a66b", "#8e4b3a", "#f2e8d5"],
                "lighting": style.get("lighting") or "warm directional light",
                "background_treatment": style.get("background") or "painted, low-detail environments",
                "perspective": "eye level unless the beat asks for a low or high angle",
                "atmosphere": direction.get("tone", "gentle storybook tension"),
                "avoid": ["text", "speech bubbles", "watermark", "photorealism", "extra limbs"],
            },
            "characters": visuals,
            "locations": locations_out,
        }

    # ------------------------------------------------------------------ layout
    def _stage_page_layout(self, user: str) -> dict:
        panels = _block(user, "PANELS IN READING ORDER") or []
        config = _block(user, "COMIC CONFIGURATION") or {}
        configuration = ComicConfiguration.model_validate(config)
        ids = [panel["id"] for panel in panels]
        layouts = fallback_layouts(ids, configuration)
        return {"layouts": [layout.model_dump(mode="json") for layout in layouts]}

    # -------------------------------------------------------------- visual dir
    def _stage_visual_specification(self, user: str) -> dict:
        panels = _block(user, "PANELS") or []
        characters = _block(user, "VISUAL BIBLE: CHARACTERS") or []
        rules = _block(user, "VISUAL BIBLE: GLOBAL RULES") or {}
        style = _block(user, "STYLE") or {}
        by_id = {character["id"]: character for character in characters}
        specs = []
        for panel in panels:
            cast = [by_id[cid] for cid in panel.get("characters", []) if cid in by_id]
            cast_text = "; ".join(
                f"{c['name']}: {c.get('appearance', '')}, {c.get('clothing', '')}, "
                f"{c.get('distinctive', '')}"
                for c in cast
            ) or "no characters in frame"
            beat = panel.get("beat", "action")
            distance = {
                "establishing": "wide establishing shot",
                "dialogue": "medium close-up",
                "action": "medium shot with motion",
                "reaction": "close-up",
                "transition": "wide shot",
                "climax": "dramatic low-angle wide shot",
                "resolution": "medium shot, calmer framing",
            }.get(beat, "medium shot")
            specs.append(
                {
                    "panel_id": panel["id"],
                    "prompt": (
                        f"Comic panel illustration. {panel.get('description', '')}. "
                        f"Characters: {cast_text}. "
                        f"Camera: {distance}, eye level, clear foreground and background planes. "
                        f"Lighting: {rules.get('lighting', 'warm directional light')}. "
                        f"Palette: {', '.join(rules.get('palette', style.get('palette', [])))}. "
                        f"Composition: single clear focal action with room around the faces. "
                        f"Textless clean illustration, no lettering, no watermark."
                    ),
                    "negative_prompt": "text, speech bubbles, watermark, signature, extra limbs",
                    "size": panel.get("size", "1024x1024"),
                    "aspect": panel.get("aspect", "square"),
                    "camera_distance": distance,
                    "camera_angle": "eye level",
                    "perspective": "one-point, grounded",
                    "character_positions": {
                        c["id"]: "center-left" if index == 0 else "center-right"
                        for index, c in enumerate(cast)
                    },
                    "expressions": {c["id"]: "tense but readable" for c in cast},
                    "action": panel.get("description", ""),
                    "background": rules.get("background_treatment", "painted environment"),
                    "lighting": rules.get("lighting", "warm directional light"),
                    "composition": "clear focal point, space for lettering at the top",
                    "continuity_notes": ["same costume as the reference sheet"],
                    "character_reference_ids": [c["id"] for c in cast if c.get("has_reference")],
                }
            )
        return {"specifications": specs}

    # --------------------------------------------------------------------- qa
    def _stage_artwork_review(self, user: str) -> dict:
        return {"reviews": []}


def demo_llm(script: dict[str, Any] | None = None):
    from .llm.client import FakeLLM

    return FakeLLM(
        script=script,
        responder=DemoResponder(),
        name="offline-demo",
        model="demo-responder",
        vision_model="demo-responder",
    )
