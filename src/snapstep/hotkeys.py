"""快捷键串校验与默认值（不依赖 Qt，CLI 与设置窗口共用）。"""

from __future__ import annotations

import re

DEFAULT_HOTKEY = "<ctrl>+<alt>+s"
DEFAULT_PAUSE_HOTKEY = "<ctrl>+<alt>+p"
DEFAULT_NOTE_HOTKEY = "<ctrl>+<alt>+n"

# pynput 修饰键白名单：热键串只能由这些修饰键 + 单字符/F 键组成
_MODIFIER_TOKENS = {
    "ctrl", "ctrl_l", "ctrl_r",
    "alt", "alt_l", "alt_r", "alt_gr",
    "shift", "shift_l", "shift_r",
    "cmd", "cmd_l", "cmd_r",
    "option", "option_l", "option_r",
}
_FUNCTION_KEY_RE = re.compile(r"^f([1-9]|1[0-9]|2[0-4])$")


def validate_hotkey(spec: str) -> bool:
    """校验 pynput GlobalHotKeys 热键串（如 <ctrl>+<alt>+s）。

    配置文件里的字符串不可信：先白名单校验，再交给 pynput 解析。
    """
    if not isinstance(spec, str) or not spec:
        return False
    parts = spec.split("+")
    if len(parts) < 2:
        return False
    *modifiers, key = parts
    for mod in modifiers:
        if not (mod.startswith("<") and mod.endswith(">")):
            return False
        if mod[1:-1] not in _MODIFIER_TOKENS:
            return False
    if key.startswith("<") and key.endswith(">"):
        inner = key[1:-1].lower()
        return inner in _MODIFIER_TOKENS or _FUNCTION_KEY_RE.fullmatch(inner) is not None
    return len(key) == 1 and key.isalnum()


def safe_hotkey(spec: str, default: str = DEFAULT_HOTKEY) -> str:
    return spec if validate_hotkey(spec) else default


def display_hotkey(spec: str) -> str:
    """把 pynput 写法转成菜单提示用的 "Ctrl+Alt+S"；非法输入回退默认热键。"""
    combo = safe_hotkey(spec)
    labels = {
        "ctrl": "Ctrl", "ctrl_l": "Ctrl", "ctrl_r": "Ctrl",
        "alt": "Alt", "alt_l": "Alt", "alt_r": "Alt", "alt_gr": "AltGr",
        "shift": "Shift", "shift_l": "Shift", "shift_r": "Shift",
        "cmd": "Win", "cmd_l": "Win", "cmd_r": "Win",
        "option": "Alt", "option_l": "Alt", "option_r": "Alt",
    }
    out = []
    for part in combo.split("+"):
        if part.startswith("<") and part.endswith(">"):
            inner = part[1:-1]
            out.append(labels.get(inner, inner.upper() if inner.startswith("f") else inner))
        else:
            out.append(part.upper() if len(part) == 1 else part)
    return "+".join(out)


def hotkey_actions(config) -> dict[str, str]:
    """把配置里的三组热键映射成 pynput GlobalHotKeys 需要的 {热键串: 动作}。

    重复的组合键只保留先出现的动作（开始/停止 > 暂停 > 备注），
    避免同一个按键触发多个行为。
    """
    mapping: dict[str, str] = {}
    for action, spec in (
        ("toggle", getattr(config, "hotkey", DEFAULT_HOTKEY)),
        ("pause", getattr(config, "pause_hotkey", DEFAULT_PAUSE_HOTKEY)),
        ("note", getattr(config, "note_hotkey", DEFAULT_NOTE_HOTKEY)),
    ):
        combo = safe_hotkey(spec, DEFAULT_HOTKEY)
        if combo in mapping:
            continue
        mapping[combo] = action
    return mapping
