"""把 design/shadcn/assets/icons.js 里的 Lucide 路径转成 Qt 可用的 SVG 资源。

用法：python scripts/make_icons.py
产物：
- src/snapstep/resources/icons/<name>.svg（QIcon 用，运行时按前景色染色）
- src/snapstep/resources/check.png（QSS 复选框勾选图标，白勾透明底）
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "design" / "shadcn" / "assets" / "icons.js"
DEST = ROOT / "src" / "snapstep" / "resources" / "icons"
CHECK_PNG = ROOT / "src" / "snapstep" / "resources" / "check.png"

# 界面用到的图标（其余留待需要时再抽）
NEEDED = (
    "settings", "folder-open", "folder", "chevron-right", "chevron-down", "chevron-up",
    "pause", "play", "message-square-plus", "image", "camera", "droplet", "undo-2",
    "check", "eye", "shield-check", "external-link", "refresh-cw", "info", "power",
    "download", "circle-check", "x", "book-open", "trash", "square", "circle-dot",
)

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round">{body}</svg>\n'
)


def load_icons() -> dict[str, str]:
    text = SOURCE.read_text(encoding="utf-8")
    match = re.search(r"var LUCIDE = (\{.*?\});", text, re.S)
    if not match:
        raise SystemExit("icons.js 结构变了，找不到 LUCIDE 对象")
    # JS 对象字面量恰好是合法 JSON（键与值都是双引号字符串）
    return json.loads(match.group(1))


def _draw_check(size: int = 36) -> Image.Image:
    """白色对勾，透明底：QSS 的 checkbox indicator 在深底上也能看清。"""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    scale = size / 36
    points = [(10 * scale, 19 * scale), (16 * scale, 25 * scale), (27 * scale, 12 * scale)]
    draw.line(points, fill=(255, 255, 255, 255), width=max(2, int(3 * scale)), joint="curve")
    return image


def main() -> int:
    icons = load_icons()
    DEST.mkdir(parents=True, exist_ok=True)
    missing = [name for name in NEEDED if name not in icons]
    if missing:
        raise SystemExit(f"icons.js 缺少图标：{missing}")
    for name in NEEDED:
        (DEST / f"{name}.svg").write_text(SVG.format(body=icons[name]), encoding="utf-8")
    _draw_check().save(CHECK_PNG)
    print(f"wrote {len(NEEDED)} icons + check.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
