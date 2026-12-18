"""generate_and_export 的增强：打码开关、视觉补控件名、讲解语音转写进文案。"""

import json

from snapstep.cli import _build_demo_session, _render_demo_screenshots, generate_and_export
from snapstep.config import Config


def _session_on_disk(tmp_path):
    session = _build_demo_session()
    session_dir = tmp_path / "sess"
    _render_demo_screenshots(session, session_dir)
    return session, session_dir


def test_export_masks_sensitive_text_by_default(tmp_path):
    session, session_dir = _session_on_disk(tmp_path)
    session.steps[0].description = "联系 13800138000"
    cfg = Config()

    _used, paths = generate_and_export(session, session_dir, cfg, fmt="md")

    text = paths[0].read_text(encoding="utf-8")
    assert "13800138000" not in text
    assert "[手机号已隐藏]" in text


def test_export_masking_can_be_turned_off(tmp_path):
    session, session_dir = _session_on_disk(tmp_path)
    session.steps[0].description = "联系 13800138000"
    cfg = Config()
    cfg.export.mask_sensitive = False

    _used, paths = generate_and_export(session, session_dir, cfg, fmt="md")

    assert "13800138000" in paths[0].read_text(encoding="utf-8")


def test_vision_fills_missing_control_name_only_when_enabled(tmp_path, monkeypatch):
    session, session_dir = _session_on_disk(tmp_path)
    cfg = Config()
    cfg.api.base_url = "https://api.example.com/v1"
    cfg.api.api_key = "k"
    cfg.api.model = "m"
    calls = []

    def fake_describe(writer, image_path, action, control_name):
        calls.append((action, control_name))
        return "「确认」按钮"

    monkeypatch.setattr("snapstep.vision.describe_step_image", fake_describe)

    used, _paths = generate_and_export(session, session_dir, cfg, fmt="md")

    assert used in ("ai", "template")
    assert calls == []  # 默认关闭，不上传截图
    assert all(step.control_name is None for step in session.steps)

    cfg.api.vision = True
    used, _paths = generate_and_export(session, session_dir, cfg, fmt="md")
    assert calls, "开启视觉后应逐步骤读取截图"
    assert session.steps[0].control_name == "「确认」按钮"


def test_no_ai_skips_vision_even_when_configured(tmp_path, monkeypatch):
    session, session_dir = _session_on_disk(tmp_path)
    cfg = Config()
    cfg.api.base_url = "https://api.example.com/v1"
    cfg.api.api_key = "configured-test-key"
    cfg.api.model = "m"
    cfg.api.vision = True
    calls = []
    monkeypatch.setattr(
        "snapstep.vision.describe_step_image",
        lambda *_args: calls.append(True),
    )

    generate_and_export(session, session_dir, cfg, fmt="md", use_ai=False)

    assert calls == []


def test_narration_file_is_fed_to_ai_writer(tmp_path, monkeypatch):
    session, session_dir = _session_on_disk(tmp_path)
    (session_dir / "narration.txt").write_text("先打开设置，再点保存", encoding="utf-8")
    cfg = Config()
    cfg.api.base_url = "https://api.example.com/v1"
    cfg.api.api_key = "k"
    cfg.api.model = "m"
    seen = {}

    def fake_chat(self, message):
        seen["message"] = message
        return '{"title": "t", "intro": "", "steps": []}'

    monkeypatch.setattr("snapstep.writer.AIWriter._chat", fake_chat)
    generate_and_export(session, session_dir, cfg, fmt="md")

    payload = json.loads(seen["message"])
    assert payload["narration"] == "先打开设置，再点保存"


def test_narration_falls_back_to_transcriber(tmp_path, monkeypatch):
    """没有手写 narration.txt 时，会话目录里的录音会被转写进讲解文本。"""
    session, session_dir = _session_on_disk(tmp_path)
    cfg = Config()

    class FakeTranscript:
        available = True
        text = "先打开设置页，再点击保存"
        turns = ["先打开设置页，再点击保存"]

    monkeypatch.setattr(
        "snapstep.transcribe.transcribe_session", lambda _dir, language="zh": FakeTranscript()
    )

    generate_and_export(session, session_dir, cfg, fmt="md")

    assert session.narration == "先打开设置页，再点击保存"
    assert "讲解：" in session.intro


