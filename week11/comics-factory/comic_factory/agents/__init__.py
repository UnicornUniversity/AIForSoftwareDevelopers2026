"""The eleven logical agent roles.

Each module is a thin, testable class over a prompt and a contract. Agents do
not write files and do not know about LangGraph; the graph nodes own
persistence and routing.
"""

from .comic_qa import ComicQA
from .creative_director import CreativeDirector
from .image_generator import ImageGenerator
from .layout_designer import LayoutDesigner, fallback_layouts
from .lettering_composition import LetteringComposition
from .reference_analyst import ReferenceAnalyst
from .script_writer import ScriptWriter
from .story_analyst import StoryAnalyst
from .storyboard_planner import StoryboardPlanner
from .storyboard_sketch import StoryboardSketch
from .style_director import StyleDirector
from .visual_director import VisualDirector

__all__ = [
    "ComicQA",
    "CreativeDirector",
    "ImageGenerator",
    "LayoutDesigner",
    "LetteringComposition",
    "ReferenceAnalyst",
    "ScriptWriter",
    "StoryAnalyst",
    "StoryboardPlanner",
    "StoryboardSketch",
    "StyleDirector",
    "VisualDirector",
    "fallback_layouts",
]
