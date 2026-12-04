"""All Comic Factory data contracts in one namespace.

Agents exchange these models, never free-form prose. Every downstream object
points at its upstream objects by id, which is what makes selective
regeneration and artifact versioning possible.
"""

from .common import Contract, IdStr, Origin, Provenance, make_id, utcnow, validate_id
from .creative import (
    CharacterReference,
    CharacterReferenceBundle,
    CharacterTreatment,
    CharacterVisual,
    ComicConfiguration,
    CreativeDirection,
    GlobalVisualRules,
    VisualBible,
)
from .images import (
    ArtworkReview,
    ArtworkReviewBundle,
    ImageGenerationResult,
    ImageResultBundle,
    ReviewIssue,
)
from .layout import (
    Aspect,
    ImageSize,
    Page,
    PageBundle,
    PageLayout,
    PageLayoutBundle,
    PanelImageSpecification,
    PanelPlacement,
    PanelSpecificationBundle,
)
from .project import (
    Approval,
    Checkpoint,
    ComicProject,
    ComicSource,
    ProjectManifest,
    WorkflowStage,
)
from .quality import (
    LetteringIssue,
    LetteringReport,
    PageLettering,
    QualityCheck,
    QualityReport,
    ReworkItem,
)
from .references import (
    ReferenceAnalysis,
    ReferenceImageFeatures,
    StyleSpecification,
)
from .script import ComicScript, Dialogue, PanelScript
from .story import (
    CausalLink,
    Character,
    EmotionalBeat,
    KeyDialogue,
    Location,
    StoryAnalysis,
    StoryEvent,
)
from .storyboard import Panel, Scene, Storyboard

__all__ = [
    # primitives
    "Contract",
    "IdStr",
    "Origin",
    "Provenance",
    "make_id",
    "utcnow",
    "validate_id",
    # story
    "CausalLink",
    "Character",
    "EmotionalBeat",
    "KeyDialogue",
    "Location",
    "StoryAnalysis",
    "StoryEvent",
    # references
    "ReferenceAnalysis",
    "ReferenceImageFeatures",
    "StyleSpecification",
    # creative
    "CharacterReference",
    "CharacterReferenceBundle",
    "CharacterTreatment",
    "CharacterVisual",
    "ComicConfiguration",
    "CreativeDirection",
    "GlobalVisualRules",
    "VisualBible",
    # storyboard
    "Panel",
    "Scene",
    "Storyboard",
    # script
    "ComicScript",
    "Dialogue",
    "PanelScript",
    # layout
    "Aspect",
    "ImageSize",
    "Page",
    "PageBundle",
    "PageLayout",
    "PageLayoutBundle",
    "PanelImageSpecification",
    "PanelPlacement",
    "PanelSpecificationBundle",
    # images
    "ArtworkReview",
    "ArtworkReviewBundle",
    "ImageGenerationResult",
    "ImageResultBundle",
    "ReviewIssue",
    # quality
    "LetteringIssue",
    "LetteringReport",
    "PageLettering",
    "QualityCheck",
    "QualityReport",
    "ReworkItem",
    # project
    "Approval",
    "Checkpoint",
    "ComicProject",
    "ComicSource",
    "ProjectManifest",
    "WorkflowStage",
]
