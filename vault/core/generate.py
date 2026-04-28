"""Image generation abstraction — fal.ai (default) or OpenAI direct."""

from __future__ import annotations

import hashlib
import os
import time
import urllib.request
from pathlib import Path
from typing import Literal, cast

import fal_client
from openai import OpenAI

SizeType = Literal["auto", "1024x1024", "1536x1024", "1024x1536", "256x256", "512x512", "1792x1024", "1024x1792"]


def _prompt_hash(prompt: str) -> str:
    return hashlib.md5(prompt.encode()).hexdigest()[:8]


def generate_image(
    prompt: str, output_dir: Path, size: str = "1792x1024", model: str | None = None, provider: str = "fal", retries: int = 3
) -> dict:
    """
    Generate an image and save it to *output_dir*.

    Returns a dict with keys: file, model, width, height, prompt_hash.
    """
    model = model or os.environ.get("FAL_MODEL", "fal-ai/flux-2/klein/9b")

    if provider == "fal":
        return _generate_fal(prompt, output_dir, size, model, retries)
    elif provider == "openai":
        return _generate_openai(prompt, output_dir, cast(SizeType, size), retries)
    else:
        raise ValueError(f"Unknown provider: {provider!r}")


# ---------------------------------------------------------------------------
# fal.ai provider
# ---------------------------------------------------------------------------


def _generate_fal(prompt: str, output_dir: Path, size: str, model: str, retries: int) -> dict:

    width, height = _parse_size(size)
    args: dict = {
        "prompt": prompt,
        "image_size": {"width": width, "height": height},
        "num_images": 1,
        "output_format": "png",
    }

    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            result = fal_client.subscribe(model, arguments=args)
            break
        except Exception as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(2**attempt)
    else:
        raise RuntimeError(f"fal.ai generation failed after {retries} retries: {last_err}")

    image_url = result["images"][0]["url"]
    ph = _prompt_hash(prompt)
    dest = output_dir / f"img_{ph}_{int(time.time())}.png"
    urllib.request.urlretrieve(image_url, dest)  # noqa: S310

    return {
        "file": str(dest),
        "model": model,
        "width": width,
        "height": height,
        "prompt_hash": ph,
    }


# ---------------------------------------------------------------------------
# OpenAI direct provider (fallback)
# ---------------------------------------------------------------------------


def _generate_openai(prompt: str, output_dir: Path, size: SizeType, retries: int) -> dict:

    client = OpenAI()
    valid_sizes = {"1024x1024", "1792x1024", "1024x1792"}
    if size not in valid_sizes:
        size = "1792x1024"

    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            response = client.images.generate(model="gpt-image-2", prompt=prompt, size=size, response_format="url", n=1)
            break
        except Exception as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(2**attempt)
    else:
        raise RuntimeError(f"OpenAI generation failed after {retries} retries: {last_err}")

    if not response.data or not response.data[0].url:
        raise RuntimeError("OpenAI generation failed: no image URL in response")

    image_url = response.data[0].url
    ph = _prompt_hash(prompt)
    dest = output_dir / f"img_{ph}_{int(time.time())}.png"
    urllib.request.urlretrieve(image_url, dest)  # noqa: S310

    w, h = _parse_size(size)
    return {"file": str(dest), "model": "gpt-image-2", "width": w, "height": h, "prompt_hash": ph}


def _parse_size(size: str) -> tuple[int, int]:
    try:
        w, h = size.lower().split("x")
        return int(w), int(h)
    except Exception:
        return 1792, 1024
