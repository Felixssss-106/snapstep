"""Headless-friendly Qt defaults for unit tests."""

import os
import sys
from types import ModuleType, SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def fake_pynput(monkeypatch):
    # 模拟按键不会写入系统当前的焦点控件，测试按需提供配套的输入快照。
    monkeypatch.setattr("snapstep.privacy.focused_edit_snapshot", lambda: None)
    monkeypatch.setattr("snapstep.privacy.focused_control_is_password", lambda: False)
    keyboard = ModuleType("pynput.keyboard")
    keys = SimpleNamespace(
        left=object(),
        right=object(),
        middle=object(),
        enter=object(),
        tab=object(),
        esc=object(),
        up=object(),
        down=object(),
        delete=object(),
        home=object(),
        end=object(),
        page_up=object(),
        page_down=object(),
        space=object(),
        shift=object(),
        ctrl=object(),
        alt=object(),
        cmd=object(),
        shift_l=object(),
        ctrl_l=object(),
        alt_l=object(),
        cmd_l=object(),
        shift_r=object(),
        ctrl_r=object(),
        alt_r=object(),
        cmd_r=object(),
        backspace=object(),
    )
    keyboard.Key = keys
    keyboard.Listener = object
    keyboard.GlobalHotKeys = lambda _mapping: SimpleNamespace(start=lambda: None)
    keyboard.alnum = lambda char: SimpleNamespace(char=char, name=None)
    mouse = ModuleType("pynput.mouse")
    mouse.Button = SimpleNamespace(left=keys.left, right=keys.right, middle=keys.middle)
    mouse.Listener = object
    mouse.Controller = lambda: SimpleNamespace(position=(100, 200))
    pynput = ModuleType("pynput")
    pynput.keyboard = keyboard
    pynput.mouse = mouse
    monkeypatch.setitem(sys.modules, "pynput", pynput)
    monkeypatch.setitem(sys.modules, "pynput.keyboard", keyboard)
    monkeypatch.setitem(sys.modules, "pynput.mouse", mouse)
    return SimpleNamespace(keyboard=keyboard, mouse=mouse)
