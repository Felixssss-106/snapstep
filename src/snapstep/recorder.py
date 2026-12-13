"""录制引擎：全局输入钩子（pynput）+ 事件聚合（纯逻辑，可单测）。"""

from __future__ import annotations

import ctypes
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from .capture import mean_diff
from .config import Config, sessions_dir
from .log import log_error, log_info
from .models import Session, Step, TypedRun

# 键入停顿超过该秒数后，把已输入内容结算为一个 TypedRun
TYPING_FLUSH_SECONDS = 1.5
_FUNCTION_KEY_PATTERN = re.compile(r"f(?:[1-9]|1[0-9]|2[0-4])")


def active_window_title() -> str:
    """当前前台窗口标题（仅 Windows；失败返回空串）。"""
    if sys.platform != "win32":
        return ""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return ""


class EventAggregator:
    """把点击/键入事件整理成有序的 Step 列表。线程安全，不依赖输入钩子。"""

    def __init__(self) -> None:
        self.session = Session(created_at=datetime.now().isoformat(timespec="seconds"))
        self._current: Step | None = None
        self._lock = threading.Lock()

    def begin_step(
        self,
        *,
        click_x: int,
        click_y: int,
        monitor: dict,
        window_title: str = "",
        action: str = "click",
    ) -> Step:
        with self._lock:
            step = Step(
                index=len(self.session.steps) + 1,
                created_at=datetime.now().isoformat(timespec="seconds"),
                window_title=window_title,
                action=action,
                click_x=click_x,
                click_y=click_y,
                monitor_left=monitor.get("left", 0),
                monitor_top=monitor.get("top", 0),
                monitor_width=monitor.get("width", 0),
                monitor_height=monitor.get("height", 0),
            )
            self.session.steps.append(step)
            self._current = step
            return step

    def append_text(self, text: str, is_secret: bool = False) -> None:
        if not text:
            return
        with self._lock:
            step = self._current
            if step is None:
                # 尚未有点击就开始打字：仍值得记一步
                step = Step(
                    index=len(self.session.steps) + 1,
                    created_at=datetime.now().isoformat(timespec="seconds"),
                )
                self.session.steps.append(step)
                self._current = step
            runs = step.typed_runs
            if runs and runs[-1].is_secret == is_secret:
                runs[-1].text += text
            else:
                runs.append(TypedRun(text=text, is_secret=is_secret))

    def attach_screenshot(self, step: Step, rel_path: str) -> None:
        with self._lock:
            step.screenshot = rel_path


