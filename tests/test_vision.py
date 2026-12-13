"""AI 视觉读截图：把截图交给视觉模型，补出更准确的控件描述。"""

import json

from snapstep.cli import _build_demo_session, _render_demo_screenshots
from snapstep.vision import describe_step_image
from snapstep.writer import AIWriter


def _demo_step(tmp_path):
    session = _build_demo_session()
    _render_demo_screenshots(session, tmp_path)
    step = session.steps[0]
    return step, tmp_path / step.screenshot


def test_describe_uses_openai_image_payload(monkeypatch, tmp_path):
    _step, image = _demo_step(tmp_path)
    seen = {}

    def fake_post(self, url, body, headers):
        seen["url"] = url
        seen["body"] = json.loads(body.decode())
        seen["headers"] = headers
        return json.dumps({"choices": [{"message": {"content": "「保存」按钮"}}]}).encode()

    monkeypatch.setattr(AIWriter, "_post", fake_post)
    writer = AIWriter("https://api.example.com/v1", "k", "model")
    text = describe_step_image(writer, image, "left_click", "保存")
    assert text == "「保存」按钮"
    content = seen["body"]["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "temperature" in seen["body"]


def test_describe_uses_anthropic_image_block(monkeypatch, tmp_path):
    _step, image = _demo_step(tmp_path)
    seen = {}

    def fake_post(self, url, body, headers):
        seen["url"] = url
        seen["body"] = json.loads(body.decode())
        return json.dumps({"content": [{"type": "text", "text": "「确定」按钮"}]}).encode()

    monkeypatch.setattr(AIWriter, "_post", fake_post)
    writer = AIWriter("https://api.example.com", "k", "model", protocol="anthropic")
    text = describe_step_image(writer, image, "left_click", None)
    assert text == "「确定」按钮"
    content = seen["body"]["messages"][0]["content"]
    assert content[0]["type"] == "image"
    assert content[0]["source"]["type"] == "base64"
    assert "temperature" not in seen["body"]


def test_describe_returns_none_for_missing_or_unsupported_image(tmp_path):
    writer = AIWriter("https://api.example.com/v1", "k", "model")
    assert describe_step_image(writer, tmp_path / "missing.png", "left_click", None) is None
    gif = tmp_path / "a.gif"
    gif.write_bytes(b"GIF89a")
    assert describe_step_image(writer, gif, "left_click", None) is None


def test_describe_handles_api_failure_and_empty_answer(monkeypatch, tmp_path):
    from snapstep.writer import WriterError

    png = tmp_path / "shot.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")

    def failing_post(self, url, body, headers):
        raise WriterError("boom")

    monkeypatch.setattr(AIWriter, "_post", failing_post)
    writer = AIWriter("https://api.example.com/v1", "k", "model")
    assert describe_step_image(writer, png, "left_click", None) is None

    monkeypatch.setattr(
        AIWriter,
        "_post",
        lambda self, url, body, headers: b'{"choices":[{"message":{"content":""}}]}',
    )
    assert describe_step_image(writer, png, "left_click", None) is None
