"""文案生成器与端点校验测试。"""

import pytest

from snapstep.models import Session, Step, TypedRun
from snapstep.writer import (
    AIWriter,
    TemplateWriter,
    WriterError,
    apply_copy,
    validate_endpoint,
)


def _demo_session() -> Session:
    session = Session()
    session.steps.append(
        Step(
            index=1,
            window_title="后台管理",
            click_x=960,
            click_y=130,
            monitor_width=1920,
            monitor_height=1080,
            typed_runs=[TypedRun(text="标题文字")],
        )
    )
    session.steps.append(
        Step(
            index=2,
            window_title="后台管理",
            click_x=400,
            click_y=600,
            monitor_width=1920,
            monitor_height=1080,
            typed_runs=[TypedRun(text="••••", is_secret=True)],
        )
    )
    return session


# ---------- TemplateWriter ----------

def test_template_writer_zh():
    session = _demo_session()
    apply_copy(session, TemplateWriter("zh"), None)
    assert session.title and "操作教程" in session.title
    assert "后台管理" in session.title
    assert len(session.steps) == 2
    assert "点击" in session.steps[0].description
    assert "标题文字" in session.steps[0].description
    assert "密码" in session.steps[1].description


def test_template_writer_en():
    session = _demo_session()
    TemplateWriter("en").write(session)
    assert "Guide" in session.title


def test_template_writer_describes_non_left_click_actions():
    session = Session(
        steps=[
            Step(index=1, action="right_click"),
            Step(index=2, action="scroll_down"),
            Step(index=3, action="double_click", control_name="项目文件"),
        ]
    )
    TemplateWriter().write(session)
    assert "右键点击" in session.steps[0].description
    assert "向下滚动" in session.steps[1].description
    assert "双击目标「项目文件」" in session.steps[2].description


def test_template_writer_respects_existing_copy():
    session = _demo_session()
    session.steps[0].title = "自定义标题"
    TemplateWriter("zh").write(session)
    assert session.steps[0].title == "自定义标题"


# ---------- AIWriter：JSON 解析与端点校验 ----------

def test_parse_json_plain_and_fenced():
    data = {"title": "t", "steps": []}
    assert AIWriter._parse_json('{"title": "t", "steps": []}') == data
    assert AIWriter._parse_json('```json\n{"title": "t", "steps": []}\n```') == data
    assert AIWriter._parse_json('前置说明 {"title": "t", "steps": []} 后缀') == data


def test_parse_json_rejects_garbage():
    with pytest.raises(WriterError):
        AIWriter._parse_json("完全不是 JSON")
    with pytest.raises(WriterError):
        AIWriter._parse_json("[1, 2, 3]")


def test_validate_endpoint_blocks_metadata_and_bad_scheme(monkeypatch):
    import snapstep.writer as writer_module

    monkeypatch.setattr(
        writer_module.socket,
        "getaddrinfo",
        lambda *_args: [
            (
                writer_module.socket.AF_INET,
                writer_module.socket.SOCK_STREAM,
                6,
                "",
                ("169.254.169.254", 0),
            )
        ],
    )
    with pytest.raises(WriterError):
        validate_endpoint("ftp://example.com/v1")
    with pytest.raises(WriterError):
        validate_endpoint("http://169.254.169.254/latest/meta-data")
    with pytest.raises(WriterError):
        validate_endpoint("not a url")


def test_validate_endpoint_allows_public_https_and_loopback(monkeypatch):
    import socket

    import snapstep.writer as writer_module

    monkeypatch.setattr(
        writer_module.socket,
        "getaddrinfo",
        lambda *_args: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.8", 0))],
    )
    validate_endpoint("https://api.deepseek.com/v1")
    monkeypatch.setattr(
        writer_module.socket,
        "getaddrinfo",
        lambda *_args: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))],
    )
    validate_endpoint("http://127.0.0.1:11434/v1")  # Ollama
    validate_endpoint("http://localhost:1234/v1")  # LM Studio


def test_validate_endpoint_rejects_plaintext_remote_key_and_userinfo(monkeypatch):
    import socket

    import snapstep.writer as writer_module

    monkeypatch.setattr(
        writer_module.socket,
        "getaddrinfo",
        lambda *_args: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.8", 0))],
    )
    with pytest.raises(WriterError, match="HTTPS"):
        validate_endpoint("http://api.example.com/v1")
    with pytest.raises(WriterError, match="用户名或密码"):
        validate_endpoint("https://user:pass@api.example.com/v1")


def test_ai_writer_overlays_copy_on_success(monkeypatch):
    session = _demo_session()
    writer = AIWriter("https://api.example.com/v1", "sk-test", "demo-model")

    def fake_chat(self, message):  # noqa: ARG001
        return (
            '{"title": "发布文章指南", "intro": "两步发布",'
            ' "steps": [{"title": "填写标题", "description": "在后台输入文章标题"},'
            ' {"title": "提交", "description": "点击提交按钮"}]}'
        )

    monkeypatch.setattr(AIWriter, "_chat", fake_chat)
    used = apply_copy(session, TemplateWriter("zh"), writer)
    assert used == "ai"
    assert session.title == "发布文章指南"
    assert session.steps[0].title == "填写标题"


