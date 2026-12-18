"""隐私处理：密码框检测（尽力而为）。

通过 Windows UI Automation 询问「当前焦点控件是否为密码框」。
任何失败（非 Windows、被策略阻止、控件树异常）都返回 False，
绝不因为隐私检测而中断录制本身。
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache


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


# uiautomation 共享一个 COM 客户端，必须让创建它的线程一直存活。
# 查询只返回不可变数据，不把控件或 Pattern 对象交给录制线程。
_automation = ThreadPoolExecutor(max_workers=1, thread_name_prefix="SnapStep-UIA")


@cache
def _automation_client():
    import uiautomation as auto

    auto.InitializeUIAutomationInCurrentThread()
    return auto


def _query(operation, fallback):
    if sys.platform != "win32":
        return fallback

    try:
        future = _automation.submit(lambda: operation(_automation_client()))
        try:
            return future.result(timeout=0.35)
        except TimeoutError:
            future.cancel()
            return fallback
    except Exception:
        return fallback


def focused_control_info() -> ControlInfo:
    return _query(lambda auto: _describe_control(auto.GetFocusedControl()), ControlInfo())


def control_info_at_point(x: int, y: int) -> ControlInfo:
    return _query(lambda auto: _describe_control(auto.ControlFromPoint(x, y)), ControlInfo())


def focused_control_is_password() -> bool:
    return focused_control_info().is_password


@dataclass(frozen=True)
class EditSnapshot:
    identity: tuple[int, ...]
    value: str


def focused_edit_snapshot() -> EditSnapshot | None:
    """仅在内存中比较同一可编辑控件，密码框和普通文档均跳过。"""
    return _query(_read_edit, None)


def _read_edit(auto) -> EditSnapshot | None:
    ctrl = auto.GetFocusedControl()
    if ctrl is None or ctrl.ControlTypeName != "EditControl":
        return None
    if ctrl.IsPassword or "password" in (ctrl.ClassName or "").lower():
        return None
    runtime = tuple(ctrl.GetRuntimeId())
    if not runtime:
        return None
    pattern = ctrl.GetPattern(auto.PatternId.ValuePattern)
    if pattern is not None:
        if pattern.IsReadOnly:
            return None
        value = pattern.Value
    else:
        pattern = ctrl.GetPattern(auto.PatternId.TextPattern)
        if pattern is None:
            return None
        value = pattern.DocumentRange.GetText(16385)
    if value is None or len(value) > 16384:
        return None
    return EditSnapshot((ctrl.ProcessId, *runtime), value)


def inserted_text(before: EditSnapshot, after: EditSnapshot | None) -> str | None:
    """去掉相同的前后缀，仅返回本次输入新增或替换的部分。"""
    if after is None or before.identity != after.identity:
        return None
    old, new = before.value, after.value
    limit = min(len(old), len(new))
    start = 0
    while start < limit and old[start] == new[start]:
        start += 1
    tail = 0
    while tail < limit - start and old[-1 - tail] == new[-1 - tail]:
        tail += 1
    return new[start:len(new) - tail]
