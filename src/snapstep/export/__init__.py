"""导出器包：Markdown / HTML / Word / PDF + 标注图准备。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from ..log import log_error
from ..models import Session
from ..redact import mask_sensitive

FORMATS = ("md", "html", "docx", "pdf")


def _display_text(value: str | None, *, redact: bool) -> str:
    """导出前统一走打码；同时剥掉模板里不该出现在成品中的控制字符。"""
    if not value:
        return ""
    return mask_sensitive(value) if redact else value


def redacted_session(session: Session, *, redact: bool) -> Session:
    """返回用于导出的会话副本；redact=True 时把敏感文本替换为掩码。

    副本共享截图路径（不做深拷贝），避免为导出复制整个会话目录。
    """
    if not redact:
        return session
    from dataclasses import replace

    copy = replace(
        session,
        title=_display_text(session.title, redact=True) or None,
        intro=_display_text(session.intro, redact=True) or None,
    )
    copy.steps = [
        replace(
            step,
            title=_display_text(step.title, redact=True) or None,
            description=_display_text(step.description, redact=True) or None,
            control_name=_display_text(step.control_name, redact=True) or None,
            typed_runs=[
                replace(run, text=_display_text(run.text, redact=True))
                for run in step.typed_runs
            ],
        )
        for step in session.steps
    ]
    return copy


def prepare_images(
    session: Session, session_dir: Path, out_dir: Path
) -> dict[int, Path]:
    """为每一步生成带点击高亮和序号徽章的标注图。

    返回 {step.index: 标注图路径}；没有截图或原始文件缺失的步骤跳过。
    """
    from ..capture import annotate

    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    mapping: dict[int, Path] = {}
    pointer_actions = {
        "click",
        "left_click",
        "right_click",
        "middle_click",
        "drag",
        "scroll_up",
        "scroll_down",
        "scroll_left",
        "scroll_right",
    }
    resolved_session_dir = session_dir.resolve()
    for step in session.steps:
        if not step.screenshot:
            continue
        raw = (session_dir / step.screenshot).resolve()
        if not raw.is_relative_to(resolved_session_dir) or not raw.is_file():
            log_error(f"export: screenshot escapes session directory: {step.screenshot}")
            continue
        try:
            with Image.open(raw) as opened:
                if step.action in pointer_actions:
                    annotated = annotate(opened, step.rel_x, step.rel_y, step.index)
                else:
                    annotated = opened.convert("RGB")
            path = images_dir / f"step-{step.index:02d}.png"
            annotated.save(path, format="PNG")
        except OSError as exc:
            log_error(f"export: skipped unreadable screenshot {raw}: {exc}")
            continue
        mapping[step.index] = path
    return mapping


def export_session(
    session: Session,
    session_dir: Path,
    fmt: str,
    out_dir: Path | None = None,
    embed_images: bool = True,
    redact: bool = False,
    team: str = "",
    template_dir: str = "",
) -> list[Path]:
    """把 Session 导出为指定格式（fmt=all 时导出全部支持的格式）。"""
    from .docx_export import export_docx
    from .html_export import export_html
    from .markdown_export import export_markdown
    from .pdf_export import export_pdf

    out_dir = out_dir or session_dir / "export"
    out_dir.mkdir(parents=True, exist_ok=True)
    fmts = list(FORMATS) if fmt == "all" else [fmt]
    unknown = set(fmts) - set(FORMATS)
    if unknown:
        raise ValueError(f"未知导出格式：{'、'.join(sorted(unknown))}（支持 {FORMATS}）")

    exportable = redacted_session(session, redact=redact)
    images = prepare_images(exportable, session_dir, out_dir)
    results: list[Path] = []
    for f in fmts:
        if f == "md":
            results.append(export_markdown(exportable, images, out_dir))
        elif f == "html":
            results.append(
                export_html(
                    exportable,
                    images,
                    out_dir,
                    embed_images,
                    team=team,
                    template_dir=template_dir,
                )
            )
        elif f == "docx":
            results.append(export_docx(exportable, images, out_dir))
        elif f == "pdf":
            results.append(export_pdf(exportable, images, out_dir))
    return results
