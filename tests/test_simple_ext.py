"""Tests for simple extension downloader helpers."""

from __future__ import annotations

import pytest

from vault.core.simple_ext import detect_simple_release_url


def test_detect_simple_release_url_darwin_arm64() -> None:
    url = detect_simple_release_url(system="darwin", machine="arm64")
    assert url.endswith("libsimple-osx-arm64.zip")


def test_detect_simple_release_url_darwin_x64() -> None:
    url = detect_simple_release_url(system="Darwin", machine="x86_64")
    assert url.endswith("libsimple-osx-x64.zip")


def test_detect_simple_release_url_linux_x64() -> None:
    url = detect_simple_release_url(system="linux", machine="amd64")
    assert url.endswith("libsimple-linux-ubuntu-latest.zip")


def test_detect_simple_release_url_linux_arm64() -> None:
    url = detect_simple_release_url(system="linux", machine="aarch64")
    assert url.endswith("libsimple-linux-ubuntu-24.04-arm.zip")


def test_detect_simple_release_url_unsupported() -> None:
    with pytest.raises(RuntimeError):
        detect_simple_release_url(system="windows", machine="x86_64")
