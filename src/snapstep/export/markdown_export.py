"""Markdown 导出。"""

from __future__ import annotations

import os
from html import escape
from pathlib import Path

from ..models import Session


def _inline_code(text: str) -> str:
    cleaned = text.replace("`", chr(39)).replace("\r", "").replace("\n", r"\n")
    return f"`{cleaned}`"


def _text(value: str) -> str:
    """避免用户文案中的原始 HTML 被 Markdown 渲染器执行。"""
    return escape(value, quote=False)


def export_markdown(
    session: Session, images: dict[int, Path], out_dir: Path
) -> Path:
    lines = [f"# {_text(session.title or '操作教程')}", ""]
    if session.intro:
        lines += [_text(session.intro), ""]
    for step in session.steps:
        title = _text(step.title or f"步骤 {step.index}")
        lines += [f"## {step.index}. {title}", ""]
        if step.description:
            lines += [_text(step.description).replace("\n", "  \n"), ""]
        typed = step.typed_text()
        if typed:
            lines += [f"输入：{_inline_code(typed)}", ""]
        if step.has_secret():
            lines += ["（本步包含密码输入，内容已隐藏）", ""]
        img = images.get(step.index)
        if img:
            rel = Path(os.path.relpath(img, out_dir)).as_posix()
            lines += [f"![步骤 {step.index} 截图]({rel})", ""]
    path = out_dir / "guide.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
