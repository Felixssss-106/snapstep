"""PDF 导出：用 Pillow 逐页渲染，避免引入 reportlab 等额外依赖。

长步骤自动分页：步骤序号与标题、说明、输入文本、带标注的截图。
封面页给出教程标题与步骤总数。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from ..models import Session, Step

# A4 @ 150 DPI
PAGE_W, PAGE_H = 1240, 1754
MARGIN = 110
INK = (31, 35, 41)
MUTED = (108, 117, 125)
ACCENT = (245, 63, 63)
RULE = (229, 230, 235)
BG = (255, 255, 255)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("msyh.ttc", "msyhbd.ttc", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap(text: str, font, max_width: int) -> list[str]:
    """按像素宽度折行；中文按字符切，英文尽量按词切。"""
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        if not paragraph:
            lines.append("")
            continue
        current = ""
        for char in paragraph:
            trial = current + char
            if font.getlength(trial) <= max_width:
                current = trial
                continue
            lines.append(current)
            current = "" if char == " " else char
        lines.append(current)
    return lines


def _draw_paragraph(draw: ImageDraw.ImageDraw, text: str, font, y: int, color=INK) -> int:
    for line in _wrap(text, font, PAGE_W - 2 * MARGIN):
        draw.text((MARGIN, y), line, font=font, fill=color)
        y += int(font.size * 1.6)
    return y


def render_step_page(
    step: Step,
    screenshot: Path | None,
    page_size: tuple[int, int] | None = None,
    *,
    pages: list[Image.Image] | None = None,
) -> Image.Image:
    width, height = page_size or (PAGE_W, PAGE_H)
    page = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(page)
    margin = MARGIN if width == PAGE_W else max(24, width // 12)
    usable = width - 2 * margin

    title_font = _font(42 if width > 700 else 24)
    desc_font = _font(28 if width > 700 else 16)
    small_font = _font(22 if width > 700 else 13)

    y = margin
    # 序号徽章 + 标题
    badge_r = 30 if width > 700 else 18
    draw.ellipse([margin, y, margin + badge_r * 2, y + badge_r * 2], fill=ACCENT)
    num = str(step.index)
    num_font = _font(min(badge_r * 2 - 10, max(10, int(badge_r * 2.7 / len(num)))))
    left, top, right, bottom = draw.textbbox((0, 0), num, font=num_font)
    draw.text(
        (
            margin + badge_r - (right - left) / 2 - left,
            y + badge_r - (bottom - top) / 2 - top,
        ),
        num,
        font=num_font,
        fill=(255, 255, 255),
    )
    title_x = margin + badge_r * 2 + 20
    title_lines = _wrap(step.title or f"步骤 {step.index}", title_font, usable - badge_r * 2 - 20)
    for line in title_lines:
        draw.text((title_x, y), line, font=title_font, fill=INK)
        y += int(title_font.size * 1.35)
    y = max(y, margin + badge_r * 2) + int(24 if width > 700 else 14)
    draw.line([(margin, y), (width - margin, y)], fill=RULE, width=2)
    y += int(28 if width > 700 else 16)

    def next_page():
        nonlocal draw, page, y
        if pages is not None:
            pages.append(page)
        page = Image.new("RGB", (width, height), BG)
        draw = ImageDraw.Draw(page)
        draw.text((margin, margin), f"步骤 {step.index}（续）", font=small_font, fill=MUTED)
        y = margin + 2 * small_font.size

    typed = step.typed_text()
    for text, font, color in (
        (step.description, desc_font, INK),
        (f"输入：{typed}" if typed else "", small_font, MUTED),
        ("（本步包含密码输入，内容已隐藏）" if step.has_secret() else "", small_font, MUTED),
    ):
        if not text:
            continue
        line_height = int(font.size * 1.6)
        for line in _wrap(text, font, usable):
            if y + line_height > height - margin and pages is not None:
                next_page()
            draw.text((margin, y), line, font=font, fill=color)
            y += line_height
        y += font.size // 2

    if screenshot is not None and screenshot.is_file():
        try:
            with Image.open(screenshot) as opened:
                shot = opened.convert("RGB")
        except OSError:
            shot = None
        if shot is not None:
            if pages is not None and height - y - margin < min(shot.height, height // 4):
                next_page()
            max_w, max_h = usable, height - y - margin
            ratio = min(max_w / shot.width, max_h / shot.height, 1.0)
            size = (
                max(1, int(shot.width * ratio)),
                max(1, int(shot.height * ratio)),
            )
            shot = shot.resize(size)
            page.paste(shot, (margin + (usable - shot.width) // 2, y))
            draw.rectangle(
                [margin, y, margin + usable, y + shot.height],
                outline=RULE,
                width=2,
            )
    return page


def export_pdf(session: Session, images: dict[int, Path], out_dir: Path) -> Path:
    pages: list[Image.Image] = []

    # 封面
    cover = Image.new("RGB", (PAGE_W, PAGE_H), BG)
    draw = ImageDraw.Draw(cover)
    title_font = _font(54)
    sub_font = _font(26)
    y = PAGE_H // 3
    for line in _wrap(session.title or "操作教程", title_font, PAGE_W - 2 * MARGIN):
        draw.text((MARGIN, y), line, font=title_font, fill=INK)
        y += int(title_font.size * 1.4)
    y += 20
    draw.line([(MARGIN, y), (PAGE_W - MARGIN, y)], fill=ACCENT, width=6)
    y += 30
    if session.intro:
        y = _draw_paragraph(draw, session.intro, sub_font, y, MUTED)
    y += 20
    draw.text(
        (MARGIN, y),
        f"共 {len(session.steps)} 个步骤 · SnapStep 自动生成",
        font=sub_font,
        fill=MUTED,
    )
    pages.append(cover)

    cursor = MARGIN
    text_page = None
    for step in session.steps:
        screenshot = images.get(step.index)
        overflow = []
        page = render_step_page(step, screenshot, pages=overflow)
        if screenshot or overflow:
            pages.extend(overflow)
            pages.append(page)
            text_page = None
            continue
        # 只合并完整的纯文字步骤，保留每个标题和正文之间的相对位置。
        bounds = ImageChops.invert(page.convert("L")).getbbox()
        bottom = bounds[3] if bounds else PAGE_H - MARGIN
        block_height = bottom - MARGIN
        if text_page is None or cursor + block_height > PAGE_H - MARGIN:
            text_page = page
            pages.append(page)
            cursor = MARGIN
        else:
            text_page.paste(page.crop((0, MARGIN, PAGE_W, bottom)), (0, cursor))
        cursor += block_height + 64

    path = out_dir / "guide.pdf"
    pages[0].save(
        path,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=150.0,
    )
    return path
