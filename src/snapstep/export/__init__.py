"""导出器包：Markdown / HTML / Word / PDF + 标注图准备。"""

from __future__ import annotations

import re
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from ..i18n import tr
from ..log import log_error
from ..models import Session
from ..redact import mask_sensitive

_publish_lock = threading.Lock()
FORMATS = ("md", "html", "docx", "pdf")


class ExportError(RuntimeError):
    """导出部分格式失败，同时保留已经成功生成的文件路径。"""

    def __init__(self, failures: dict[str, Exception], paths: list[Path]):
        self.failures = failures
        self.paths = paths
        details = "；".join(f"{fmt}: {error}" for fmt, error in failures.items())
        super().__init__(tr("部分格式导出失败（{details}）", details=details))


def _display_text(value: str | None, *, redact: bool) -> str:
    """导出前统一走打码；同时剥掉模板里不该出现在成品中的控制字符。"""
    if not value:
        return ""
    text = mask_sensitive(value) if redact else value
    modifiers = r"(?:(?:Ctrl|Alt|Shift|Win)\+)+"
    text = re.sub(
        modifiers + r"[\x01-\x1a]",
        lambda match: match.group()[:-1] + chr(ord(match.group()[-1]) + 64),
        text,
    )
    return "".join(
        char
        for char in text
        if char in "\t\n\r"
        or 0x20 <= ord(char) <= 0xD7FF
        or 0xE000 <= ord(char) <= 0xFFFD
        or 0x10000 <= ord(char) <= 0x10FFFF
    )


def redacted_session(session: Session, *, redact: bool) -> Session:
    """返回用于导出的会话副本；redact=True 时把敏感文本替换为掩码。

    副本共享截图路径（不做深拷贝），避免为导出复制整个会话目录。
    """
    from dataclasses import replace

    copy = replace(
        session,
        title=_display_text(session.title, redact=redact) or None,
        intro=_display_text(session.intro, redact=redact) or None,
    )
    copy.steps = [
        replace(
            step,
            title=_display_text(step.title, redact=redact) or None,
            description=_display_text(step.description, redact=redact) or None,
            control_name=_display_text(step.control_name, redact=redact) or None,
            typed_runs=[
                replace(run, text=_display_text(run.text, redact=redact))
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
    from ..capture import annotate, annotate_motion, annotate_rectangle

    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    mapping: dict[int, Path] = {}
    resolved_session_dir = session_dir.resolve()

    def render(step):
        if not step.screenshot:
            return
        raw = (session_dir / step.screenshot).resolve()
        if not raw.is_relative_to(resolved_session_dir) or not raw.is_file():
            log_error(f"export: screenshot escapes session directory: {step.screenshot}")
            return
        try:
            with Image.open(raw) as opened:
                if step.has_target:
                    if (
                        step.action == "select_rect"
                        and step.drag_end_x is not None
                        and step.drag_end_y is not None
                    ):
                        annotated = annotate_rectangle(
                            opened,
                            step.rel_x,
                            step.rel_y,
                            (step.drag_end_x - step.monitor_left)
                            / max(step.monitor_width, 1),
                            (step.drag_end_y - step.monitor_top)
                            / max(step.monitor_height, 1),
                            step.index,
                        )
                    elif step.action.startswith("scroll_") or (
                        step.action == "drag" and step.drag_end_x is not None
                        and step.drag_end_y is not None
                    ):
                        annotated = annotate_motion(opened, step)
                    else:
                        annotated = annotate(opened, step.rel_x, step.rel_y, step.index)
                else:
                    annotated = opened.convert("RGB")
            path = images_dir / f"step-{step.index:02d}.png"
        except OSError as exc:
            log_error(f"export: skipped unreadable screenshot {raw}: {exc}")
            return
        annotated.save(path, format="PNG", compress_level=1)
        return step.index, path

    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="SnapStep-Export") as pool:
        for result in pool.map(render, session.steps):
            if result:
                mapping[result[0]] = result[1]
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
    out_dir = out_dir or session_dir / "export"
    out_dir.mkdir(parents=True, exist_ok=True)
    fmts = list(FORMATS) if fmt == "all" else [fmt]
    unknown = set(fmts) - set(FORMATS)
    if unknown:
        raise ValueError(tr(
            "未知导出格式：{formats}（支持 {supported}）",
            formats=", ".join(sorted(unknown)), supported=FORMATS,
        ))

    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".snapstep-") as temporary:
        stage = Path(temporary)
        results, failures = _render_formats(
            session, session_dir, fmts, stage, embed_images, redact, team, template_dir
        )
        if results:
            with _publish_lock:
                _publish(stage, out_dir, results, session_dir, session)
        paths = [out_dir / path.name for path in results]
        if failures:
            raise ExportError(failures, paths)
        return paths


def _publish(stage: Path, target: Path, results: list[Path], source: Path, session: Session):
    # 只清理本次导出管理的文件，保留用户放在目录里的其他内容。
    images = target / "images"
    images.mkdir(exist_ok=True)
    if images.resolve() != target.resolve() / "images":
        raise ValueError(tr("导出图片目录指向其他位置，请选择新目录。"))
    originals = {(source / step.screenshot).resolve() for step in session.steps if step.screenshot}
    files = [path.relative_to(stage) for path in results + list((stage / "images").iterdir())]
    manifest = Path(".snapstep-files")
    owned = set()
    if (target / manifest).is_file():
        owned = set((target / manifest).read_text(encoding="utf-8").splitlines())
    elif target.resolve() == (source / "export").resolve() and any(
        (target / f"guide.{fmt}").is_file() for fmt in FORMATS
    ):
        owned = {f"images/{path.name}" for path in images.glob("step-*.png")}
    stale = {Path(name) for name in owned if re.fullmatch(
        r"images/step-\d{2,}\.png|guide\.(?:md|html|docx|pdf)", name
    )} - set(files)
    (stage / manifest).write_text("\n".join(p.as_posix() for p in files), encoding="utf-8")
    files.append(manifest)
    if originals.intersection((target / path).resolve() for path in [*files, *stale]):
        raise ValueError(tr("导出会覆盖原始截图，请选择新目录。"))
    backups = {}
    installed = []
    try:
        for relative in [*files, *stale]:
            dest = target / relative
            if dest.is_file():
                backup = stage / f"old-{len(backups)}"
                dest.replace(backup)
                backups[dest] = backup
        for relative in files:
            dest = target / relative
            (stage / relative).replace(dest)
            installed.append(dest)
    except OSError:
        for dest in installed:
            dest.unlink(missing_ok=True)
        for dest, backup in backups.items():
            backup.replace(dest)
        raise


def _render_formats(session, session_dir, fmts, out_dir, embed_images, redact, team, template_dir):
    from .docx_export import export_docx
    from .html_export import export_html
    from .markdown_export import export_markdown
    from .pdf_export import export_pdf

    exportable = redacted_session(session, redact=redact)
    images = prepare_images(exportable, session_dir, out_dir)
    results: list[Path] = []
    failures: dict[str, Exception] = {}
    for f in fmts:
        try:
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
        except Exception as exc:
            failures[f] = exc
            log_error(f"export {f} failed: {exc}")
    return results, failures
