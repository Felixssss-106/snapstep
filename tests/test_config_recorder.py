"""配置与事件聚合、热键校验测试。"""

import ctypes
import json
import sys
from types import ModuleType, SimpleNamespace

from snapstep.config import Config, load_config, save_config
from snapstep.recorder import EventAggregator
from snapstep.ui.tray import DEFAULT_HOTKEY, TrayApp, safe_hotkey, validate_hotkey

# ---------- Config ----------

def test_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr("snapstep.config.config_path", lambda: tmp_path / "config.json")
    cfg = Config()
    cfg.api.base_url = "https://example.com/v1"
    cfg.privacy.privacy_mode = True
    save_config(cfg)

    loaded = load_config()
    assert loaded.api.base_url == "https://example.com/v1"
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
    path.write_text(json.dumps({"hotkey": "<ctrl>+<f9>"}), encoding="utf-8")
    monkeypatch.setattr("snapstep.config.config_path", lambda: path)
    cfg = load_config()
    assert cfg.hotkey == "<ctrl>+<f9>"
    assert cfg.capture.settle_max_ms == 1500  # 缺失字段走默认值（旧配置的 delay_ms 已废弃）


# ---------- EventAggregator ----------

def test_aggregator_clicks_and_typing():
    agg = EventAggregator()
    agg.begin_step(
        click_x=500, click_y=300, monitor={"left": 0, "top": 0, "width": 1920, "height": 1080},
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

    tray = SimpleNamespace(
        _hotkey=None,
        _hotkey_status="",
        _try_register_hotkey=lambda: False,
        _hotkey_fired=lambda: None,
        config=SimpleNamespace(hotkey="<ctrl>+<alt>+q"),
    )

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
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=FakeUser32()))
    tray = SimpleNamespace(config=SimpleNamespace(hotkey="<ctrl>+<alt>+q"))

    assert TrayApp._try_register_hotkey(tray) is False