def test_narration_file_wins_over_transcriber(tmp_path, monkeypatch):
    session, session_dir = _session_on_disk(tmp_path)
    (session_dir / "narration.txt").write_text("手写讲稿", encoding="utf-8")
    cfg = Config()

    called = []
    monkeypatch.setattr(
        "snapstep.transcribe.transcribe_session",
        lambda *_a, **_k: called.append(True),
    )

    generate_and_export(session, session_dir, cfg, fmt="md")

    assert called == []
    assert session.narration == "手写讲稿"


def test_team_signature_renders_in_html_footer(tmp_path):
    session, session_dir = _session_on_disk(tmp_path)
    cfg = Config()
    cfg.export.team = "某某科技 · 支持团队"

    _used, paths = generate_and_export(session, session_dir, cfg, fmt="html")

    html = next(p for p in paths if p.suffix == ".html").read_text(encoding="utf-8")
    assert "某某科技 · 支持团队" in html
    assert 'class="team"' in html


def test_custom_html_template_dir_is_used(tmp_path):
    session, session_dir = _session_on_disk(tmp_path)
    template_dir = tmp_path / "team-template"
    template_dir.mkdir()
    (template_dir / "guide.html.j2").write_text(
        "<html><body><h1>{{ title }}</h1>"
        "{% for s in steps %}<p>{{ s.index }} {{ s.title }}</p>{% endfor %}"
        "{% if team %}<footer>{{ team }}</footer>{% endif %}</body></html>",
        encoding="utf-8",
    )
    cfg = Config()
    cfg.export.team = "Team A"
    cfg.export.template = str(template_dir)

    _used, paths = generate_and_export(session, session_dir, cfg, fmt="html")

    html = next(p for p in paths if p.suffix == ".html").read_text(encoding="utf-8")
    assert "<h1>" in html
    assert "<footer>Team A</footer>" in html
    assert 'class="step"' not in html  # 说明没走内置模板


def test_missing_custom_template_falls_back_to_builtin(tmp_path):
    session, session_dir = _session_on_disk(tmp_path)
    cfg = Config()
    cfg.export.template = str(tmp_path / "does-not-exist")

    _used, paths = generate_and_export(session, session_dir, cfg, fmt="html")

    html = next(p for p in paths if p.suffix == ".html").read_text(encoding="utf-8")
    assert 'class="step"' in html


def test_custom_template_autoescapes_user_copy(tmp_path):
    session, session_dir = _session_on_disk(tmp_path)
    session.title = "<script>alert('x')</script>"
    template_dir = tmp_path / "team-template"
    template_dir.mkdir()
    (template_dir / "guide.html.j2").write_text("<h1>{{ title }}</h1>", encoding="utf-8")
    cfg = Config()
    cfg.export.template = str(template_dir)

    _used, paths = generate_and_export(session, session_dir, cfg, fmt="html")

    html = next(p for p in paths if p.suffix == ".html").read_text(encoding="utf-8")
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


def test_draft_copy_generates_editable_first_pass(tmp_path):
    """设计交接 6.2 方案 1：整理前预生成初稿，模板填满 title/description。"""
    from snapstep.cli import draft_copy

    session, session_dir = _session_on_disk(tmp_path)
    for step in session.steps:
        step.title = None
        step.description = None
    cfg = Config()

    used = draft_copy(session, session_dir, cfg)

    assert used == "template"
    assert all(step.title for step in session.steps)
    assert all(step.description for step in session.steps)


def test_draft_copy_keeps_user_edits_on_export(tmp_path):
    """整理窗口里改过的文案，导出时不会被再次生成的文案覆盖。"""
    from snapstep.cli import draft_copy

    session, session_dir = _session_on_disk(tmp_path)
    for step in session.steps:
        step.title = None
        step.description = None
    cfg = Config()
    draft_copy(session, session_dir, cfg)
    session.steps[0].title = "用户改过的标题"
    session.steps[0].description = "用户改过的说明"
    session.title = "用户改过的教程标题"

    generate_and_export(session, session_dir, cfg, fmt="md")

    assert session.steps[0].title == "用户改过的标题"
    assert session.steps[0].description == "用户改过的说明"
    md = next(p for p in (session_dir / "export").glob("*.md")).read_text(encoding="utf-8")
    assert "用户改过的教程标题" in md
