"""配置与事件聚合、热键校验测试。"""

import ctypes
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest

from snapstep.config import Config, load_config, save_config
from snapstep.recorder import EventAggregator
from snapstep.ui.tray import DEFAULT_HOTKEY, TrayApp, safe_hotkey, validate_hotkey

# ---------- Config ----------


def test_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr("snapstep.config.config_path", lambda: tmp_path / "config.json")
    cfg = Config()
    cfg.api.base_url = "https://example.com/v1"
    cfg.api.protocol = "anthropic"
    cfg.privacy.privacy_mode = True
    save_config(cfg)

    loaded = load_config()
    assert loaded.api.base_url == "https://example.com/v1"
    assert loaded.api.protocol == "anthropic"
    assert loaded.privacy.privacy_mode is True
    assert loaded.hotkey == cfg.hotkey
    assert list(tmp_path.iterdir()) == [tmp_path / "config.json"]


def test_config_save_failure_preserves_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text('{"hotkey": "old"}', encoding="utf-8")
    monkeypatch.setattr("snapstep.config.config_path", lambda: path)

    def fail_replace(_source, _target):
        raise PermissionError("file is in use")

    monkeypatch.setattr("pathlib.Path.replace", fail_replace)
    cfg = Config()
    cfg.hotkey = "<ctrl>+<alt>+q"

    try:
        save_config(cfg)
    except PermissionError:
        pass
    else:
        raise AssertionError("save_config should report a failed replacement")

    assert path.read_text(encoding="utf-8") == '{"hotkey": "old"}'
    assert list(tmp_path.iterdir()) == [path]


def test_config_tolerant_load(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"hotkey": "<ctrl>+<f9>", "capture": {"filter_idle_clicks": True}}),
        encoding="utf-8",
    )
    monkeypatch.setattr("snapstep.config.config_path", lambda: path)
    cfg = load_config()
    assert cfg.hotkey == "<ctrl>+<f9>"
    assert cfg.capture.settle_max_ms == 1500  # 缺失字段走默认值（旧配置的 delay_ms 已废弃）
    assert cfg.capture.filter_idle_clicks is False


