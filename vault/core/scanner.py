"""YAML placeholder scanner — finds all image slots with a `placeholder` field."""

from __future__ import annotations

from typing import Any


def scan_placeholders(data: Any, path: str = "") -> list[tuple[str, str]]:
    """Recursively scan *data* for dicts that contain a ``placeholder`` key.

    Returns a list of ``(yaml_path, placeholder_text)`` tuples where *yaml_path*
    is a dot/bracket notation string (e.g. ``slides[0].blocks[1]``).
    """
    results: list[tuple[str, str]] = []

    if isinstance(data, dict):
        if "placeholder" in data:
            results.append((path, str(data["placeholder"])))
        else:
            for key, value in data.items():
                child_path = f"{path}.{key}" if path else key
                results.extend(scan_placeholders(value, child_path))
    elif isinstance(data, list):
        for i, item in enumerate(data):
            results.extend(scan_placeholders(item, f"{path}[{i}]"))

    return results


def inject_paths(data: Any, replacements: dict[str, str]) -> Any:
    """Return a deep copy of *data* with placeholder nodes replaced by path nodes.

    *replacements* maps *yaml_path* → absolute file path string.
    Each matched node has its ``placeholder`` key removed and a ``path`` key
    added in its place; all other keys (``fit``, ``aspectRatio``, etc.) are
    preserved unchanged.
    """
    return _inject(data, "", replacements)


def _inject(data: Any, path: str, replacements: dict[str, str]) -> Any:
    if isinstance(data, dict):
        if "placeholder" in data and path in replacements:
            node = {k: v for k, v in data.items() if k != "placeholder"}
            node["path"] = replacements[path]
            return node
        return {k: _inject(v, f"{path}.{k}" if path else k, replacements) for k, v in data.items()}
    if isinstance(data, list):
        return [_inject(item, f"{path}[{i}]", replacements) for i, item in enumerate(data)]
    return data
