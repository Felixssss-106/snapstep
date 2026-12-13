"""HTML 导出：Jinja2 模板 + base64 内嵌，产出可分享的单文件教程页。

团队模板：设置里可指定一个模板目录，目录内放 guide.html.j2 即可整体替换
页面样式；模板可以访问与内置模板相同的变量（title / intro / steps / team /
generated）。自定义模板同样走 autoescape，用户文案默认转义。
"""

from __future__ import annotations

import base64
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .. import __version__
from ..log import log_error
from ..models import Session

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "resources" / "templates"
BUILTIN_TEMPLATE = "report.html.j2"
CUSTOM_TEMPLATE = "guide.html.j2"


def _environment(search_dir: Path) -> Environment:
    return Environment(
        loader=FileSystemLoader(search_dir),
        autoescape=select_autoescape(("html", "j2"), default_for_string=True, default=True),
    )


def _resolve_template(custom_dir: str | None) -> tuple[Environment, str]:
    """优先使用自定义模板目录里的 guide.html.j2；缺失或损坏时退回内置模板。"""
    if custom_dir:
        directory = Path(custom_dir).expanduser()
        if not directory.is_absolute():
            directory = Path.home() / directory
        candidate = directory / CUSTOM_TEMPLATE
        if candidate.is_file():
            try:
                return _environment(directory), CUSTOM_TEMPLATE
            except Exception as exc:
                log_error(f"export: custom template unreadable, using builtin: {exc}")
        else:
            log_error(f"export: custom template missing ({candidate}), using builtin")
    return _environment(TEMPLATES_DIR), BUILTIN_TEMPLATE


def export_html(
    session: Session,
    images: dict[int, Path],
    out_dir: Path,
    embed_images: bool = True,
    team: str = "",
    template_dir: str = "",
) -> Path:
    steps = []
    for step in session.steps:
        img_path = images.get(step.index)
        image_src = None
        if img_path is not None:
            if embed_images:
                encoded = base64.b64encode(img_path.read_bytes()).decode("ascii")
                image_src = f"data:image/png;base64,{encoded}"
            else:
                image_src = (Path("images") / img_path.name).as_posix()
        steps.append(
            {
                "index": step.index,
                "title": step.title or f"步骤 {step.index}",
                "description": step.description,
                "typed": step.typed_text(),
                "image": image_src,
            }
        )

    environment, name = _resolve_template(template_dir)
    html = environment.get_template(name).render(
        title=session.title or "操作教程",
        intro=session.intro or "",
        generated=f"{datetime.now():%Y-%m-%d %H:%M} · SnapStep v{__version__}",
        team=team.strip(),
        steps=steps,
    )
    path = out_dir / "guide.html"
    path.write_text(html, encoding="utf-8")
    return path
