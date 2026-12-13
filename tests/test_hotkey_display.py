"""快捷键展示文本（菜单提示用）。"""

from snapstep.hotkeys import display_hotkey


def test_display_hotkey_parses_pynput_specs():
    assert display_hotkey("<ctrl>+<alt>+s") == "Ctrl+Alt+S"
    assert display_hotkey("<shift>+<f5>") == "Shift+F5"
    assert display_hotkey("<cmd>+<alt>+<ctrl>+p") == "Win+Alt+Ctrl+P"


def test_display_hotkey_falls_back_for_invalid_specs():
    assert display_hotkey("not a hotkey") == "Ctrl+Alt+S"
    assert display_hotkey("") == "Ctrl+Alt+S"
