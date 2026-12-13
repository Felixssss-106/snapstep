"""手动检查 GitHub Releases 中是否有更新。"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from . import __version__

LATEST_RELEASE_API = "https://api.github.com/repos/Felixssss-106/snapstep/releases/latest"
_VERSION_PATTERN = re.compile(r"^[vV]?(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?$")


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    release_url: str


def _version_key(value: str) -> tuple[int, int, int] | None:
    match = _VERSION_PATTERN.fullmatch(value.strip())
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def check_for_update() -> UpdateInfo | None:
    """返回比当前版本更新的正式 release，网络或响应异常时静默返回 None。"""
    request = urllib.request.Request(
        LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "SnapStep-update-check",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            release = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None

    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    tag = release.get("tag_name")
    release_url = release.get("html_url")
    if not isinstance(tag, str) or not isinstance(release_url, str):
        return None
    current_key = _version_key(__version__)
    latest_key = _version_key(tag)
    parsed_url = urlparse(release_url)
    if (
        current_key is None
        or latest_key is None
        or latest_key <= current_key
        or parsed_url.scheme != "https"
        or parsed_url.netloc.lower() != "github.com"
        or not parsed_url.path.startswith("/Felixssss-106/snapstep/releases/")
    ):
        return None
    return UpdateInfo(version=tag.lstrip("vV"), release_url=release_url)