class Recorder:
    """组合 pynput 全局钩子、双帧截屏（立即+稳定）与隐私检测，产出 Session。

    用法：
        recorder = Recorder(config)
        recorder.start()
        ...  # 用户操作
        session, session_dir = recorder.stop_and_save()
    """

    def __init__(self, config: Config, out_dir: Path | None = None) -> None:
        self.config = config
        self.agg = EventAggregator()
        if out_dir is not None:
            self.session_dir = out_dir
        else:
            stem = datetime.now().strftime("%Y%m%d-%H%M%S")
            self.session_dir = sessions_dir() / stem
            counter = 2
            while self.session_dir.exists():
                self.session_dir = sessions_dir() / f"{stem}-{counter}"
                counter += 1
        self.on_step_captured = None  # 可选回调：step -> None（GUI/CLI 提示用）

        self._keyboard_listener = None
        self._mouse_listener = None
        self._typing = ""  # 当前明文缓冲
        self._secret_len = 0  # 当前密码缓冲字符数
        self._run_is_secret = False  # 当前键入段是否始于密码框
        self._modifiers: set[str] = set()
        self._held_nonmod_keys: set[tuple[str, str]] = set()
        self._pressed_mouse_buttons: dict[object, tuple[int, int]] = {}
        self._scroll_step: Step | None = None
        self._scroll_last_at = 0.0
        self._flush_timer: threading.Timer | None = None
        self._lock = threading.Lock()
        self._capture_lock = threading.Lock()
        self._stopped = threading.Event()
        self._paused = threading.Event()
        self._capture_threads: list[threading.Thread] = []

    # ---------- 生命周期 ----------

    def start(self) -> None:
        from pynput import keyboard, mouse

        self.session_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._keyboard_listener = keyboard.Listener(
                on_press=self._on_key_press, on_release=self._on_key_release
            )
            self._mouse_listener = mouse.Listener(
                on_click=self._on_click, on_scroll=self._on_scroll
            )
            self._keyboard_listener.start()
            self._mouse_listener.start()
        except Exception:
            for listener in (self._keyboard_listener, self._mouse_listener):
                if listener is not None:
                    try:
                        listener.stop()
                    except Exception:
                        pass
            self._keyboard_listener = None
            self._mouse_listener = None
            raise

    def stop_and_save(self) -> tuple[Session, Path]:
        if not self._stopped.is_set():
            self._stopped.set()
            self._flush_typing()
            self._cancel_flush_timer()
            for listener in (self._keyboard_listener, self._mouse_listener):
                if listener is not None:
                    listener.stop()
            # 等在途的截屏线程落地（立即帧很快；稳定帧最多 settle_max_ms + 轮询间隔）
            budget = self.config.capture.settle_max_ms / 1000 + 1.0
            with self._capture_lock:
                capture_threads = list(self._capture_threads)
                self._capture_threads.clear()
            for thread in capture_threads:
                thread.join(timeout=max(budget, 0.5))
            self.finalize_session()
            self.agg.session.save(self.session_dir)
        return self.agg.session, self.session_dir

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    def pause(self) -> None:
        if self._stopped.is_set() or self._paused.is_set():
            return
        self._paused.set()
        self._flush_typing()
        self._pressed_mouse_buttons.clear()
        self._modifiers.clear()
        self._held_nonmod_keys.clear()
        self._scroll_step = None

    def resume(self) -> None:
        if not self._stopped.is_set():
            self._paused.clear()

    def add_note(self, text: str) -> Step | None:
        """在当前步骤序列中插入一条手动备注，暂停时也可使用。"""
        note = text.strip()
        if not note or self._stopped.is_set():
            return None
        self._flush_typing()
        from pynput.mouse import Controller

        x, y = Controller().position
        step = self.agg.begin_step(
            click_x=x,
            click_y=y,
            monitor={},
            window_title=active_window_title(),
            action="note",
        )
        step.title = "备注"
        step.description = note
        if self.on_step_captured:
            try:
                self.on_step_captured(step)
            except Exception:
                pass
        return step

    # ---------- 鼠标 ----------

    def _on_click(self, x: int, y: int, button, pressed: bool) -> None:
        from pynput import mouse

        if self._stopped.is_set() or self._paused.is_set():
            return
        self._scroll_step = None
        button_names = {
            mouse.Button.left: "left_click",
            mouse.Button.right: "right_click",
            mouse.Button.middle: "middle_click",
        }
        if button not in button_names:
            return
        if pressed:
            self._pressed_mouse_buttons[button] = (x, y)
            return
        start = self._pressed_mouse_buttons.pop(button, None)
        if start is None:
            return
        start_x, start_y = start
        end_x, end_y = x, y
        dragged = (end_x - start_x) ** 2 + (end_y - start_y) ** 2 > 64
        self._flush_typing()
        step = self.agg.begin_step(
            click_x=start_x,
            click_y=start_y,
            monitor={},
            window_title=active_window_title(),
            action="drag" if dragged else button_names[button],
        )
        if dragged:
            step.drag_end_x = end_x
            step.drag_end_y = end_y
        capture_x, capture_y = (end_x, end_y) if dragged else (start_x, start_y)
        self._capture_step(step, capture_x, capture_y, focused_control=False)

    def _capture_step(self, step: Step, x: int, y: int, *, focused_control: bool) -> None:
        if self.on_step_captured:
            try:
                self.on_step_captured(step)
            except Exception:
                pass
        if self.config.privacy.privacy_mode and not self.config.capture.capture_control_names:
            return
        with self._capture_lock:
            if self._stopped.is_set():
                return
            self._capture_threads = [
                thread for thread in self._capture_threads if thread.is_alive()
            ]
            thread = threading.Thread(
                target=self._capture_candidates,
                args=(step, x, y, focused_control),
                daemon=True,
            )
            self._capture_threads.append(thread)
            thread.start()

    def _on_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        if self._stopped.is_set() or self._paused.is_set():
            return
        if dy:
            direction = "scroll_down" if dy < 0 else "scroll_up"
        else:
            direction = "scroll_right" if dx > 0 else "scroll_left"
        now = time.monotonic()
        if self._scroll_step is not None and now - self._scroll_last_at < 0.45:
            self._scroll_step.action = direction
            self._scroll_last_at = now
            return
        self._flush_typing()
        step = self.agg.begin_step(
            click_x=x,
            click_y=y,
            monitor={},
            window_title=active_window_title(),
            action=direction,
        )
        self._scroll_step = step
        self._scroll_last_at = now
        self._capture_step(step, x, y, focused_control=False)

    def _capture_candidates(
        self, step: Step, x: int, y: int, focused_control: bool
    ) -> None:
        """为一步截取两帧候选：立即帧 + 稳定帧（最终选用哪帧在 finalize 时决定）。"""
        from .capture import ScreenCapture, save_screenshot, settle_grab

        try:
            if self.config.capture.capture_control_names:
                from .privacy import control_info_at_point, focused_control_info

                info = focused_control_info() if focused_control else control_info_at_point(x, y)
                step.control_name = info.name
                step.control_type = info.control_type
            if self.config.privacy.privacy_mode:
                return
            capture = ScreenCapture()
            time.sleep(0.06)  # 让点击的按压反馈先画出来
            img, monitor = capture.capture_point(x, y)
            self._apply_monitor(step, monitor)
            step.cand_immediate = save_screenshot(
                img, self.session_dir, step.index, self.config.capture.image_format, "-imm"
            )
            settled, waited = settle_grab(
                capture,
                monitor,
                max_wait_ms=self.config.capture.settle_max_ms,
            )
            log_info(
                f"step {step.index}: settled after {waited}ms"
                f" (max {self.config.capture.settle_max_ms}ms)"
            )
            step.cand_settled = save_screenshot(
                settled, self.session_dir, step.index, self.config.capture.image_format, "-set"
            )
        except Exception as exc:
            log_error(f"step {step.index} capture failed: {exc}")
            # 截屏失败不致命：该步退化为纯文字步骤

    @staticmethod
    def _apply_monitor(step: Step, monitor: dict) -> None:
        step.monitor_left = monitor.get("left", 0)
        step.monitor_top = monitor.get("top", 0)
        step.monitor_width = monitor.get("width", 0)
        step.monitor_height = monitor.get("height", 0)

    # ---------- 键盘 ----------

    def _on_key_press(self, key) -> None:
        from pynput import keyboard

        if self._stopped.is_set() or self._paused.is_set():
            return
        self._scroll_step = None
        name = self._modifier_name(key)
        if name:
            self._modifiers.add(name)
            return
        key_token = self._key_token(key)
        if key_token in self._held_nonmod_keys:
            return  # 按住产生的系统重复键不重复记步骤
        self._held_nonmod_keys.add(key_token)

        key_action = self._key_action(key)
        key_label = self._key_label(key)
        shortcut_modifiers = [
            label
            for token, label in (
                ("ctrl", "Ctrl"),
                ("alt", "Alt"),
                ("shift", "Shift"),
                ("win", "Win"),
            )
            if token in self._modifiers
        ]
        has_shortcut_modifier = bool({"ctrl", "alt", "win"} & self._modifiers)
        shift_action_key = key_action is not None and "shift" in self._modifiers
        if (
            key_label
            and (has_shortcut_modifier or shift_action_key)
            and self.config.capture.record_shortcuts
        ):
            shortcut = "+".join([*shortcut_modifiers, key_label])
            if self._is_recording_hotkey(shortcut):
                return
            self._flush_typing()
            self._begin_keyboard_step("shortcut", shortcut)
            return
        if key_action is not None:
            self._flush_typing()
            self._begin_keyboard_step(key_action, key_label)
            return
        if key_label and key_label.startswith("F"):
            self._flush_typing()
            self._begin_keyboard_step("press_key", key_label)
            return
        if key == keyboard.Key.backspace:
            with self._lock:
                if self._run_is_secret:
                    self._secret_len = max(0, self._secret_len - 1)
                else:
                    self._typing = self._typing[:-1]
            return
        char = getattr(key, "char", None)
        if not char:
            return
        if {"ctrl", "alt"} & self._modifiers:
            return  # 快捷键（Ctrl+C 等）不当作输入内容
        with self._lock:
            starts_new_run = (
                not self._typing and not self._run_is_secret and self._secret_len == 0
            )
        password_focus = False
        if starts_new_run and self.config.privacy.mask_passwords:
            # UI Automation 可能跨进程等待，不能在持有输入缓冲锁时调用。
            from .privacy import focused_control_is_password

            password_focus = focused_control_is_password()
        with self._lock:
            if starts_new_run and not self._typing and self._secret_len == 0:
                self._run_is_secret = password_focus
            if self._run_is_secret:
                self._secret_len += 1
            else:
                self._typing += char
        self._arm_flush_timer()

    def _on_key_release(self, key) -> None:
        self._held_nonmod_keys.discard(self._key_token(key))
        name = self._modifier_name(key)
        if name:
            self._modifiers.discard(name)

    def _begin_keyboard_step(self, action: str, shortcut: str | None) -> None:
        if self._stopped.is_set() or self._paused.is_set():
            return
        from pynput.mouse import Controller

        x, y = Controller().position
        step = self.agg.begin_step(
            click_x=x,
            click_y=y,
            monitor={},
            window_title=active_window_title(),
            action=action,
        )
        step.shortcut = shortcut
        self._capture_step(step, x, y, focused_control=True)

    @staticmethod
    def _key_label(key) -> str | None:
        from pynput import keyboard

        labels = (
            (keyboard.Key.enter, "Enter"),
            (keyboard.Key.tab, "Tab"),
            (keyboard.Key.esc, "Esc"),
            (keyboard.Key.up, "Up"),
            (keyboard.Key.down, "Down"),
            (keyboard.Key.left, "Left"),
            (keyboard.Key.right, "Right"),
            (keyboard.Key.delete, "Delete"),
            (keyboard.Key.home, "Home"),
            (keyboard.Key.end, "End"),
            (keyboard.Key.page_up, "PageUp"),
            (keyboard.Key.page_down, "PageDown"),
            (keyboard.Key.space, "Space"),
        )
        for candidate, label in labels:
            if key == candidate:
                return label
        char = getattr(key, "char", None)
        if char:
            return char.upper()
        key_name = getattr(key, "name", None)
        if isinstance(key_name, str):
            if _FUNCTION_KEY_PATTERN.fullmatch(key_name):
                return key_name.upper()
        return None

    @staticmethod
    def _key_action(key) -> str | None:
        from pynput import keyboard

        actions = (
            (keyboard.Key.enter, "press_enter"),
            (keyboard.Key.tab, "press_tab"),
            (keyboard.Key.esc, "press_escape"),
            (keyboard.Key.up, "press_up"),
            (keyboard.Key.down, "press_down"),
            (keyboard.Key.left, "press_left"),
            (keyboard.Key.right, "press_right"),
            (keyboard.Key.delete, "press_delete"),
            (keyboard.Key.home, "press_home"),
            (keyboard.Key.end, "press_end"),
            (keyboard.Key.page_up, "press_page_up"),
            (keyboard.Key.page_down, "press_page_down"),
        )
        for candidate, action in actions:
            if key == candidate:
                return action
        return None

    @staticmethod
    def _key_token(key) -> tuple[str, str]:
        char = getattr(key, "char", None)
        if char:
            return ("char", str(char))
        key_name = getattr(key, "name", None)
        if isinstance(key_name, str):
            return ("key", key_name)
        return ("object", repr(key))

    def _is_recording_hotkey(self, shortcut: str) -> bool:
        """SnapStep 自己的热键（开始/停止、暂停、备注）不写入步骤。"""
        targets = (
            self.config.hotkey,
            getattr(self.config, "pause_hotkey", ""),
            getattr(self.config, "note_hotkey", ""),
        )
        return any(
            self._hotkey_matches(spec, shortcut) for spec in targets if spec
        )

    def _hotkey_matches(self, spec: str, shortcut: str) -> bool:
        parts = spec.split("+")
        *mods, key = parts
        labels = {
            "ctrl": "Ctrl",
            "ctrl_l": "Ctrl",
            "ctrl_r": "Ctrl",
            "alt": "Alt",
            "alt_l": "Alt",
            "alt_r": "Alt",
            "shift": "Shift",
            "shift_l": "Shift",
            "shift_r": "Shift",
            "cmd": "Win",
            "cmd_l": "Win",
            "cmd_r": "Win",
        }
        converted_mods = [labels.get(part.strip("<>").lower(), "") for part in mods]
        converted_key = key.strip("<>")
        if len(converted_key) == 1:
            converted_key = converted_key.upper()
        else:
            converted_key = converted_key.upper()
        expected = "+".join([item for item in converted_mods if item] + [converted_key])
        return expected.casefold() == shortcut.casefold()

    @staticmethod
    def _modifier_name(key) -> str | None:
        from pynput import keyboard

        if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r, keyboard.Key.ctrl):
            return "ctrl"
        if key in (keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt):
            return "alt"
        if key in (keyboard.Key.shift_l, keyboard.Key.shift_r, keyboard.Key.shift):
            return "shift"
        if key in (keyboard.Key.cmd_l, keyboard.Key.cmd_r, keyboard.Key.cmd):
            return "win"
        return None

    # ---------- 键入段结算 ----------

    def _arm_flush_timer(self) -> None:
        self._cancel_flush_timer()
        timer = threading.Timer(TYPING_FLUSH_SECONDS, self._flush_typing)
        timer.daemon = True
        timer.start()
        self._flush_timer = timer

    def _cancel_flush_timer(self) -> None:
        if self._flush_timer is not None:
            self._flush_timer.cancel()
            self._flush_timer = None

    def _flush_typing(self) -> None:
        self._cancel_flush_timer()
        with self._lock:
            if self._run_is_secret:
                text = "•" * self._secret_len
                secret = True
            else:
                text = self._typing
                secret = False
            self._typing = ""
            self._secret_len = 0
            self._run_is_secret = False
        if text:
            self.agg.append_text(text, is_secret=secret)

    # ---------- 收尾：选片 + 过滤无效点击 + 重编号 ----------

    # 平均像素差阈值：与上一步画面差异 < 2.0 视为「没有新信息」
    IDLE_DIFF_THRESHOLD = 2.0
    # 立即帧与稳定帧差异 > 4.0 视为「点击带来了明显的新状态」
    CHANGE_DIFF_THRESHOLD = 4.0

    def finalize_session(self) -> Session:
        """停止后统一处理：为每步选帧、剔除无效点击、重新编号。

        选帧规则：默认用立即帧（用户点击时看到的界面，Scribe 语义）；
        但若立即帧与上一步选中的画面几乎相同、而稳定帧明显不同
        （典型：点了链接等慢页面加载），说明新信息在稳定帧里，改用稳定帧。
        """

        session = self.agg.session
        kept: list[Step] = []
        removed: list[Step] = []
        prev_image: str | None = None
        for step in session.steps:
            step.screenshot = self._select_frame(step, prev_image)
            if kept and self._is_idle_click(step, kept[-1]):
                log_info(f"step {step.index}: dropped as idle click")
                removed.append(step)
                continue
            kept.append(step)
            if step.screenshot:
                prev_image = step.screenshot
        for i, step in enumerate(kept, 1):
            step.index = i
        session.steps = kept
        self._cleanup_candidate_files(kept, removed)
        return session

    def _cleanup_candidate_files(self, kept: list[Step], removed: list[Step]) -> None:
        """删除未选用的候选截图；保留最终 screenshot，避免会话目录无限膨胀。"""
        retained = {step.screenshot for step in kept if step.screenshot}
        all_steps = [*kept, *removed]
        for step in all_steps:
            for relative_path in (step.cand_immediate, step.cand_settled):
                if not relative_path or relative_path in retained:
                    continue
                path = self.session_dir / relative_path
                try:
                    path.unlink(missing_ok=True)
                except OSError as exc:
                    log_error(f"candidate cleanup failed for {path}: {exc}")

    def _select_frame(self, step: Step, prev_image: str | None) -> str | None:
        a, b = step.cand_immediate, step.cand_settled
        if a is None and b is None:
            # 旧会话或隐私模式：保持已有选片，绝不能覆盖成 None
            return step.screenshot
        if a is None:
            return b
        if b is None:
            return a
        if prev_image is not None:
            try:

                prev = self.session_dir / prev_image
                if prev.exists():
                    diff_prev_a = mean_diff(prev, self.session_dir / a)
                    diff_a_b = mean_diff(
                        self.session_dir / a, self.session_dir / b
                    )
                    if (
                        diff_prev_a < self.IDLE_DIFF_THRESHOLD
                        and diff_a_b > self.CHANGE_DIFF_THRESHOLD
                    ):
                        return b
            except Exception as exc:
                log_error(f"step {step.index} frame select failed: {exc}")
        return a

    def _is_idle_click(self, step: Step, prev: Step) -> bool:
        """无效点击判定：本步无键入、无密码输入，且画面与上一步基本相同。"""
        if not self.config.capture.filter_idle_clicks:
            return False
        if step.typed_runs:
            return False
        if step.screenshot and prev.screenshot:
            try:

                return (
                    mean_diff(
                        self.session_dir / prev.screenshot,
                        self.session_dir / step.screenshot,
                    )
                    < self.IDLE_DIFF_THRESHOLD
                )
            except Exception:
                return False
        if not step.screenshot and not prev.screenshot:
            # 隐私模式下没有图像可比：窗口相同且没有任何输入视为无效
            return step.window_title == prev.window_title
        return False
