"""Tests for vault/core/vision.py (mocked OpenAI SDK client)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from vault.core.vision import describe_image


@pytest.fixture()
def sample_image(tmp_path: Path) -> Path:
    img = tmp_path / "test.png"
    # Minimal PNG bytes
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    return img


def test_describe_image_success(sample_image: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XIAOMI_API_KEY", "test-key")
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("XIAOMI_MODEL", "mimo-v2-omni")

    expected = {
        "description": "一间现代会议室",
        "tags": ["会议室", "商务"],
        "aspect": "横版",
        "dominant_colors": ["白色", "蓝色"],
    }

    mock_resp = MagicMock()
    mock_resp.choices = [MagicMock(message=MagicMock(content=json.dumps(expected)))]

    with patch("vault.core.vision.OpenAI") as mock_openai:
        mock_client = mock_openai.return_value
        mock_client.chat.completions.create.return_value = mock_resp
        result = describe_image(sample_image)

    assert result["description"] == "一间现代会议室"
    assert "会议室" in result["tags"]
    mock_openai.assert_called_once_with(api_key="test-key", base_url="https://example.com/v1", timeout=60.0)


def test_describe_image_strips_markdown_fence(sample_image: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XIAOMI_API_KEY", "test-key")
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com/v1")

    payload_json = json.dumps({"description": "desc", "tags": ["tag1"], "aspect": "横版", "dominant_colors": []})
    fenced = f"```json\n{payload_json}\n```"

    mock_resp = MagicMock()
    mock_resp.choices = [MagicMock(message=MagicMock(content=fenced))]

    with patch("vault.core.vision.OpenAI") as mock_openai:
        mock_client = mock_openai.return_value
        mock_client.chat.completions.create.return_value = mock_resp
        result = describe_image(sample_image)

    assert result["description"] == "desc"


def test_describe_image_missing_api_key(sample_image: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XIAOMI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="XIAOMI_API_KEY"):
        describe_image(sample_image)


def test_describe_image_encodes_base64(sample_image: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XIAOMI_API_KEY", "test-key")
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com/v1")

    expected = {"description": "x", "tags": [], "aspect": "横版", "dominant_colors": []}
    mock_resp = MagicMock()
    mock_resp.choices = [MagicMock(message=MagicMock(content=json.dumps(expected)))]

    with patch("vault.core.vision.OpenAI") as mock_openai:
        mock_client = mock_openai.return_value
        mock_client.chat.completions.create.return_value = mock_resp
        describe_image(sample_image)

    # The image_url in the payload should be base64 data URI
    payload = mock_client.chat.completions.create.call_args.kwargs
    image_url = payload["messages"][0]["content"][0]["image_url"]["url"]
    assert image_url.startswith("data:image/png;base64,")

    # Verify base64 decodes to the original bytes
    b64_part = image_url.split(",", 1)[1]
    decoded = base64.b64decode(b64_part)
    assert decoded == sample_image.read_bytes()
