"""屏幕截图与步骤标注。

导入本模块只需 Pillow；mss 延迟到真正截屏时才加载，
保证导出器/测试在没有屏幕的环境里也能工作。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

# 点击高亮圈颜色（快照红）
ACCENT = (245, 63, 63)


class ScreenCapture:
    """基于 mss 的截屏器。线程注意：mss 实例不跨线程，按线程懒加载。"""

    def __init__(self) -> None:
        self._sct = None

    def _client(self):
        if self._sct is None:
            import mss

            self._sct = mss.MSS() if hasattr(mss, "MSS") else mss.mss()
        return self._sct

    def monitor_for_point(self, x: int, y: int) -> dict:
        """返回包含该点显示器的 mss monitor 字典；找不到时退回主显示器。"""
        monitors = self._client().monitors
        for mon in monitors[1:]:
            if (
                mon["left"] <= x < mon["left"] + mon["width"]
                and mon["top"] <= y < mon["top"] + mon["height"]
            ):
                return dict(mon)
        return dict(monitors[1] if len(monitors) > 1 else monitors[0])

    def capture_point(self, x: int, y: int) -> tuple[Image.Image, dict]:
        """截取包含 (x, y) 的显示器，返回 (PIL 图像, monitor 字典)。"""
        mon = self.monitor_for_point(x, y)
        return self.grab_monitor(mon), mon

    def grab_monitor(self, monitor: dict) -> Image.Image:
        """截取指定显示器。每个 Recorder 捕获线程拥有独立的 mss 实例。"""
        shot = self._client().grab(monitor)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def save_screenshot(
    img: Image.Image,
    session_dir: Path,
    index: int,
    image_format: str = "png",
    suffix: str = "",
) -> str:
    """保存原始截图，返回相对 session 目录的 POSIX 风格路径。

    suffix 用于区分同一步骤的候选帧（如 "-imm" / "-set"）。
    """
    images_dir = session_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    path = images_dir / f"step-{index:02d}{suffix}.{image_format}"
    img.save(path, compress_level=1)
    return path.relative_to(session_dir).as_posix()


# 图片相似度：缩到 96x54 灰度后逐像素求平均绝对差（0~255）。
# < 2.0 视为「画面没变」，> 4.0 视为「明显变化」。
_SIMILARITY_SIZE = (96, 54)


def mean_diff(a: Path | Image.Image, b: Path | Image.Image) -> float:
    """两张截图的平均像素差（0~255），越小越相似。"""

    def pixels(source: Path | Image.Image) -> list[int]:
        if isinstance(source, Image.Image):
            gray = source.convert("L").resize(_SIMILARITY_SIZE)
            if hasattr(gray, "get_flattened_data"):
                return list(gray.get_flattened_data())
            return list(gray.getdata())
        with Image.open(source) as opened:
            gray = opened.convert("L").resize(_SIMILARITY_SIZE)
            if hasattr(gray, "get_flattened_data"):
                return list(gray.get_flattened_data())
            return list(gray.getdata())

    da = pixels(a)
    db = pixels(b)
    total = sum(abs(x - y) for x, y in zip(da, db, strict=True))
    return total / len(da)


def settle_grab(
    capture: ScreenCapture,
    monitor: dict,
    max_wait_ms: int,
    poll_ms: int = 150,
    stable_diff: float = 1.5,
    minimum_wait_ms: int = 350,
    interrupted: Callable[[], bool] | None = None,
    initial: Image.Image | None = None,
) -> tuple[Image.Image, int]:
    """等待界面有机会响应点击，再取连续稳定的画面，或在上限后取最新画面。

    返回 (稳定帧图像, 实际等待毫秒数)。
    """
    started = time.monotonic()
    deadline = started + max(max_wait_ms, 0) / 1000
    last = initial if initial is not None else capture.grab_monitor(monitor)
    stable_samples = 0
    while True:
        now = time.monotonic()
        if now >= deadline:
            return last, round((now - started) * 1000)
        time.sleep(min(poll_ms / 1000, max(0, deadline - now)))
        if interrupted and interrupted():
            return last, round((time.monotonic() - started) * 1000)
        current = capture.grab_monitor(monitor)
        now = time.monotonic()
        # 局部弹窗只占桌面的一小部分，全屏平均差容易漏掉列表加载。
        diff = ImageChops.difference(
            last.resize(_SIMILARITY_SIZE).convert("L"),
            current.resize(_SIMILARITY_SIZE).convert("L"),
        )
        peak = diff.resize((12, 7), Image.Resampling.BOX).getextrema()[1]
        if peak < 6 and mean_diff(last, current) < stable_diff:
            stable_samples += 1
        else:
            stable_samples = 0
        last = current
        waited_ms = (now - started) * 1000
        if waited_ms >= minimum_wait_ms and stable_samples >= 2:
            return current, round(waited_ms)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("msyh.ttc", "arial.ttf"):  # 优先微软雅黑，回退 Arial
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def annotate(
    img: Image.Image, rel_x: float, rel_y: float, number: int, radius: int = 28
) -> Image.Image:
    """在截图上标注点击位置：红色高亮圈 + 序号徽章，返回新图。"""
    out = img.convert("RGBA")
    overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    cx, cy = rel_x * out.width, rel_y * out.height
    ring_w = max(3, out.width // 450)
    # 外圈柔光 + 内圈实线
    d.ellipse(
        [cx - radius - 8, cy - radius - 8, cx + radius + 8, cy + radius + 8],
        outline=ACCENT + (80,),
        width=ring_w + 3,
    )
    d.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        outline=ACCENT + (255,),
        width=ring_w,
    )

    # 序号徽章放在圈右上，越界时往里收
    badge_r = max(14, int(radius * 0.62))
    bx = min(max(cx + radius + 6, badge_r), out.width - badge_r - 2)
    by = max(min(cy - radius - 6, out.height - badge_r - 2), badge_r + 2)
    d.ellipse(
        [bx - badge_r, by - badge_r, bx + badge_r, by + badge_r],
        fill=ACCENT + (235,),
    )
    out = Image.alpha_composite(out, overlay)

    dd = ImageDraw.Draw(out)
    text = str(number)
    font = _load_font(badge_r * 2 - 4)
    left, top, right, bottom = dd.textbbox((0, 0), text, font=font)
    dd.text(
        (bx - (right - left) / 2 - left, by - (bottom - top) / 2 - top),
        text,
        font=font,
        fill=(255, 255, 255, 255),
    )
    return out.convert("RGB")


def annotate_rectangle(
    img: Image.Image,
    start_x: float,
    start_y: float,
    end_x: float,
    end_y: float,
    number: int,
) -> Image.Image:
    """在截图上标出框选范围及步骤序号。"""
    out = img.convert("RGB")
    draw = ImageDraw.Draw(out)
    x1 = round(min(start_x, end_x) * out.width)
    y1 = round(min(start_y, end_y) * out.height)
    x2 = round(max(start_x, end_x) * out.width)
    y2 = round(max(start_y, end_y) * out.height)
    line_width = max(3, out.width // 450)
    draw.rectangle((x1, y1, x2, y2), outline=ACCENT, width=line_width)

    badge_radius = 18
    start_left = x1 if start_x <= end_x else x2
    start_top = y1 if start_y <= end_y else y2
    draw.ellipse((start_left-6, start_top-6, start_left+6, start_top+6), fill=ACCENT)
    badge_x = min(max(start_left + 24, badge_radius + 2), out.width - badge_radius - 2)
    badge_y = min(max(start_top + 24, badge_radius + 2), out.height - badge_radius - 2)
    draw.ellipse(
        (
            badge_x - badge_radius,
            badge_y - badge_radius,
            badge_x + badge_radius,
            badge_y + badge_radius,
        ),
        fill=ACCENT,
    )
    font = _load_font(badge_radius * 2 - 4)
    text = str(number)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(
        (
            badge_x - (right - left) / 2 - left,
            badge_y - (bottom - top) / 2 - top,
        ),
        text,
        font=font,
        fill=(255, 255, 255),
    )
    return out


class SelectionProbe:
    """在拖动中寻找跟随指针改变大小的四边框。只保留匹配位置。"""

    def __init__(self, x: int, y: int):
        self.x, self.y = x, y
        self.position = (x, y)
        self.last_sample = 0.0
        self.previous = None
        self.match = None
        self.detected = False

    def ready(self, x: int, y: int) -> bool:
        if self.detected or min(abs(x - self.x), abs(y - self.y)) < 24:
            return False
        now = time.monotonic()
        if now - self.last_sample < 0.06:
            return False
        self.last_sample = now
        return True

    def sample(self, x: int, y: int) -> None:
        left, top = min(x, self.x), min(y, self.y)
        width, height = abs(x - self.x), abs(y - self.y)
        if min(width, height) < 24:
            return
        try:
            capture = ScreenCapture()
            monitor = capture.monitor_for_point(x, y)
            if not (
                monitor["left"] <= self.x < monitor["left"] + monitor["width"]
                and monitor["top"] <= self.y < monitor["top"] + monitor["height"]
            ):
                return
            image = capture.grab_monitor(
                dict(left=left - 5, top=top - 5, width=width + 11, height=height + 11)
            )
        except Exception:
            return
        # 窗口重绘可能落后一次移动。在当前区域内复核上一个指针位置。
        previous = self.previous
        self.previous = (x, y)
        if self.has_border(image):
            point = (x, y)
        elif (
            previous and left <= previous[0] <= left + width and top <= previous[1] <= top + height
        ):
            px, py = previous
            box = (
                min(px, self.x) - left,
                min(py, self.y) - top,
                max(px, self.x) - left + 11,
                max(py, self.y) - top + 11,
            )
            if not self.has_border(image.crop(box)):
                return
            point = previous
        else:
            return
        if self.match is None:
            self.match = point
        elif max(abs(point[0] - self.match[0]), abs(point[1] - self.match[1])) >= 10:
            self.detected = True

    @staticmethod
    def has_border(image: Image.Image) -> bool:
        pixels = image.load()
        for vertical in (True, False):
            length, span = image.size if vertical else image.size[::-1]
            for edge in (5, length - 6):
                positions = [5 + (span - 11) * i // 17 for i in range(1, 17)]

                def contrast(offset, pos, vertical=vertical):
                    a, b = offset - 1, offset + 1
                    first = pixels[a, pos] if vertical else pixels[pos, a]
                    second = pixels[b, pos] if vertical else pixels[pos, b]
                    return max(abs(v - w) for v, w in zip(first, second, strict=True)) >= 32

                if not any(
                    sum(contrast(k, p) for p in positions) >= 12 for k in range(edge - 3, edge + 4)
                ):
                    return False
        return True


def annotate_motion(img, step):
    """以箭头显示拖动、滚动方向，以序号标记起点。"""
    from math import hypot

    x, y = step.rel_x * img.width, step.rel_y * img.height
    if step.action == "drag":
        end_x = (step.drag_end_x - step.monitor_left) * img.width / max(step.monitor_width, 1)
        end_y = (step.drag_end_y - step.monitor_top) * img.height / max(step.monitor_height, 1)
    else:
        dx, dy = {
            "scroll_left": (-1, 0),
            "scroll_right": (1, 0),
            "scroll_up": (0, -1),
            "scroll_down": (0, 1),
        }[step.action]
        x = min(max(x, 50), img.width - 50)
        y = min(max(y, 50), img.height - 50)
        end_x, end_y = x + dx * 42, y + dy * 42
    out = annotate(img, x / img.width, y / img.height, step.index, radius=14)
    draw = ImageDraw.Draw(out)
    length = hypot(end_x - x, end_y - y)
    if length:
        scale = min(16, length * 0.65) / length
        u, v = (end_x - x) * scale, (end_y - y) * scale
        draw.line((x, y, end_x, end_y), fill=ACCENT, width=max(3, img.width // 450))
        draw.polygon(
            [
                (end_x, end_y),
                (end_x - u - v / 2, end_y - v + u / 2),
                (end_x - u + v / 2, end_y - v - u / 2),
            ],
            fill=ACCENT,
        )
    return out
