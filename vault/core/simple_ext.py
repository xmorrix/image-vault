"""Download and install sqlite simple tokenizer extension binaries."""

from __future__ import annotations

import platform
import shutil
import tempfile
import zipfile
from pathlib import Path

import httpx

DEFAULT_SIMPLE_EXT = Path.home() / ".config" / "image-vault" / "libsimple"

_RELEASE_URLS = {
    "android-arm64-v8a": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-android-arm64-v8a.zip",
    "android-x86_64": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-android-x86_64.zip",
    "ios-xcframework": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-ios-xcframework.zip",
    "linux-ubuntu-22.04": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-linux-ubuntu-22.04.zip",
    "linux-ubuntu-24.04-arm": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-linux-ubuntu-24.04-arm.zip",
    "linux-ubuntu-latest": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-linux-ubuntu-latest.zip",
    "ohos-arm64-v8a": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-ohos-arm64-v8a.zip",
    "osx-arm64": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-osx-arm64.zip",
    "osx-x64": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-osx-x64.zip",
    "windows-arm64": "https://github.com/wangfenjin/simple/releases/download/v0.7.1/libsimple-windows-arm64.zip",
}


def _normalize_machine(machine: str) -> str:
    m = machine.lower()
    if m in {"x86_64", "amd64"}:
        return "x86_64"
    if m in {"arm64", "aarch64"}:
        return "arm64"
    return m


def detect_simple_release_url(system: str | None = None, machine: str | None = None) -> str:
    """Return the best matching simple release URL for current host."""
    sys_name = (system or platform.system()).lower()
    cpu = _normalize_machine(machine or platform.machine())

    if sys_name == "darwin":
        if cpu == "arm64":
            return _RELEASE_URLS["osx-arm64"]
        if cpu == "x86_64":
            return _RELEASE_URLS["osx-x64"]
    elif sys_name == "linux":
        if cpu == "arm64":
            return _RELEASE_URLS["linux-ubuntu-24.04-arm"]
        if cpu == "x86_64":
            return _RELEASE_URLS["linux-ubuntu-latest"]
    elif sys_name == "windows":
        if cpu == "arm64":
            return _RELEASE_URLS["windows-arm64"]

    raise RuntimeError(f"No prebuilt libsimple package for platform: {sys_name}/{cpu}")


def _pick_library_member(members: list[str]) -> str:
    files = [m for m in members if not m.endswith("/")]
    preferred = [
        "libsimple.dylib",
        "libsimple.so",
        "libsimple.dll",
    ]

    lower_to_original = {m.lower(): m for m in files}
    for name in preferred:
        if name in lower_to_original:
            return lower_to_original[name]

    for m in files:
        lower = m.lower()
        if lower.endswith("/libsimple.dylib") or lower.endswith("/libsimple.so") or lower.endswith("/libsimple.dll"):
            return m

    raise RuntimeError("Downloaded archive does not contain libsimple dynamic library")


def install_simple_extension(url: str | None = None, target_base: Path | None = None) -> Path:
    """Download and install libsimple to ~/.config/image-vault/libsimple(.so/.dylib/.dll)."""
    release_url = url or detect_simple_release_url()
    base = (target_base or DEFAULT_SIMPLE_EXT).expanduser()
    base.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="image-vault-simple-") as tmp:
        zip_path = Path(tmp) / "libsimple.zip"

        with httpx.stream("GET", release_url, follow_redirects=True, timeout=60.0) as resp:
            resp.raise_for_status()
            with zip_path.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    if chunk:
                        fh.write(chunk)

        with zipfile.ZipFile(zip_path, "r") as zf:
            member = _pick_library_member(zf.namelist())
            suffix = Path(member).suffix.lower()
            if suffix not in {".so", ".dylib", ".dll"}:
                raise RuntimeError(f"Unsupported library suffix: {suffix}")

            out_path = base.with_suffix(suffix)
            with zf.open(member, "r") as src, out_path.open("wb") as dst:
                shutil.copyfileobj(src, dst)

    if out_path.suffix in {".so", ".dylib"}:
        out_path.chmod(0o755)

    return out_path