def test_config_corrupt_types_are_sanitized(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "hotkey": 42,
                "capture": {
                    "settle_max_ms": "slow",
                    "filter_idle_clicks": "yes",
                },
                "privacy": [],
                "api": {"protocol": "vendor-json", "language": "fr"},
                "export": {"format": "xps"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("snapstep.config.config_path", lambda: path)

    cfg = load_config()

    assert cfg.hotkey == Config().hotkey
    assert cfg.capture.settle_max_ms == 1500
    assert cfg.capture.filter_idle_clicks is False
    assert cfg.privacy.privacy_mode is False
    assert cfg.api.protocol == "openai"
    assert cfg.api.language == "zh"
    assert cfg.export.format == "html"


def test_config_non_object_root_falls_back_to_defaults(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text("[]", encoding="utf-8")
    monkeypatch.setattr("snapstep.config.config_path", lambda: path)
    assert load_config() == Config()


# ---------- EventAggregator ----------


def test_aggregator_clicks_and_typing():
    agg = EventAggregator()
    agg.begin_step(
        click_x=500,
        click_y=300,
        monitor={"left": 0, "top": 0, "width": 1920, "height": 1080},
        window_title="浏览器",
    )
    agg.append_text("关键词")
    agg.append_text("续写")
    agg.begin_step(click_x=600, click_y=400, monitor={"width": 1920, "height": 1080})
    agg.append_text("密码", is_secret=True)

    steps = agg.session.steps
    assert len(steps) == 2
    assert steps[0].typed_runs[0].text == "关键词续写"
    assert steps[0].window_title == "浏览器"
    assert steps[1].typed_runs[0].is_secret is True


def test_recorder_keeps_right_click_scroll_and_enter_actions(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Test window")

    recorder._on_click(10, 20, fake_pynput.mouse.Button.right, True)
    recorder._on_click(10, 20, fake_pynput.mouse.Button.right, False)
    recorder._on_click(10, 20, fake_pynput.mouse.Button.left, True)
    recorder._on_click(30, 40, fake_pynput.mouse.Button.left, False)
    recorder._on_scroll(10, 20, 0, -1)
    recorder._on_scroll(10, 20, 0, -2)
    recorder._on_key_press(fake_pynput.keyboard.Key.enter)

    assert [step.action for step in recorder.agg.session.steps] == [
        "right_click",
        "drag",
        "scroll_down",
        "press_enter",
    ]
    assert recorder.agg.session.steps[1].drag_end_x == 30
    assert recorder.agg.session.steps[2].action == "scroll_down"


def test_scroll_direction_change_starts_a_new_step(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    recorder._on_scroll(10, 20, 0, -1)
    recorder._on_scroll(10, 20, 0, 1)

    assert [step.action for step in recorder.agg.session.steps] == [
        "scroll_down",
        "scroll_up",
    ]


def test_double_left_click_is_one_double_click_step(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    for _ in range(2):
        recorder._on_click(10, 20, fake_pynput.mouse.Button.left, True)
        recorder._on_click(10, 20, fake_pynput.mouse.Button.left, False)

    assert [step.action for step in recorder.agg.session.steps] == ["double_click"]


def test_recorder_pause_ignores_actions_and_resume_records_again(
    monkeypatch, tmp_path, fake_pynput
):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Test window")

    recorder._on_click(10, 20, fake_pynput.mouse.Button.left, True)
    recorder._on_click(10, 20, fake_pynput.mouse.Button.left, False)
    recorder.pause()
    recorder._on_click(30, 40, fake_pynput.mouse.Button.left, True)
    recorder._on_click(30, 40, fake_pynput.mouse.Button.left, False)
    recorder._on_scroll(30, 40, 0, -1)
    recorder._on_key_press(fake_pynput.keyboard.Key.enter)

    assert len(recorder.agg.session.steps) == 1
    assert recorder.paused is True

    recorder.resume()
    recorder._on_key_press(fake_pynput.keyboard.Key.enter)
    assert [step.action for step in recorder.agg.session.steps] == [
        "left_click",
        "press_enter",
    ]


def test_recorder_records_shortcuts_without_treating_them_as_text(
    monkeypatch, tmp_path, fake_pynput
):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    recorder._on_key_press(fake_pynput.keyboard.Key.ctrl_l)
    recorder._on_key_press(fake_pynput.keyboard.alnum("s"))
    recorder._on_key_release(fake_pynput.keyboard.alnum("s"))
    recorder._on_key_release(fake_pynput.keyboard.Key.ctrl_l)
    recorder._on_key_press(fake_pynput.keyboard.Key.ctrl_l)
    recorder._on_key_press(fake_pynput.keyboard.Key.shift_l)
    recorder._on_key_press(fake_pynput.keyboard.alnum("p"))

    steps = recorder.agg.session.steps
    assert [step.action for step in steps] == ["shortcut", "shortcut"]
    assert [step.shortcut for step in steps] == ["Ctrl+S", "Ctrl+Shift+P"]
    assert all(not step.typed_runs for step in steps)


@pytest.mark.parametrize(
    "letter, expected",
    [
        ("s", "Ctrl+S"),
        ("a", "Ctrl+A"),
        ("c", "Ctrl+C"),
        ("v", "Ctrl+V"),
        ("z", "Ctrl+Z"),
        ("y", "Ctrl+Y"),
        ("x", "Ctrl+X"),
        ("f", "Ctrl+F"),
    ],
)
def test_windows_control_character_shortcuts_are_recorded_by_letter(
    monkeypatch, tmp_path, fake_pynput, letter, expected
):
    from snapstep.recorder import Recorder

    recorder = Recorder(Config(), out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")
    recorder._on_key_press(fake_pynput.keyboard.Key.ctrl_l)
    recorder._on_key_press(SimpleNamespace(char=chr(ord(letter) - 96), vk=ord(letter.upper())))

    assert recorder.agg.session.steps[0].shortcut == expected


def test_space_is_preserved_in_typed_text(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    recorder = Recorder(Config(), out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")
    recorder._on_key_press(fake_pynput.keyboard.Key.space)
    recorder._on_key_press(fake_pynput.keyboard.alnum("x"))
    recorder._flush_typing()

    assert recorder.agg.session.steps[0].typed_text() == " x"


def test_shift_letter_and_plain_typing_are_not_shortcuts(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    recorder._on_key_press(fake_pynput.keyboard.Key.shift_l)
    recorder._on_key_press(fake_pynput.keyboard.alnum("A"))
    recorder._on_key_release(fake_pynput.keyboard.alnum("A"))
    recorder._on_key_release(fake_pynput.keyboard.Key.shift_l)
    recorder._on_key_press(fake_pynput.keyboard.alnum("b"))
    recorder._on_key_release(fake_pynput.keyboard.alnum("b"))
    recorder._flush_typing()

    # 纯打字不产生快捷键步骤；文本作为键入内容留在步骤里
    assert all(step.action != "shortcut" for step in recorder.agg.session.steps)
    assert recorder.agg.session.steps[0].typed_text() == "Ab"


def test_shortcut_recording_can_be_disabled(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    cfg.capture.record_shortcuts = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    recorder._on_key_press(fake_pynput.keyboard.Key.ctrl_l)
    recorder._on_key_press(fake_pynput.keyboard.alnum("s"))
    recorder._flush_typing()

    assert [step.action for step in recorder.agg.session.steps if step.action == "shortcut"] == []


def test_long_pressing_a_combination_records_once(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    recorder._on_key_press(fake_pynput.keyboard.Key.ctrl_l)
    recorder._on_key_press(fake_pynput.keyboard.alnum("s"))
    recorder._on_key_press(fake_pynput.keyboard.alnum("s"))  # 系统重复
    recorder._on_key_press(fake_pynput.keyboard.alnum("s"))
    recorder._on_key_release(fake_pynput.keyboard.alnum("s"))
    recorder._on_key_release(fake_pynput.keyboard.Key.ctrl_l)

    assert [step.action for step in recorder.agg.session.steps] == ["shortcut"]


def test_snapstep_own_hotkeys_are_never_recorded(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")

    for letter in ("s", "p", "n"):  # 录制 / 暂停 / 备注热键
        for modifier in (fake_pynput.keyboard.Key.ctrl_l, fake_pynput.keyboard.Key.alt_l):
            recorder._on_key_press(modifier)
        recorder._on_key_press(fake_pynput.keyboard.alnum(letter))
        recorder._on_key_release(fake_pynput.keyboard.alnum(letter))
        recorder._on_key_release(fake_pynput.keyboard.Key.alt_l)
        recorder._on_key_release(fake_pynput.keyboard.Key.ctrl_l)

    assert recorder.agg.session.steps == []


def test_recorder_adds_pause_note(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    cfg = Config()
    cfg.privacy.privacy_mode = True
    cfg.capture.capture_control_names = False
    recorder = Recorder(cfg, out_dir=tmp_path)
    monkeypatch.setattr("snapstep.recorder.active_window_title", lambda: "Editor")
    recorder.pause()

    step = recorder.add_note("这里稍后在发布页确认权限")

    assert step is not None
    assert step.action == "note"
    assert step.title == "备注"
    assert step.description == "这里稍后在发布页确认权限"


def test_aggregator_typing_before_click_creates_step():
    agg = EventAggregator()
    agg.append_text("前置输入")
    assert len(agg.session.steps) == 1
    assert agg.session.steps[0].typed_text() == "前置输入"


def test_aggregator_secret_switch_creates_new_run():
    agg = EventAggregator()
    agg.begin_step(click_x=0, click_y=0, monitor={"width": 100, "height": 100})
    agg.append_text("user")
    agg.append_text("hunter2", is_secret=True)
    agg.append_text(" done")
    runs = agg.session.steps[0].typed_runs
    assert [r.is_secret for r in runs] == [False, True, False]
    assert runs[1].text == "hunter2"


def test_config_assigns_distinct_default_hotkeys():
    from snapstep.config import Config

    cfg = Config()
    assert len({cfg.hotkey, cfg.pause_hotkey, cfg.note_hotkey}) == 3
    assert validate_hotkey(cfg.hotkey)
    assert validate_hotkey(cfg.pause_hotkey)
    assert validate_hotkey(cfg.note_hotkey)


def test_hotkey_mapping_for_global_listener():
    from snapstep.hotkeys import hotkey_actions

    cfg = Config()
    config = type(cfg)(
        hotkey="<ctrl>+<alt>+s",
        pause_hotkey="<ctrl>+<alt>+p",
        note_hotkey="<ctrl>+<alt>+n",
    )
    mapping = hotkey_actions(config)
    assert mapping == {
        "<ctrl>+<alt>+s": "toggle",
        "<ctrl>+<alt>+p": "pause",
        "<ctrl>+<alt>+n": "note",
    }


def test_hotkey_mapping_drops_duplicates():
    from snapstep.hotkeys import hotkey_actions

    cfg = Config()
    cfg.pause_hotkey = cfg.hotkey  # 冲突：保留先注册的「开始/停止」
    mapping = hotkey_actions(cfg)
    assert mapping[cfg.hotkey] == "toggle"
    assert "pause" not in mapping.values()


# ---------- 热键校验 ----------


def test_validate_hotkey_accepts_good():
    assert validate_hotkey("<ctrl>+<alt>+s")
    assert validate_hotkey("<shift>+<f5>")
    assert validate_hotkey("<ctrl>+1")


def test_validate_hotkey_rejects_bad():
    assert not validate_hotkey("<ctrl>+<alt>+eval")
    assert not validate_hotkey("ctrl+s")  # 修饰键缺少尖括号
    assert not validate_hotkey("s")  # 单键无修饰
    assert not validate_hotkey("")
    assert not validate_hotkey("<f9>")  # 缺少修饰键
    assert not validate_hotkey(None)  # type: ignore[arg-type]


def test_safe_hotkey_fallback():
    assert safe_hotkey("<ctrl>+<alt>+q") == "<ctrl>+<alt>+q"
    assert safe_hotkey("import os") == DEFAULT_HOTKEY


def test_hotkey_conflict_starts_pynput_fallback(monkeypatch):
    starts = []

    class FakeListener:
        daemon = False

        def start(self):
            starts.append(True)

    pynput = ModuleType("pynput")
    pynput.keyboard = SimpleNamespace(GlobalHotKeys=lambda _mapping: FakeListener())
    monkeypatch.setitem(sys.modules, "pynput", pynput)

    tray = SimpleNamespace(config=Config(), _hotkey=None, _hotkey_extra=None, _hotkey_status="")
    tray._try_register_hotkey = lambda: False
    tray._start_extra_hotkeys = lambda: False
    tray._start_pynput_all = lambda: TrayApp._start_pynput_all(tray)
    tray._hotkey_fired = lambda: None
    tray._pause_hotkey_fired = lambda: None
    tray._note_hotkey_fired = lambda: None

    assert TrayApp._start_hotkey(tray) is True
    assert starts == [True]
    assert tray._hotkey is not None
    assert "备用监听器" in tray._hotkey_status


def test_windows_hotkey_registration_conflict_is_reported(monkeypatch):
    class FakeUser32:
        @staticmethod
        def RegisterHotKey(_window, _identifier, _modifiers, _key):
            return 0

    monkeypatch.setattr("snapstep.ui.tray.sys.platform", "win32")
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=FakeUser32()), raising=False)
    tray = SimpleNamespace(config=SimpleNamespace(hotkey="<ctrl>+<alt>+q"))

    assert TrayApp._try_register_hotkey(tray) is False


def test_selection_requires_moving_border(monkeypatch, tmp_path, fake_pynput):
    from PIL import Image, ImageDraw

    from snapstep.capture import ScreenCapture, SelectionProbe
    from snapstep.recorder import Recorder

    def frame(self, monitor):
        image = Image.new("RGB", (monitor["width"], monitor["height"]), "white")
        ImageDraw.Draw(image).rectangle((5, 5, image.width - 6, image.height - 6), outline="blue")
        return image

    assert not SelectionProbe.has_border(Image.new("RGB", (100, 100), "white"))
    monitor = dict(left=-800, top=0, width=800, height=600)
    monkeypatch.setattr(ScreenCapture, "monitor_for_point", lambda *args: monitor)
    monkeypatch.setattr(ScreenCapture, "grab_monitor", frame)
    recorder = Recorder(Config(), out_dir=tmp_path)
    monkeypatch.setattr(recorder, "_capture_step", lambda *args, **kwargs: None)
    button = fake_pynput.mouse.Button.left
    recorder._on_click(-50, 200, button, True)
    recorder._probe.sample(-100, 100)
    assert not recorder._probe.detected
    recorder._probe.sample(-170, 70)
    recorder._on_click(-170, 70, button, False)
    assert recorder.agg.session.steps[0].action == "select_rect"
    recorder.config.privacy.privacy_mode = True
    recorder._on_click(10, 10, button, True)
    assert recorder._probe is None
    recorder._on_click(100, 100, button, False)
    assert recorder.agg.session.steps[-1].action == "drag"


def test_scroll_and_double_click_boundaries(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder
    from snapstep.writer import TemplateWriter

    rec = Recorder(Config(), out_dir=tmp_path)
    monkeypatch.setattr(rec, "_capture_step", lambda *args, **kwargs: None)
    for title in ("A", "B"):
        monkeypatch.setattr("snapstep.recorder.active_window_title", lambda title=title: title)
        for pressed in [True, False]:
            rec._on_click(20, 20, fake_pynput.mouse.Button.left, pressed)
    for dx in (0, 1, 2, -1):
        rec._on_scroll(10, 10, dx, 0)
    rec.config.capture.filter_idle_clicks = True
    session = rec.finalize_session()
    assert [s.action for s in session.steps] == [
        "left_click",
        "left_click",
        "scroll_right",
        "scroll_left",
    ]
    TemplateWriter().write(session)
    assert "3 格" in session.steps[2].description


def test_secret_and_chinese_runs(monkeypatch, tmp_path, fake_pynput):
    from snapstep.recorder import Recorder

    rec = Recorder(Config(), out_dir=tmp_path)
    for text, secret in [("测试", False), ("fakepassword", True)]:
        monkeypatch.setattr(
            "snapstep.privacy.focused_control_is_password", lambda secret=secret: secret
        )
        for char in text:
            key = fake_pynput.keyboard.alnum(char)
            rec._on_key_press(key)
            rec._on_key_release(key)
        rec._flush_typing()
    step = rec.agg.session.steps[0]
    assert step.typed_text() == "测试"
    assert step.has_secret() and "fakepassword" not in repr(step)


def test_drag_probe_allows_one_frame_of_repaint_lag(monkeypatch):
    from PIL import Image, ImageDraw

    from snapstep.capture import ScreenCapture, SelectionProbe

    monitor = dict(left=0, top=0, width=800, height=600)
    monkeypatch.setattr(ScreenCapture, "monitor_for_point", lambda *args: monitor)

    def delayed_frame(self, region):
        image = Image.new("RGB", (region["width"], region["height"]), "white")
        previous = image.width - 11 - 40
        if previous:
            ImageDraw.Draw(image).rectangle((5, 5, previous + 5, previous + 5), outline="blue")
        return image

    monkeypatch.setattr(ScreenCapture, "grab_monitor", delayed_frame)
    probe = SelectionProbe(20, 20)
    probe.sample(60, 60)
    probe.sample(100, 100)
    assert not probe.detected
    probe.sample(140, 140)
    assert probe.detected


def test_record_committed_chinese_instead_of_composition(monkeypatch, tmp_path, fake_pynput):
    from snapstep.privacy import EditSnapshot, inserted_text
    from snapstep.recorder import Recorder

    rec = Recorder(Config(), out_dir=tmp_path)
    before = EditSnapshot((8, 12), "已有内容。")
    after = EditSnapshot((8, 12), "已有内容，你优化一下。")
    values = iter([before, after])
    monkeypatch.setattr("snapstep.privacy.focused_edit_snapshot", lambda: next(values))
    monkeypatch.setattr("snapstep.privacy.focused_control_is_password", lambda: False)
    for char in ",niyohuayx1":
        key = fake_pynput.keyboard.alnum(char)
        rec._on_key_press(key)
        rec._on_key_release(key)
    rec._flush_typing()
    assert rec.agg.session.steps[0].typed_text() == "，你优化一下"
    assert inserted_text(before, EditSnapshot((9, 13), "其他窗口")) is None
    assert "已有内容" not in repr(rec.agg.session)
