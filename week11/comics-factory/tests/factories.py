"""Small valid objects for unit tests.

They are deliberately minimal: just enough to satisfy the contracts so a test
can vary one thing at a time.
"""

from __future__ import annotations

from comic_factory.agents.layout_designer import fallback_layouts
from comic_factory.agents.visual_director import panel_aspects
from comic_factory.schemas import (
    Character,
    CharacterVisual,
    ComicConfiguration,
    ComicScript,
    CreativeDirection,
    Dialogue,
    Location,
    PageLayout,
    Panel,
    PanelImageSpecification,
    PanelScript,
    Scene,
    StoryAnalysis,
    Storyboard,
    StoryEvent,
    StyleSpecification,
    VisualBible,
)


def make_story() -> StoryAnalysis:
    return StoryAnalysis(
        id="story-001",
        title="The Test Tale",
        summary="A hero leaves home, meets a villain, and wins.",
        setting="A dark forest",
        characters=[
            Character(
                id="char-001",
                name="Hero",
                role="protagonist",
                description="A determined traveller in a green cloak.",
            ),
            Character(
                id="char-002",
                name="Villain",
                role="antagonist",
                description="A tall figure in a black coat.",
            ),
        ],
        locations=[
            Location(id="loc-001", name="Forest", description="Tall pines."),
        ],
        events=[
            StoryEvent(
                id="evt-001",
                summary="The hero sets out.",
                character_ids=["char-001"],
                location_id="loc-001",
            ),
            StoryEvent(
                id="evt-002",
                summary="The villain blocks the path.",
                character_ids=["char-001", "char-002"],
                location_id="loc-001",
            ),
        ],
        conflicts=["The hero against the villain"],
        narrative_structure="linear",
    )


def make_style() -> StyleSpecification:
    return StyleSpecification(
        id="style-001",
        style_description="Painterly illustration with thin outlines, in dusk light.",
        palette=["#223344", "#ccaa88"],
        medium="painterly",
        rendering="painted",
        linework="thin outlines",
        lighting="dusk",
        mood="tense",
    )


def make_direction(story: StoryAnalysis) -> CreativeDirection:
    return CreativeDirection(
        id="direction-001",
        source_story_id=story.id,
        style_id="style-001",
        concept="A tense short adaptation.",
        adaptation_strategy="Keep the two key beats.",
        tone="tense",
        intended_audience="general readers",
        artistic_direction="Painterly, high contrast.",
        ending_treatment="Preserve the original ending.",
        character_treatment=[
            {"character_id": character.id, "treatment": "Keep recognizable"}
            for character in story.characters
            if character.role != "background"
        ],
    )


def make_storyboard(story: StoryAnalysis, panels_per_scene: int = 3) -> Storyboard:
    scenes = []
    panels = []
    number = 1
    for scene_index in (1, 2):
        scenes.append(
            Scene(
                id=f"scene-{scene_index:03d}",
                index=scene_index,
                title=f"Scene {scene_index}",
                summary="The story advances.",
                location_id="loc-001",
                character_ids=["char-001", "char-002"],
                source_event_ids=["evt-001", "evt-002"][:scene_index],
            )
        )
        for index in range(1, panels_per_scene + 1):
            panels.append(
                Panel(
                    id=f"panel-{number:03d}",
                    scene_id=f"scene-{scene_index:03d}",
                    index=index,
                    description=f"Panel {number}: the hero and villain in the forest.",
                    character_ids=["char-001", "char-002"],
                    location_id="loc-001",
                    beat="action" if index == 2 else "dialogue",
                )
            )
            number += 1
    return Storyboard(
        id="storyboard-001",
        source_story_id=story.id,
        title="The Test Tale",
        scenes=scenes,
        panels=panels,
    )


def make_script(storyboard: Storyboard) -> ComicScript:
    blocks = []
    number = 1
    for panel in storyboard.ordered_panels():
        lines = [
            Dialogue(
                id=f"dlg-{number:03d}",
                panel_id=panel.id,
                kind="speech",
                speaker_id="char-001",
                text="We keep moving.",
                anchor="top-left",
                tail="down",
            )
        ]
        number += 1
        blocks.append(PanelScript(panel_id=panel.id, lines=lines))
    return ComicScript(
        id="script-001",
        source_storyboard_id=storyboard.id,
        panels=blocks,
    )


def make_bible(story: StoryAnalysis, storyboard: Storyboard) -> VisualBible:
    appearing = sorted(
        {cid for panel in storyboard.panels for cid in panel.character_ids}
    )
    return VisualBible(
        id="bible-001",
        source_story_id=story.id,
        style_id="style-001",
        locations=list(story.locations),
        characters=[
            CharacterVisual(
                character_id=character.id,
                name=character.name,
                physical_appearance=character.description,
                clothing="a green cloak" if character.id == "char-001" else "a black coat",
            )
            for character in story.characters
            if character.id in appearing
        ],
    )


def make_layouts(
    storyboard: Storyboard, configuration: ComicConfiguration | None = None
) -> list[PageLayout]:
    config = configuration or ComicConfiguration(target_pages=2)
    return fallback_layouts(
        [panel.id for panel in storyboard.ordered_panels()], config
    )


def make_specs(
    storyboard: Storyboard,
    bible: VisualBible,
    layouts: list[PageLayout],
) -> list[PanelImageSpecification]:
    aspects = panel_aspects(layouts, storyboard)
    specs = []
    for panel in storyboard.ordered_panels():
        aspect, size = aspects[panel.id]
        specs.append(
            PanelImageSpecification(
                panel_id=panel.id,
                prompt=f"Comic panel: {panel.description}",
                size=size,
                aspect=aspect,
                character_reference_ids=[
                    cid
                    for cid in panel.character_ids
                    if any(v.character_id == cid for v in bible.characters)
                ],
            )
        )
    return specs
