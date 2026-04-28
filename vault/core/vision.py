"""MiMo-v2-omni vision module — describe_image() pure function.

Calls Xiaomi MiMo-v2-omni to produce a structured JSON description of an
image.  Requires XIAOMI_API_KEY and XIAOMI_BASE_URL environment variables.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import httpx


_MIME_MAP: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

_PROMPT = """\
请分析这张图片，输出 JSON（不要包含 markdown 代码块），格式如下：
{
  "description": "中文描述，2-4句话，涵盖场景、人物、色调和用途",
  "tags": ["标签1", "标签2", "标签3"],
  "aspect": "横版|竖版|正方形",
  "dominant_colors": ["颜色1", "颜色2"]
}

只输出 JSON，不要有任何其他文字。"""


def describe_image(image_path: str | Path) -> dict:
    """Call MiMo-v2-omni Vision to describe *image_path*.

    Returns::

        {
            "description": "一间现代化会议室，8人围坐...",
            "tags": ["会议室", "商务", "团队"],
            "aspect": "横版",
            "dominant_colors": ["深蓝", "白色"]
        }

    Raises ``RuntimeError`` if the API key is missing or the request fails.
    """
    image_path = Path(image_path)

    api_key = os.environ.get("XIAOMI_API_KEY", "")
    if not api_key:
        raise RuntimeError("XIAOMI_API_KEY is not set. It is required for vault import.")

    base_url = os.environ.get("XIAOMI_BASE_URL", "https://token-plan-cn.xiaomimimo.com/v1").rstrip("/")
    model = os.environ.get("XIAOMI_MODEL", "mimo-v2-omni")

    mime = _MIME_MAP.get(image_path.suffix.lower(), "image/jpeg")
    b64_data = base64.b64encode(image_path.read_bytes()).decode()

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64_data}"},
                    },
                    {"type": "text", "text": _PROMPT},
                ],
            }
        ],
        "max_tokens": 512,
        "temperature": 0.1,
    }

    resp = httpx.post(
        f"{base_url}/chat/completions",
        json=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        timeout=60,
    )
    resp.raise_for_status()

    content = resp.json()["choices"][0]["message"]["content"].strip()

    # Strip markdown code fences if the model wraps output anyway
    if content.startswith("```"):
        lines = content.splitlines()
        # drop first line (```json or ```) and last line (```)
        inner = lines[1:] if lines[-1].strip() == "```" else lines[1:]
        if inner and inner[-1].strip() == "```":
            inner = inner[:-1]
        content = "\n".join(inner)

    return json.loads(content)
