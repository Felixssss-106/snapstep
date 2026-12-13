"""隐私处理：密码框检测（尽力而为）。

通过 Windows UI Automation 询问「当前焦点控件是否为密码框」。
任何失败（非 Windows、被策略阻止、控件树异常）都返回 False，
绝不因为隐私检测而中断录制本身。
"""

from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class ControlInfo:
    name: str | None = None
    control_type: str | None = None
    is_password: bool = False


def _describe_control(ctrl) -> ControlInfo:
    if ctrl is None:
        return ControlInfo()
    name = str(getattr(ctrl, "Name", "") or "").strip()[:160] or None
    control_type = str(getattr(ctrl, "ControlTypeName", "") or "").strip()[:80] or None
    is_password = bool(getattr(ctrl, "IsPassword", False)) or (
        "password" in (getattr(ctrl, "ClassName", "") or "").lower()
    )
    return ControlInfo(name=name, control_type=control_type, is_password=is_password)


def focused_control_info() -> ControlInfo:
    if sys.platform != "win32":
        return ControlInfo()
    try:
        import uiautomation as auto

        return _describe_control(auto.GetFocusedControl())
    except Exception:
        return ControlInfo()


def control_info_at_point(x: int, y: int) -> ControlInfo:
    if sys.platform != "win32":
        return ControlInfo()
    try:
        import uiautomation as auto

        return _describe_control(auto.ControlFromPoint(x, y))
    except Exception:
        return ControlInfo()


def focused_control_is_password() -> bool:
    return focused_control_info().is_password
