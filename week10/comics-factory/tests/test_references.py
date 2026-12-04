"""Area 2: reference analysis with sample images, with and without vision."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from comic_factory.agents.reference_analyst import ReferenceAnalyst, palette_analysis
from comic_factory.llm.client import FakeLLM
from comic_factory.schemas import ReferenceImageFeatures


def make_image(path: Path, colour: tuple[int, int, int], size=(320, 240)) -> Path:
    Image.new("RGB", size, colour).save(path)
    return path


@pytest.fixture
def sample_images(tmp_path):
    return (
        make_image(tmp_path / "warm.png", (190, 80, 60)),
        make_image(tmp_path / "cool.png", (40, 90, 160), size=(240, 320)),
    )


def test_palette_analysis_extracts_colours_without_vision(sample_images):
    llm = FakeLLM()
    llm.supports_vision = False
    analysis, style = ReferenceAnalyst(llm).analyze(list(sample_images))
    assert analysis.analysis_method == "palette_heuristic"
    assert [image.role for image in analysis.images] == ["style", "palette"]
    assert all(image.color_palette for image in analysis.images)
    assert style.primary_style_reference == "ref-001"
    assert len(style.palette) >= 2
    assert style.composition_rules  # one rule per reference filename


def test_palette_analysis_keeps_aspect_notes(sample_images):
    analysis = palette_analysis(list(sample_images))
    assert "landscape" in analysis.images[0].composition
    assert "portrait" in analysis.images[1].composition


def test_vision_analysis_is_used_when_available(sample_images):
    payload = {
        "id": "refs-001",
        "brief": "",
        "images": [
            {
                "reference_id": "image-001",
                "filename": sample_images[0].name,
                "medium": "gouache",
                "rendering_technique": "layered wash",
                "linework": "none",
                "color_palette": ["#aa3322"],
                "role": "style",
                "use": "stylistic_inspiration",
                "confidence": 0.8,
            },
            {
                "reference_id": "image-002",
                "filename": sample_images[1].name,
                "medium": "digital",
                "color_palette": ["#2233aa"],
                "role": "palette",
                "confidence": 0.7,
            },
        ],
        "primary_style_reference": "image-001",
        "analysis_method": "vision_llm",
    }
    llm = FakeLLM(script={"reference_analysis": payload})
    analysis, style = ReferenceAnalyst(llm).analyze(
        list(sample_images), brief="Storybook, warm"
    )
    assert analysis.analysis_method == "vision_llm"
    assert [image.reference_id for image in analysis.images] == ["ref-001", "ref-002"]
    assert analysis.primary_style_reference == "ref-001"
    assert style.medium == "gouache"
    assert style.palette == ["#aa3322", "#2233aa"]
    assert style.primary().filename == sample_images[0].name


def test_no_references_produces_a_text_only_style():
    analysis, style = ReferenceAnalyst(FakeLLM()).analyze([])
    assert analysis.analysis_method == "text_only"
    assert style.references == []
    assert "No reference images" in style.notes


def test_missing_reference_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        ReferenceAnalyst(FakeLLM()).analyze([tmp_path / "nope.png"])


def test_corrupt_reference_image_is_rejected(tmp_path):
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"this is not a png")
    with pytest.raises(ValueError, match="not a readable image"):
        ReferenceAnalyst(FakeLLM()).analyze([broken])


def test_reference_synthesis_rejects_unknown_primary():
    from pydantic import ValidationError

    from comic_factory.schemas import ReferenceAnalysis

    analysis = ReferenceAnalysis(
        id="refs-001",
        images=[ReferenceImageFeatures(reference_id="ref-001", filename="a.png")],
        primary_style_reference="ref-001",
    )
    analysis.primary_style_reference = "ref-999"
    with pytest.raises(ValidationError):
        analysis.synthesize("style-001")
