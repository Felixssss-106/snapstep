"""SnapStep 会话数据模型。

一次录制 = 一个 Session，其中每个「点击」开启一个 Step，
点击之后键入的文本归入该 Step（TypedRun）。
数据结构与 session.json 一一对应，可无损往返。
"""

from __future__ import annotations

import json
import tempfile
import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _optional_str(value: object) -> str:
    """缺省或类型不符的可选字符串字段一律回退为空串（session.json 不可信）。"""
    return value if isinstance(value, str) else ""


@dataclass
class TypedRun:
    """一段连续键入的文本。is_secret=True 表示来自密码框，内容已脱敏。"""

    text: str
    is_secret: bool = False


@dataclass
class Step:
    """一个操作步骤：鼠标或键盘动作，以及其后紧随的键入。"""

    index: int = 0
    created_at: str = ""
    window_title: str = ""
    action: str = "click"
    # 键盘组合键的人类可读形式，例如 "Ctrl+S"
    shortcut: str | None = None
    # Windows UI Automation 尽力取得的控件名称与类型
    control_name: str | None = None
    control_type: str | None = None
    # 点击位置：虚拟屏幕绝对像素
    click_x: int = 0
    click_y: int = 0
    drag_end_x: int | None = None
    drag_end_y: int | None = None
    # 点击所在显示器的边界（mss 风格），用于导出时按比例标注
    monitor_left: int = 0
    monitor_top: int = 0
    monitor_width: int = 0
    monitor_height: int = 0
    # 截图候选：立即帧（点击瞬间的界面，秒关的对话框也能截到）
    # 与稳定帧（界面停止变化后的界面，慢加载页面等它加载完），
    # 相对 session 目录的路径。screenshot 是最终选用的帧（见 recorder.finalize_session）。
    cand_immediate: str | None = None
    cand_settled: str | None = None
    screenshot: str | None = None
    typed_runs: list[TypedRun] = field(default_factory=list)
    # 由 writer（AI 或模板）生成的文案
    title: str | None = None
    description: str | None = None

    scroll_amount: int = 0
    scroll_phase: str = ""
    taskbar_button: bool = False
    event_ms: int | None = None
    frame_ms: int | None = None
    end_ms: int | None = None

    @property
    def has_target(self) -> bool:
        return self.action in {
            "click",
            "left_click",
            "double_click",
            "right_click",
            "middle_click",
            "drag",
            "select_rect",
            "scroll_up",
            "scroll_down",
            "scroll_left",
            "scroll_right",
        }

    @property
    def rel_x(self) -> float:
        return (self.click_x - self.monitor_left) / max(self.monitor_width, 1)

    @property
    def rel_y(self) -> float:
        return (self.click_y - self.monitor_top) / max(self.monitor_height, 1)

    def typed_text(self) -> str:
        """非密码输入的拼接文本，用于展示与 AI 提示。"""
        return "".join(run.text for run in self.typed_runs if not run.is_secret)

    def has_secret(self) -> bool:
        return any(run.is_secret for run in self.typed_runs)


@dataclass
class Session:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(default_factory=_now)
    title: str | None = None
    intro: str | None = None
    # 录制讲解语音的转写文本（可选；没有录音时为空）
    narration: str = ""
    steps: list[Step] = field(default_factory=list)
    frame_times: list[int] = field(default_factory=list)
    video_left: int = 0
    video_top: int = 0
    interrupted: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Session:
        if not isinstance(data, dict):
            raise ValueError("session.json 顶层必须是对象")
        raw_steps = data.get("steps", [])
        if not isinstance(raw_steps, list):
            raw_steps = []
        steps = []
        step_fields = {item.name for item in fields(Step)} - {"typed_runs"}
        run_fields = {item.name for item in fields(TypedRun)}
        for raw in raw_steps:
            if not isinstance(raw, dict):
                continue
            raw = dict(raw)
            raw_runs = raw.pop("typed_runs", [])
            runs = []
            if isinstance(raw_runs, list):
                for run in raw_runs:
                    if not isinstance(run, dict):
                        continue
                    run_data = {key: value for key, value in run.items() if key in run_fields}
                    if "text" in run_data:
                        runs.append(TypedRun(**run_data))
            step_data = {key: value for key, value in raw.items() if key in step_fields}
            steps.append(Step(**step_data, typed_runs=runs))
        times = data.get("frame_times", [])
        if not isinstance(times, list) or not all(
            type(t) is int and 0 <= t <= 2**40 and (i == 0 or t > times[i - 1])
            for i, t in enumerate(times)
        ):
            times = []
        return cls(
            interrupted=data.get("interrupted") is True,
            frame_times=times,
            video_left=data.get("video_left", 0),
            video_top=data.get("video_top", 0),
            id=data.get("id", uuid.uuid4().hex[:12]),
            created_at=data.get("created_at", _now()),
            title=data.get("title"),
            intro=data.get("intro"),
            narration=_optional_str(data.get("narration")),
            steps=steps,
        )

    def save(self, session_dir: Path) -> Path:
        path = session_dir / "session.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f"{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(payload)
            temporary_path.replace(path)
        except OSError:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise
        return path

    @classmethod
    def load(cls, session_dir: Path) -> Session:
        path = session_dir / "session.json"
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
