"""GitHub Releases 更新检查测试。"""

import json
from io import BytesIO

from snapstep import __version__
from snapstep.updates import check_for_update


def _response(tag: str, url: str | None = None):
    url = url or f"https://github.com/Felixssss-106/snapstep/releases/tag/{tag}"
    return BytesIO(
        json.dumps(
            {
                "tag_name": tag,
                "html_url": url,
                "draft": False,
                "prerelease": False,
            }
        ).encode("utf-8")
    )


def test_update_check_returns_newer_release(monkeypatch):
    monkeypatch.setattr(
        "snapstep.updates.urllib.request.urlopen",
        lambda _request, timeout: _response("v99.0.0"),
    )

    update = check_for_update()

    assert update is not None
    assert update.version == "99.0.0"
    assert update.release_url.endswith("v99.0.0")


def test_update_check_ignores_current_version_and_untrusted_urls(monkeypatch):
    monkeypatch.setattr(
        "snapstep.updates.urllib.request.urlopen",
        lambda _request, timeout: _response(f"v{__version__}"),
    )
    assert check_for_update() is None

    monkeypatch.setattr(
        "snapstep.updates.urllib.request.urlopen",
        lambda _request, timeout: _response("v99.0.0", "https://example.com/update"),
    )
    assert check_for_update() is None


def test_update_check_silently_handles_network_errors(monkeypatch):
    def fail(_request, timeout):
        raise TimeoutError("request timed out")

    monkeypatch.setattr("snapstep.updates.urllib.request.urlopen", fail)
    assert check_for_update() is None
