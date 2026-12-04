"""Offline demo responder and the bundled demonstration story.

This is a *simulation*, not an analysis engine. In demo mode the UI shows a
banner saying so, and every story analysis records that its content is
scripted. It exists so a class can walk the whole pipeline — three approvals,
previews, selective regeneration, PDF — with no keys and no cost, and so the
test suite can run the real graph end to end.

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

_ROLE_ORDER = ("style", "palette", "character_design", "background", "lighting")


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
        names: list[str] = []
        listing = user.split("UPLOADED FILES, IN ORDER:")[-1]
        for line in listing.splitlines():
            match = re.match(r"^\d+\.\s+(.+)$", line.strip())
            if match:
                names.append(match.group(1).strip())
        images = []
        for index, name in enumerate(names, start=1):
            images.append(
                {
                    "reference_id": f"ref-{index:03d}",
                    "filename": name,
                    "medium": "digital illustration",
                    "rendering_technique": "soft painterly shading with clean edges",
                    "linework": "thin dark outlines",
                    "color_palette": ["#3b4a3f", "#c9a66b", "#8e4b3a", "#f2e8d5"],
                    "character_proportions": "naturalistic, slightly stylized",
                    "background_style": "painted environments, low detail",
                    "lighting": "warm directional light",
                    "mood": "storybook, gentle tension",
                    "composition": "rule of thirds, clear focal point",
                    "role": _ROLE_ORDER[min(index - 1, len(_ROLE_ORDER) - 1)],
                    "use": "stylistic_inspiration",
                    "confidence": 0.6,
                    "notes": "Simulated reference reading (offline demo).",
                }
            )
        return {
            "id": "refs-001",
            "brief": "",
            "images": images,
            "primary_style_reference": "ref-001" if images else None,
            "analysis_method": "vision_llm",
            "notes": "Simulated analysis: the offline demo does not inspect pixels.",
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
            "artistic_direction": "warm painted illustration, clear silhouettes, readable staging",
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

    def _stage_storyboard(self, user: str) -> dict:
        story = _block(user, "STORY") or {}
        config = _block(user, "COMIC CONFIGURATION") or {}
        characters = story.get("characters", [])
        locations = story.get("locations", [])
        events = story.get("events", [])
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
        target_pages = int(config.get("target_pages", 6))
        # Roughly five panels per requested page, spread over at most twelve
        # scenes, and never fewer than three panels in a scene. The default
        # six-page demonstration therefore lands at 30 panels.
        scene_count = min(12, max(1, target_pages))
        per_scene = min(8, max(3, round(5 * target_pages / scene_count)))

        scenes = []
        panels = []
        panel_number = 1
        for scene_index in range(1, scene_count + 1):
            title = self._SCENE_TITLES[(scene_index - 1) % len(self._SCENE_TITLES)]
            location = locations[(scene_index - 1) % len(locations)] if locations else None
            cast = [protagonist]
            if scene_index in (3, 4, 5) or scene_index == scene_count:
                cast.append(antagonist)
            if supporting and scene_index in (1, 2, 6):
                cast.append(supporting[0])
            cast = list(dict.fromkeys(cast))
            scene_id = f"scene-{scene_index:03d}"
            events_for_scene = (
                [events[scene_index - 1]["id"]]
                if events and scene_index - 1 < len(events)
                else []
            )
            scenes.append(
                {
                    "id": scene_id,
                    "index": scene_index,
                    "title": title,
                    "summary": f"{title}: the story advances at {location['name'] if location else 'the setting'}.",
                    "location_id": location["id"] if location else None,
                    "character_ids": cast,
                    "emotional_beat": ["calm", "unease", "tension", "fear", "crisis", "relief"][(scene_index - 1) % 6],
                    "source_event_ids": events_for_scene,
                }
            )
            beat_cycle = [
                "establishing",
                "dialogue",
                "action",
                "reaction",
                "action",
                "dialogue",
                "reaction",
                "climax",
            ]
            beats = beat_cycle[:per_scene]
            if per_scene == 3:
                beats = ["establishing", "action", "climax"]
            for index, beat in enumerate(beats, start=1):
                panel_id = f"panel-{panel_number:03d}"
                panels.append(
                    {
                        "id": panel_id,
                        "scene_id": scene_id,
                        "index": index,
                        "description": (
                            f"{title}: {cast[0]} at {location['name'] if location else 'the setting'}, "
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

        return {
            "id": "storyboard-001",
            "source_story_id": "story-001",
            "title": story.get("title", "Comic"),
            "summary": "A linear storyboard built from the source events.",
            "scenes": scenes,
            "panels": panels,
        }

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
        style = _block(user, "STYLE SPECIFICATION") or {}
        direction = _block(user, "CREATIVE DIRECTION") or {}
        visuals = []
        for character in characters:
            name = character.get("name", "Character")
            role = character.get("role", "supporting")
            lower = name.lower()
            if "red" in lower or "hood" in lower:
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
