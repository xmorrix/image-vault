"""Tests for vault/core/scanner.py."""

from __future__ import annotations

import pytest

from vault.core.scanner import inject_paths, scan_placeholders


# ---------------------------------------------------------------------------
# scan_placeholders
# ---------------------------------------------------------------------------


def test_scan_top_level_placeholder() -> None:
    data = {"image": {"placeholder": "a sunny beach"}}
    result = scan_placeholders(data)
    assert result == [("image", "a sunny beach")]


def test_scan_nested_slides() -> None:
    data = {
        "slides": [
            {
                "heroImage": {"placeholder": "hero placeholder"},
                "title": "slide 1",
            },
            {
                "image": {"placeholder": "slide 2 image"},
            },
        ]
    }
    result = scan_placeholders(data)
    paths = [p for p, _ in result]
    assert "slides[0].heroImage" in paths
    assert "slides[1].image" in paths
    assert len(result) == 2


def test_scan_items_nested() -> None:
    data = {
        "slides": [
            {
                "items": [
                    {"image": {"placeholder": "item image 1"}},
                    {"image": {"placeholder": "item image 2"}},
                ]
            }
        ]
    }
    result = scan_placeholders(data)
    assert len(result) == 2
    assert result[0][0] == "slides[0].items[0].image"
    assert result[1][0] == "slides[0].items[1].image"


def test_scan_blocks() -> None:
    """Covers the PLAN.md example with blocks array."""
    data = {
        "slides": [
            {
                "blocks": [
                    {"type": "text", "content": "hello"},
                    {"type": "image", "placeholder": "会议室照片", "aspectRatio": "16:9"},
                ]
            }
        ]
    }
    result = scan_placeholders(data)
    assert len(result) == 1
    path, text = result[0]
    assert path == "slides[0].blocks[1]"
    assert text == "会议室照片"


def test_scan_no_placeholders() -> None:
    data = {"slides": [{"title": "no images here"}]}
    assert scan_placeholders(data) == []


def test_scan_empty() -> None:
    assert scan_placeholders({}) == []
    assert scan_placeholders([]) == []


# ---------------------------------------------------------------------------
# inject_paths
# ---------------------------------------------------------------------------


def test_inject_replaces_placeholder() -> None:
    data = {"image": {"placeholder": "a sunny beach", "fit": "cover"}}
    result = inject_paths(data, {"image": "/vault/images/img_abc.png"})
    assert result["image"]["path"] == "/vault/images/img_abc.png"
    assert "placeholder" not in result["image"]
    assert result["image"]["fit"] == "cover"


def test_inject_nested() -> None:
    data = {
        "slides": [
            {"heroImage": {"placeholder": "hero"}},
        ]
    }
    result = inject_paths(data, {"slides[0].heroImage": "/path/to/hero.png"})
    assert result["slides"][0]["heroImage"]["path"] == "/path/to/hero.png"
    assert "placeholder" not in result["slides"][0]["heroImage"]


def test_inject_partial_replacement() -> None:
    """Only placeholders with a matching key in replacements are replaced."""
    data = {
        "a": {"placeholder": "will be replaced"},
        "b": {"placeholder": "will NOT be replaced"},
    }
    result = inject_paths(data, {"a": "/path/a.png"})
    assert result["a"]["path"] == "/path/a.png"
    # b still has placeholder (no replacement provided)
    assert result["b"].get("placeholder") == "will NOT be replaced"


def test_inject_preserves_non_image_keys() -> None:
    data = {"title": "My Slide", "image": {"placeholder": "desc", "aspectRatio": "16:9", "w": 4.8}}
    result = inject_paths(data, {"image": "/img.png"})
    assert result["title"] == "My Slide"
    assert result["image"]["aspectRatio"] == "16:9"
    assert result["image"]["w"] == 4.8