def test_ai_writer_failure_falls_back_to_template(monkeypatch):
    session = _demo_session()
    writer = AIWriter("https://api.example.com/v1", "sk-test", "demo-model")

    def fake_chat(self, message):  # noqa: ARG001
        raise WriterError("boom")

    monkeypatch.setattr(AIWriter, "_chat", fake_chat)
    used = apply_copy(session, TemplateWriter("zh"), writer)
    assert used == "template"
    assert session.title and session.steps[0].title


def test_anthropic_protocol_uses_messages_api(monkeypatch):
    import json

    import snapstep.writer as writer_module

    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size=None):
            return json.dumps({"content": [{"type": "text", "text": "{}"}]}).encode()

    class FakeOpener:
        def open(self, request, timeout):
            seen["request"] = request
            seen["body"] = json.loads(request.data.decode())
            seen["timeout"] = timeout
            return FakeResponse()

    monkeypatch.setattr(writer_module, "validate_endpoint", lambda url: None)
    monkeypatch.setattr(writer_module, "_OPENER", FakeOpener())
    ai = AIWriter("https://example.com", "secret", "model", protocol="anthropic")

    assert ai._chat("{}") == "{}"
    assert seen["request"].full_url == "https://example.com/v1/messages"
    assert seen["request"].get_header("X-api-key") == "secret"
    assert seen["request"].get_header("Anthropic-version") == "2026-10-21"
    # 2026-10-21 版本下温度参数会导致 400，Anthropic 请求体里不能出现
    assert "temperature" not in seen["body"]


def test_openai_protocol_still_sends_temperature(monkeypatch):
    import json

    import snapstep.writer as writer_module

    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size=None):
            return json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode()

    class FakeOpener:
        def open(self, request, timeout):
            seen["body"] = json.loads(request.data.decode())
            return FakeResponse()

    monkeypatch.setattr(writer_module, "validate_endpoint", lambda url: None)
    monkeypatch.setattr(writer_module, "_OPENER", FakeOpener())
    ai = AIWriter("https://example.com/v1", "secret", "model", protocol="openai")

    assert ai._chat("{}") == "{}"
    assert seen["body"]["temperature"] == 0.3


def test_template_writer_describes_shortcuts_and_control_names():
    session = Session(
        steps=[
            Step(index=1, action="left_click", control_name="保存"),
            Step(index=2, action="shortcut", shortcut="Ctrl+Shift+P"),
        ]
    )
    TemplateWriter("zh").write(session)
    assert "「保存」" in session.steps[0].description
    assert "Ctrl+Shift+P" in session.steps[1].description


def test_apply_copy_falls_back_when_ai_reports_bad_shape(monkeypatch):
    session = _demo_session()
    writer = AIWriter("https://api.example.com/v1", "sk-test", "demo-model")

    def fake_chat(self, message):  # noqa: ARG001
        return '{"steps": "not-an-array"}'

    monkeypatch.setattr(AIWriter, "_chat", fake_chat)
    assert apply_copy(session, TemplateWriter("zh"), writer) == "template"


def test_legacy_taskbar_buttons_and_scroll_endpoints():
    session = Session(intro="共 6 个步骤，由 SnapStep 于 2026-12-18 录制生成。")
    for i, name in enumerate(("文件资源管理器 - 1 个运行窗口 已固定", "ChatGPT - 1 个运行窗口"), 1):
        session.steps.append(Step(index=i, action="left_click", window_title="SnapStep",
                                  control_name=name,
                                  description=f"在「SnapStep」中，左键点击「{name}」。"))
    for i, amount in enumerate((6, 6, 18), 3):
        session.steps.append(Step(index=i, action="scroll_down", window_title="Editor",
                                  title=f"步骤 {i}", screenshot=f"{i}.png", scroll_amount=amount,
                                  description=f"在「Editor」中，向下滚动 {amount} 格。"))
    session.steps.append(Step(index=6, action="scroll_down", description="自定义说明"))
    TemplateWriter().write(session)
    assert session.intro.startswith("共 5 个步骤")
    assert [step.description for step in session.steps[:2]] == [
        "左键点击「文件资源管理器」。", "左键点击「ChatGPT」。"]
    assert [step.screenshot for step in session.steps[2:4]] == ["3.png", "5.png"]
    assert "30 格" in session.steps[2].description
    assert session.steps[4].description == "自定义说明"
    previous = session.to_dict()
    TemplateWriter().write(session)
    assert session.to_dict() == previous


def test_scroll_boundaries():
    session = Session(steps=[
        Step(index=1, action="scroll_down", window_title="A", scroll_amount=1),
        Step(index=2, action="scroll_down", window_title="B", scroll_amount=2),
        Step(index=3, action="scroll_up", window_title="B", scroll_amount=3),
        Step(index=4, action="left_click"),
        Step(index=5, action="scroll_up", window_title="B", scroll_amount=4),
    ])
    TemplateWriter().write(session)
    assert len(session.steps) == 5
