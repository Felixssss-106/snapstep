"""模型层测试：Session/Step 序列化与脱敏。"""

from snapstep.models import Session, Step, TypedRun


def test_step_typed_text_and_secret():
    step = Step(
        typed_runs=[
            TypedRun(text="操作手册", is_secret=False),
            TypedRun(text="••••", is_secret=True),
            TypedRun(text=" 后续", is_secret=False),
        ]
    )
    assert step.typed_text() == "操作手册 后续"
    assert step.has_secret()


def test_rel_position():
    step = Step(click_x=960, click_y=540, monitor_width=1920, monitor_height=1080)
    assert step.rel_x == 0.5
    assert step.rel_y == 0.5


def test_session_roundtrip(tmp_path):
    session = Session()
    session.steps.append(
        Step(
            index=1,
            window_title="记事本",
            click_x=100,
            click_y=200,
            monitor_width=1920,
            monitor_height=1080,
            typed_runs=[TypedRun(text="hello")],
        )
    )
    session.save(tmp_path)
    loaded = Session.load(tmp_path)
    assert loaded.steps[0].window_title == "记事本"
    assert loaded.steps[0].typed_runs[0].text == "hello"
    assert loaded.steps[0].rel_x == 100 / 1920


def test_old_session_without_v03_fields_loads_and_is_not_mutated():
    raw = {
        "id": "legacy",
        "created_at": "2026-01-01T10:00:00",
        "title": "旧会话",
        "steps": [
            {
                "index": 1,
                "action": "left_click",
                "typed_runs": [{"text": "旧文本", "unknown": True}],
                "future_field": "ignored",
            }
        ],
    }

    session = Session.from_dict(raw)

    assert session.steps[0].shortcut is None
    assert session.steps[0].control_name is None
    assert session.steps[0].typed_runs[0].text == "旧文本"
    assert raw["steps"][0]["typed_runs"] == [{"text": "旧文本", "unknown": True}]


def test_session_save_failure_preserves_previous_session(tmp_path, monkeypatch):
    session = Session()
    session_path = tmp_path / "session.json"
    session_path.write_text('{"title": "旧内容"}', encoding="utf-8")

    def fail_replace(_source, _target):
        raise PermissionError("file is in use")

    monkeypatch.setattr("pathlib.Path.replace", fail_replace)
    try:
        session.save(tmp_path)
    except PermissionError:
        pass
    else:
        raise AssertionError("session.save should report a failed replacement")

    assert session_path.read_text(encoding="utf-8") == '{"title": "旧内容"}'
    assert list(tmp_path.iterdir()) == [session_path]
