"""本机无声录屏，时间轴与输入事件共用去除暂停时长的单调时钟。"""

from __future__ import annotations

import shutil
import threading
import time
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path

from .capture import ScreenCapture, save_screenshot
from .i18n import tr
from .log import log_error
from .models import Session, Step

VIDEO = "recording.mkv"
FPS = 12
MILLISECOND = Fraction(1, 1000)


def check_space(directory: Path):
    if shutil.disk_usage(directory).free < 512 * 1024**2:
        raise OSError(tr("磁盘可用空间不足 512 MB，请清理空间。"))


class ScreenVideo:
    def __init__(self, directory: Path):
        self.directory = directory
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._record, daemon=True, name="SnapStep-Video")
        self._lock = threading.Lock()
        self._paused_at = None
        self._origin = time.monotonic()
        self.times: list[int] = []
        self.monitors = []
        self.error = ""

    def start(self):
        self._thread.start()
        self._ready.wait()
        if self.error:
            raise RuntimeError(self.error)

    def pause(self, paused: bool):
        with self._lock:
            if paused and self._paused_at is None:
                self._paused_at = time.monotonic()
            elif not paused and self._paused_at is not None:
                self._origin += time.monotonic() - self._paused_at
                self._paused_at = None

    def now(self) -> int:
        with self._lock:
            return max(0, round(((self._paused_at or time.monotonic()) - self._origin) * 1000))

    def stop(self, session: Session):
        self._stop.set()
        self._thread.join()
        self.snapshot(session)

    def snapshot(self, session: Session):
        if self.times and (self.directory / VIDEO).is_file():
            session.frame_times = self.times.copy()
            session.video_left = self.monitors[0]["left"]
            session.video_top = self.monitors[0]["top"]

    def monitor(self, x: int, y: int) -> dict:
        for m in self.monitors[1:]:
            if 0 <= x - m["left"] < m["width"] and 0 <= y - m["top"] < m["height"]:
                return m
        return self.monitors[0]

    def _record(self):
        try:
            import av

            check_space(self.directory)
            with ScreenCapture()._client() as client:
                self.monitors = list(client.monitors)
                area = self.monitors[0]
                with av.open(
                    str(self.directory / VIDEO), "w", format="matroska",
                    options={"cluster_time_limit": "1000", "flush_packets": "1"},
                ) as output:
                    stream = output.add_stream("libx264", rate=FPS)
                    stream.width = area["width"]
                    stream.height = area["height"]
                    stream.pix_fmt = "yuv444p"
                    stream.codec_context.time_base = MILLISECOND
                    stream.options = {"preset": "ultrafast", "tune": "zerolatency",
                                      "crf": "17", "g": "8", "threads": "4"}
                    self._origin = time.monotonic()
                    while not self._stop.is_set():
                        started = time.monotonic()
                        if self._paused_at is not None:
                            self._stop.wait(0.025)
                            continue
                        if self.times and len(self.times) % (FPS * 2) == 0:
                            check_space(self.directory)
                        shot = client.grab(area)
                        if self._paused_at is not None or self._stop.is_set():
                            continue
                        stamp = max(self.now(), self.times[-1] + 1) if self.times else 0
                        frame = av.VideoFrame(stream.width, stream.height, "bgra")
                        plane = frame.planes[0]
                        if plane.line_size == stream.width * 4:
                            plane.update(shot.raw)
                        else:
                            # 非对齐宽度的显示器需要逐行填充。
                            stride = stream.width * 4
                            pixels = memoryview(plane)
                            for row in range(stream.height):
                                offset = row * plane.line_size
                                pixels[offset:offset + stride] = shot.raw[row*stride:(row+1)*stride]
                        frame.pts = stamp
                        frame.time_base = MILLISECOND
                        output.mux(stream.encode(frame))
                        self.times.append(stamp)
                        self._ready.set()
                        self._stop.wait(max(0, started + 1 / FPS - time.monotonic()))
                    output.mux(stream.encode())
        except Exception as exc:
            self.error = tr("录屏失败：{error}", error=exc)
            log_error(self.error)
        finally:
            self._ready.set()


class VideoReader:
    """只解码目标帧附近的一个关键帧组，按输入所在屏幕裁切。"""

    def __init__(self, directory: Path, session: Session):
        import av

        self.session = session
        self.container = av.open(str(directory / VIDEO), format="matroska")
        self.stream = self.container.streams.video[0]
        self.stream.thread_count = 2

    def close(self):
        self.container.close()

    def read(self, stamp: int, step: Step):
        self.container.seek(int(stamp * MILLISECOND / self.stream.time_base), stream=self.stream)
        for frame in self.container.decode(self.stream):
            if round(frame.pts * self.stream.time_base * 1000) < stamp:
                continue
            image = frame.to_image()
            x = step.monitor_left - self.session.video_left
            y = step.monitor_top - self.session.video_top
            w, h = step.monitor_width, step.monitor_height
            if (w, h) != image.size and 0 < w <= image.width and 0 < h <= image.height:
                return image.crop((x, y, x + w, y + h))
            return image
        raise ValueError(tr("无法定位录屏画面"))


def extract_steps(directory: Path, session: Session, image_format: str, settle_ms: int):
    times = session.frame_times
    if not times:
        return
    reader = VideoReader(directory, session)
    try:
        for i, step in enumerate(session.steps):
            if step.event_ms is None:
                if not step.typed_runs:
                    continue
                step.event_ms = 0
            if step.screenshot or step.cand_immediate or step.cand_settled:
                continue
            start = step.event_ms
            limit = times[-1]
            if i + 1 < len(session.steps):
                next_event = session.steps[i + 1].event_ms
                if next_event is not None:
                    limit = min(limit, max(start, next_event - 1))
            scroll = step.action.startswith("scroll_")
            if scroll:
                target = (step.end_ms or start) + min(settle_ms, 400)
            elif step.typed_runs and not step.has_secret():
                target = limit
            elif (step.shortcut or "").lower() == "win+v":
                target = start + settle_ms
            elif step.action.startswith("press_") or step.action == "shortcut":
                target = start + min(settle_ms, 450)
            else:
                target = start
            step.frame_ms = times[max(0, bisect_right(times, min(target, limit)) - 1)]
            try:
                image = reader.read(step.frame_ms, step)
                step.cand_immediate = save_screenshot(
                    image, directory, step.index, image_format, "-frame"
                )
                if scroll and step.scroll_amount > 1:
                    first = times[max(0, bisect_right(times, start) - 1)]
                    if first < step.frame_ms:
                        initial = reader.read(first, step)
                        path = save_screenshot(
                            initial, directory, step.index, image_format, "-start"
                        )
                        step.cand_settled = step.cand_immediate
                        step.cand_immediate = path
            except (ValueError, OSError) as exc:
                log_error(f"step {step.index} frame extraction: {exc}")
    finally:
        reader.close()


def recover_draft(directory: Path, session: Session, config) -> int:
    if not session.interrupted:
        return 0
    if session.frame_times:
        try:
            extract_steps(directory, session, config.image_format, config.settle_max_ms)
        except (ValueError, OSError) as exc:
            log_error(f"恢复录像失败：{exc}")
            session.frame_times = []
    missing = 0
    for step in session.steps:
        step.screenshot = step.screenshot or step.cand_immediate or step.cand_settled
        if not step.screenshot:
            missing += 1
    session.interrupted = False
    return missing
