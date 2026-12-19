"""系统托盘 + 全局快捷键 + 录制悬浮提示。"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, Qt, Signal
from PySide6.QtGui import QAction, QIcon

from ..hotkeys import DEFAULT_HOTKEY, safe_hotkey, validate_hotkey
from ..i18n import set_language, tr
from ..log import log_error, log_info

RESOURCES = Path(__file__).resolve().parents[1] / "resources"

__all__ = ["DEFAULT_HOTKEY", "TrayApp", "run_gui", "safe_hotkey", "validate_hotkey"]


def set_dpi_awareness() -> None:
    """声明 per-monitor DPI 感知，保证 pynput 物理像素与截屏一致（仅 Windows）。

    参数为固定常量，不引入任何外部输入。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _tray_icon_path(recording: bool) -> str:
    name = "icon_rec.png" if recording else "icon.png"
    return str(RESOURCES / name)


class _HotkeyHandle:
    """RegisterHotKey 线程句柄：stop 时投递 WM_QUIT 结束消息循环。

    热键随注册线程退出自动注销（hwnd=None 时与线程绑定）。
    """

    def __init__(self, thread: threading.Thread) -> None:
        self.thread = thread

    def stop(self) -> None:
        import ctypes

        if self.thread.ident:
            ctypes.windll.user32.PostThreadMessageW(self.thread.ident, 0x0012, 0, 0)
        self.thread.join(timeout=1)


class TrayApp(QObject):
    toggle_requested = Signal()
    pause_requested = Signal()
    note_requested = Signal()
    recording_warning = Signal(str)
    step_captured = Signal(object)
    update_check_finished = Signal(object)
    work_finished = Signal()

    def __init__(self) -> None:
        QObject.__init__(self)
        self.toggle_requested.connect(self.toggle)
        self.pause_requested.connect(self._toggle_pause)
        self.note_requested.connect(self._add_note)
        self.recording_warning.connect(lambda text: self.tray.showMessage(tr("录制提示"), text))
        self.step_captured.connect(self._on_step)
        from PySide6.QtGui import QAction, QIcon
        from PySide6.QtWidgets import (
            QApplication,
            QLabel,
            QMenu,
            QSystemTrayIcon,
            QWidgetAction,
        )

        from ..config import load_config
        from .theme import apply_theme
        from .widgets import Capsule, NotePopover, ProgressCard, Toast

        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setApplicationName("SnapStep")
        self.app.setWindowIcon(QIcon(_tray_icon_path(False)))
        apply_theme(self.app)
        self.update_check_finished.connect(self._show_update_notice)

        self.config = load_config()
        set_language(self.config.language)
        self.recorder = None
        self.last_session_dir: Path | None = None
        self._hotkey = None  # pynput GlobalHotKeys 实例
        self._hotkey_status = tr("全局快捷键尚未启动。")
        self._busy = False
        self.progress = ProgressCard()
        self.capsule = Capsule()
        self.toast = Toast()
        self._note_popover = NotePopover()
        self.capsule.pause_button.clicked.connect(self._toggle_pause)
        self.capsule.note_button.clicked.connect(self._add_note)
        self.capsule.stop_button.clicked.connect(self.toggle)

        self.tray = QSystemTrayIcon(QIcon(_tray_icon_path(False)))
        self.menu = QMenu()
        # QAction 必须挂 parent：否则 __init__ 返回后被 GC 回收，菜单只剩第一项
        self.menu_status = QLabel("SnapStep")
        self.menu_status.setContentsMargins(8, 4, 8, 4)
        self.menu_status_action = QWidgetAction(self.menu)
        self.menu_status_action.setDefaultWidget(self.menu_status)

        self.action_toggle = QAction(tr("开始录制"), self.menu)
        self.action_toggle.triggered.connect(self.toggle)
        self.action_pause = QAction(tr("暂停录制"), self.menu)
        self.action_pause.triggered.connect(self._toggle_pause)
        self.action_note = QAction(tr("添加备注…"), self.menu)
        self.action_note.triggered.connect(self._add_note)

        self.menu_recent = QMenu(tr("最近的教程"), self.menu)
        self.menu_recent.aboutToShow.connect(self._fill_recent_menu)
        self.action_recent_edit = QAction(tr("继续编辑上次录制"), self.menu_recent)
        self.action_recent_edit.triggered.connect(self._edit_last)
        self.action_recent_open = QAction(tr("打开会话文件夹"), self.menu_recent)
        self.action_recent_open.triggered.connect(self._open_sessions_dir)
        self.action_recent_export = QAction(tr("导出上次会话"), self.menu_recent)
        self.action_recent_export.triggered.connect(self._export_last)

        self.action_settings = QAction(tr("设置…"), self.menu)
        self.action_settings.triggered.connect(self._open_settings)
        self.action_updates = QAction(tr("检查更新"), self.menu)
        self.action_updates.triggered.connect(self._check_for_updates)

        self.update_notice = QLabel()
        self._available_update = None
        self.update_notice.setOpenExternalLinks(True)
        self.update_notice.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
        self.update_notice.setTextFormat(Qt.RichText)
        self.update_notice.setContentsMargins(8, 4, 8, 4)
        self.update_notice.setVisible(False)
        self.update_notice_action = QWidgetAction(self.menu)
        self.update_notice_action.setDefaultWidget(self.update_notice)
        self.update_notice_action.setVisible(False)

        self.action_quit = QAction(tr("退出"), self.menu)
        self.action_quit.triggered.connect(self._quit)

        for item in (
            self.menu_status_action,
            None,
            self.action_toggle,
            self.action_pause,
            self.action_note,
            None,
            self.menu_recent.menuAction(),
            None,
            self.action_settings,
            self.action_updates,
            self.update_notice_action,
            None,
            self.action_quit,
        ):
            if item is None:
                self.menu.addSeparator()
            else:
                self.menu.addAction(item)
        self.menu.aboutToShow.connect(self._refresh_menu)

        self.tray.setContextMenu(self.menu)
        self.tray.setToolTip(tr("SnapStep — 录屏生成图文教程"))
        self.tray.show()
        self._start_hotkey()
        self._refresh_language()

    # ---------- 菜单 ----------

    def _refresh_language(self) -> None:
        set_language(self.config.language)
        for action, source in (
            (self.action_note, "添加备注…"),
            (self.action_recent_edit, "继续编辑上次录制"),
            (self.action_recent_open, "打开会话文件夹"),
            (self.action_recent_export, "导出上次会话"),
            (self.action_settings, "设置…"),
            (self.action_updates, "检查更新"),
            (self.action_quit, "退出"),
        ):
            action.setText(tr(source))
        self.menu_recent.setTitle(tr("最近的教程"))
        self.tray.setToolTip(tr("SnapStep — 录屏生成图文教程"))
        self.capsule.retranslate()
        self.toast.retranslate()
        self._note_popover.retranslate()
        if self._available_update is not None:
            self._show_update_notice(self._available_update)
        self._refresh_menu()

    def _refresh_menu(self) -> None:
        """按录制状态刷新菜单：待机隐藏暂停/备注，并显示快捷键提示。"""
        from ..hotkeys import display_hotkey

        recording = self.recorder is not None
        paused = recording and self.recorder.paused
        self.action_pause.setText(tr("继续录制") if paused else tr("暂停录制"))
        self.action_pause.setVisible(recording)
        self.action_note.setVisible(recording)
        self.action_toggle.setText(tr("停止录制") if recording else tr("开始录制"))
        self.action_toggle.setEnabled(not self._busy)
        self.action_recent_edit.setEnabled(not self._busy and not recording)
        self.action_recent_export.setEnabled(not self._busy and not recording)
        self.action_settings.setEnabled(not self._busy)
        self.action_quit.setEnabled(not self._busy)
        prefix = tr("SnapStep · 正在录制") if recording else "SnapStep"
        if recording and self.recorder.paused:
            prefix = tr("SnapStep · 已暂停")
        self.menu_status.setText(tr("SnapStep · 正在处理教程") if self._busy else prefix)
        self.action_toggle.setShortcut(display_hotkey(self.config.hotkey))
        self.action_pause.setShortcut(display_hotkey(self.config.pause_hotkey))
        self.action_note.setShortcut(display_hotkey(self.config.note_hotkey))
        self.capsule.tooltips(
            self.config.hotkey, self.config.pause_hotkey, self.config.note_hotkey
        )

    def _fill_recent_menu(self) -> None:
        from ..recents import recent_sessions

        self.menu_recent.clear()
        entries = recent_sessions(3)
        if not entries:
            empty = QAction(tr("还没有录制过教程"), self.menu_recent)
            empty.setEnabled(False)
            self.menu_recent.addAction(empty)
        for entry in entries:
            action = QAction(f"{entry.title} · {entry.subtitle}", self.menu_recent)
            action.triggered.connect(
                lambda _checked=False, d=entry.dir: self._open_session(d)
            )
            self.menu_recent.addAction(action)
        self.menu_recent.addSeparator()
        self.menu_recent.addAction(self.action_recent_edit)
        self.menu_recent.addAction(self.action_recent_open)
        self.menu_recent.addAction(self.action_recent_export)

    def _open_session(self, session_dir: Path) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(session_dir)))

    # ---------- 录制 ----------

    def toggle(self) -> None:
        if self._busy or self._note_popover.isVisible():
            return
        if self.recorder is None:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        from ..config import load_config
        from ..recorder import Recorder

        self.config = load_config()
        self.recorder = Recorder(self.config)
        self.recorder.on_warning = self.recording_warning.emit
        self.recorder.on_step_captured = self.step_captured.emit
        self.recorder.excluded_window = int(self.capsule.widget.winId())
        if sys.platform == "win32":
            import ctypes

            # 录制条和整理提示只在本机显示，避免覆盖教程内的操作目标。
            for window in (self.capsule.widget, self.progress):
                ctypes.windll.user32.SetWindowDisplayAffinity(
                    ctypes.c_void_p(int(window.winId())), 0x11
                )
        try:
            self.recorder.start()
        except Exception as exc:
            self.recorder = None
            log_error(f"recording start failed: {exc}")
            self.tray.showMessage(
                tr("无法开始录制"),
                tr('{error}\n可尝试检查全局输入权限后重新启动。', error=exc),
                QSystemTrayIcon.Critical,
                7000,
            )
            return
        log_info("recording started")
        self.action_toggle.setText(tr("停止录制"))
        self.tray.setToolTip(tr("SnapStep — 录制中"))
        self.tray.setIcon(QIcon(_tray_icon_path(True)))
        self._refresh_menu()
        self.capsule.show(
            opacity=self.config.capture.capsule_opacity,
            avoid=self.config.capture.capsule_avoid,
        )

    def _toggle_pause(self) -> None:
        if self.recorder is None:
            return
        if self.recorder.paused:
            self.recorder.resume()
            paused = False
            self.action_pause.setText(tr("暂停录制"))
            self.tray.setToolTip(tr("SnapStep — 录制中"))
        else:
            self.recorder.pause()
            paused = True
            self.action_pause.setText(tr("继续录制"))
            self.tray.setToolTip(tr("SnapStep — 已暂停"))
        self.capsule.set_paused(paused)
        self._refresh_menu()

    def _add_note(self) -> None:
        if self.recorder is None or self._note_popover.isVisible():
            return
        from PySide6.QtWidgets import QSystemTrayIcon

        auto_paused = not self.recorder.paused
        if auto_paused:
            self._toggle_pause()
        try:
            text = self._note_popover.ask(self.capsule.anchor())
            if not text:
                return
            step = self.recorder.add_note(text)
            if step is None:
                self.tray.showMessage(
                    tr("备注未添加"),
                    tr("录制可能已经结束，请重新操作。"),
                    QSystemTrayIcon.Warning,
                    4000,
                )
                return
            self.capsule.set_steps(step.index)
        finally:
            if auto_paused and self.recorder is not None and self.recorder.paused:
                self._toggle_pause()

    def _background(self, operation):
        """让 Qt 继续处理绘制和窗口消息，所有 QWidget 操作都在主线程。"""
        loop = QEventLoop()
        result = None
        error = None

        def run():
            nonlocal result, error
            try:
                result = operation()
            except Exception as exc:
                error = exc
            finally:
                self.work_finished.emit()

        self.work_finished.connect(loop.quit, Qt.QueuedConnection)
        try:
            threading.Thread(target=run).start()
            loop.exec()
        finally:
            self.work_finished.disconnect(loop.quit)
        if error is not None:
            raise error
        return result

    def _stop_recording(self) -> None:
        if self.recorder is None or self._busy:
            return
        recorder = self.recorder
        self.recorder = None
        self._busy = True
        self.capsule.hide()
        self.toast.hide()
        self.action_pause.setText(tr("暂停录制"))
        self.tray.setIcon(QIcon(_tray_icon_path(False)))
        self.tray.setToolTip(tr("SnapStep — 录屏生成图文教程"))
        self._refresh_menu()
        session_dir = recorder.session_dir
        if recorder.video:
            self.progress.stage(
                tr("录制已结束，正在提取画面"), tr("正在根据操作时间选图并保存本地视频。")
            )
        else:
            self.progress.stage(
                tr("录制已结束，正在整理截图"), tr("筛选画面，合并连续滚动并保存录制。")
            )
        try:
            session, session_dir = self._background(recorder.stop_and_save)
            self.last_session_dir = session_dir
            from PySide6.QtWidgets import QDialog

            from ..cli import draft_copy
            from ..models import Session
            from .session_editor import SessionEditorDialog

            self.progress.stage(
                tr("正在生成步骤说明"),
                tr("共 {count} 步，稍后可核对文字和截图。", count=len(session.steps)),
            )
            editable_session = Session.from_dict(session.to_dict())
            try:
                self._background(lambda: draft_copy(editable_session, session_dir, self.config))
            except Exception as exc:
                log_error(f"draft copy failed, editor shows blank fields: {exc}")
            editor = SessionEditorDialog(
                editable_session,
                session_dir,
                allow_capture=not self.config.privacy.privacy_mode,
                config=self.config,
            )
            if recorder.video and recorder.video.error:
                editor.status_label.setText(recorder.video.error)
            elif recorder.warning:
                editor.status_label.setText(recorder.warning)
            self.progress.hide()
            if editor.exec() == QDialog.DialogCode.Accepted:
                self._export(session_dir, editable_session)
        except Exception as exc:
            self._report_failure(exc, session_dir)
        finally:
            self.progress.hide()
            self._busy = False
            self._refresh_menu()

    def _export(self, session_dir, session=None) -> None:
        from ..cli import generate_and_export
        from ..models import Session

        fmt = self.config.export.format.upper()
        self.progress.stage(
            tr("正在导出教程"),
            tr("正在标注截图并写入 {format} 文件，完成后可打开文件夹。", format=fmt),
        )
        used, paths = self._background(
            lambda: generate_and_export(
                session or Session.load(session_dir), session_dir, self.config
            )
        )
        target = paths[0].parent if paths else session_dir
        self.toast.show(
            f"{paths[0].name if paths else tr('导出完成')} · {target}",
            lambda: self._open_session(target),
        )
        log_info(f"export finished ({used})")

    def _report_failure(self, exc, session_dir) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        from ..export import ExportError

        message = tr('{error}\n录制目录：{directory}', error=exc, directory=session_dir)
        if isinstance(exc, ExportError) and exc.paths:
            message += tr("\n已生成：\n") + "\n".join(map(str, exc.paths))
        log_error(f"session processing failed: {exc}")
        self.tray.showMessage(tr("教程处理失败"), message, QSystemTrayIcon.Critical, 8000)

    def _on_step(self, step) -> None:
        if self.recorder is None:
            return
        self.tray.setToolTip(tr('SnapStep — 已捕获 {count} 步', count=step.index))
        self.capsule.set_steps(step.index)

    # ---------- 快捷键 ----------

    def _start_hotkey(self) -> bool:
        """注册全局快捷键：开始/停止优先 Win32 RegisterHotKey（OS 级、最可靠），
        暂停与备注走 pynput GlobalHotKeys；任何一路失败都退回托盘菜单。"""
        old = self._hotkey
        if old is not None:
            old.stop()
            self._hotkey = None
        old_extra = getattr(self, "_hotkey_extra", None)
        if old_extra is not None:
            old_extra.stop()
            self._hotkey_extra = None
        self._hotkey_status = tr("全局快捷键不可用，请使用托盘菜单录制。")
        toggle_ok = self._try_register_hotkey()
        extra_ok = self._start_extra_hotkeys()
        if toggle_ok or extra_ok:
            combos = [safe_hotkey(self.config.pause_hotkey), safe_hotkey(self.config.note_hotkey)]
            if toggle_ok and extra_ok:
                self._hotkey_status = tr(
                    "快捷键 {hotkey} 已启用；暂停 {pause_hotkey}、备注 {note_hotkey} 已启用。",
                    hotkey=self.config.hotkey,
                    pause_hotkey=combos[0],
                    note_hotkey=combos[1],
                )
            elif toggle_ok:
                self._hotkey_status = tr(
                    "快捷键 {hotkey} 已启用；暂停/备注请用托盘菜单。", hotkey=self.config.hotkey
                )
            else:
                self._hotkey_status = tr("开始/停止请用托盘菜单；暂停与备注热键已启用。")
            return True
        # 两路都失败：整组退回 pynput 备用监听器（可能仍可用）
        return self._start_pynput_all()

    def _start_extra_hotkeys(self) -> bool:
        """用 pynput 注册暂停与备注热键；失败或不支持时返回 False。"""
        try:
            from pynput import keyboard
        except Exception:
            return False
        from ..hotkeys import hotkey_actions

        handlers = {
            "toggle": self._hotkey_fired,
            "pause": self._pause_hotkey_fired,
            "note": self._note_hotkey_fired,
        }
        actions = hotkey_actions(self.config)
        mapping = {
            spec: handlers[action]
            for spec, action in actions.items()
            if action in ("pause", "note")
        }
        if not mapping:
            return False
        try:
            self._hotkey_extra = keyboard.GlobalHotKeys(mapping)
            self._hotkey_extra.daemon = True
            self._hotkey_extra.start()
        except Exception as exc:
            self._hotkey_extra = None
            log_error(f"hotkey: extra GlobalHotKeys failed: {exc}")
            return False
        log_info(f"hotkey: extra GlobalHotKeys on {sorted(mapping)}")
        return True

    def _start_pynput_all(self) -> bool:
        try:
            from pynput import keyboard
        except Exception:
            log_error("hotkey: pynput unavailable, tray menu only")
            self._hotkey_status = tr("全局快捷键不可用，请使用托盘菜单录制。")
            return False
        from ..hotkeys import hotkey_actions

        combo = safe_hotkey(self.config.hotkey)
        try:
            handlers = {
                "toggle": self._hotkey_fired,
                "pause": self._pause_hotkey_fired,
                "note": self._note_hotkey_fired,
            }
            mapping = {
                spec: handlers[action]
                for spec, action in hotkey_actions(self.config).items()
            }
            self._hotkey = keyboard.GlobalHotKeys(mapping)
            self._hotkey.daemon = True
            self._hotkey.start()
        except Exception as exc:
            self._hotkey = None
            self._hotkey_status = tr('全局快捷键启动失败：{error}。请使用托盘菜单录制。', error=exc)
            log_error(f"hotkey: GlobalHotKeys failed: {exc}")
            return False
        self._hotkey_status = tr('快捷键 {hotkey} 已由备用监听器接管。', hotkey=combo)
        log_info(f"hotkey: GlobalHotKeys fallback on {combo}")
        return True

    def _try_register_hotkey(self) -> bool:
        """用 Win32 RegisterHotKey 注册热键（线程内消息循环）。

        组合键经 safe_hotkey 白名单校验后解析，vk 码只来自白名单词表，
        不存在外部输入直达 FFI 的路径。Ctrl+Alt+S 之类的修饰键组合才会走到这里。
        """
        if sys.platform != "win32":
            return False
        import ctypes
        from ctypes import wintypes

        MOD = {"alt": 0x0001, "ctrl": 0x0002, "shift": 0x0004, "cmd": 0x0008}
        parts = safe_hotkey(self.config.hotkey).split("+")
        *mods, key = parts
        mod_bits = 0
        for m in mods:
            name = m.strip("<>").lower()
            if name not in MOD:
                return False
            mod_bits |= MOD[name]
        if key.startswith("<f") and key[2:-1].isdigit():
            vk = 0x70 + int(key[2:-1]) - 1  # VK_F1 = 0x70
        elif len(key) == 1 and key.isalnum():
            vk = ord(key.upper())
        else:
            return False

        WM_HOTKEY = 0x0312
        user32 = ctypes.windll.user32

        registered = threading.Event()
        registration_lock = threading.Lock()
        registration = {"succeeded": False, "timed_out": False}

        def _loop() -> None:
            if not user32.RegisterHotKey(None, 0xB00B, mod_bits, vk):
                log_error("hotkey: RegisterHotKey failed (conflict?)")
                registered.set()
                return
            with registration_lock:
                if registration["timed_out"]:
                    user32.UnregisterHotKey(None, 0xB00B)
                    registered.set()
                    return
                registration["succeeded"] = True
                registered.set()
            msg = wintypes.MSG()
            log_info(f"hotkey: RegisterHotKey active ({parts})")
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    self._hotkey_fired()

        thread = threading.Thread(target=_loop, daemon=True)
        thread.start()
        if not registered.wait(timeout=2):
            with registration_lock:
                if registered.is_set():
                    succeeded = registration["succeeded"]
                else:
                    registration["timed_out"] = True
                    succeeded = False
                    log_error("hotkey: RegisterHotKey timed out")
            if not succeeded:
                return False
        if not registration["succeeded"]:
            thread.join(timeout=0.1)
            return False
        self._hotkey = _HotkeyHandle(thread)
        self._hotkey_status = tr('快捷键 {hotkey} 已启用。', hotkey=self.config.hotkey)
        return True

    def _hotkey_fired(self) -> None:
        # 热键线程里触发，经信号队列转回 Qt 主线程执行
        self.toggle_requested.emit()

    def _pause_hotkey_fired(self) -> None:
        self.pause_requested.emit()

    def _note_hotkey_fired(self) -> None:
        self.note_requested.emit()

    # ---------- 菜单动作 ----------

    def _check_for_updates(self) -> None:
        thread = getattr(self, "_update_thread", None)
        if thread is not None and thread.is_alive():
            return

        def check() -> None:
            from ..updates import check_for_update

            self.update_check_finished.emit(check_for_update())

        self._update_thread = threading.Thread(target=check, daemon=True)
        self._update_thread.start()

    def _show_update_notice(self, update) -> None:
        if update is None:
            return
        self._available_update = update
        version = update.version
        url = update.release_url
        from .theme import TOKENS, current_theme

        muted = TOKENS[current_theme()]["muted_foreground"]
        highlight = "#b8860b" if current_theme() == "light" else "#f2c94c"
        version_text = tr("有新版本 v{version}", version=version)
        release_notes = tr("查看更新内容")
        self.update_notice.setText(
            f'<span style="color:{highlight}">{version_text}</span> · '
            f'<a style="color:{muted}" href="{url}">{release_notes}</a>'
        )
        self.update_notice.setStyleSheet("font-size:12px;")
        self.update_notice.setVisible(True)
        self.update_notice_action.setVisible(True)
        log_info(f"update available: {version}")

    def _open_sessions_dir(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from ..config import sessions_dir

        sessions_dir().mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(sessions_dir())))

    def _find_last_session(self) -> Path | None:
        if self.last_session_dir is not None:
            return self.last_session_dir
        from ..config import sessions_dir

        candidates = sorted(sessions_dir().glob("*/session.json"))
        return candidates[-1].parent if candidates else None

    def _edit_last(self):
        from PySide6.QtWidgets import QDialog

        from ..models import Session
        from ..writer import TemplateWriter
        from .session_editor import SessionEditorDialog

        directory = self._find_last_session()
        if self._busy or self.recorder:
            return
        if not directory:
            self.tray.showMessage("SnapStep", tr("还没有可编辑的录制。"))
            return
        self._busy = True
        self._refresh_menu()
        try:
            session = Session.load(directory)
            if session.interrupted:
                from ..video import recover_draft

                self.progress.stage(tr("正在恢复录制"), tr("从本机录像中提取可用画面。"))
                missing = self._background(
                    lambda: recover_draft(directory, session, self.config.capture)
                )
                self.progress.hide()
                self.tray.showMessage(
                    tr("已恢复草稿"),
                    tr(
                        "共 {count} 步，{missing} 步无截图。",
                        count=len(session.steps), missing=missing,
                    ),
                )
            TemplateWriter(self.config.api.language).write(session)
            editor = SessionEditorDialog(session, directory, not self.config.privacy.privacy_mode,
                                         config=self.config)
            if editor.exec() == QDialog.DialogCode.Accepted:
                self._export(directory, session)
        except Exception as exc:
            self._report_failure(exc, directory)
        finally:
            self.progress.hide()
            self._busy = False
            self._refresh_menu()

    def _export_last(self) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        if self._busy or self.recorder is not None:
            return
        target = self._find_last_session()
        if target is None:
            self.tray.showMessage(
                "SnapStep", tr("还没有可导出的会话"), QSystemTrayIcon.Warning, 4000
            )
            return
        self._busy = True
        self.toast.hide()
        self._refresh_menu()
        try:
            self._export(target)
        except Exception as exc:
            self._report_failure(exc, target)
        finally:
            self.progress.hide()
            self._busy = False
            self._refresh_menu()

    def _open_settings(self) -> None:
        from PySide6.QtWidgets import QSystemTrayIcon

        if self.recorder is not None:
            self.tray.showMessage(
                "SnapStep", tr("录制中，请先停止再修改设置"), QSystemTrayIcon.Warning, 4000
            )
            return
        from ..config import load_config
        from .settings import SettingsDialog

        dialog = SettingsDialog()
        if dialog.run():
            self.config = load_config()
            self._refresh_language()
            self._start_hotkey()
            from ..config import config_path

            self.tray.showMessage(
                tr("设置已保存"),
                tr('配置文件：{path}\n{status}', path=config_path(), status=self._hotkey_status),
                QSystemTrayIcon.Information,
                6000,
            )

    def _quit(self) -> None:
        if self.recorder is not None:
            self.recorder.stop_and_save()
        if self._hotkey is not None:
            self._hotkey.stop()
        self.app.quit()


def _acquire_single_instance() -> bool:
    """命名互斥体防双开：双开会让热键触发两次（开+停互相抵消），表现像「没反应」。"""
    if sys.platform != "win32":
        return True
    import ctypes

    ctypes.windll.kernel32.CreateMutexW(None, False, "SnapStep_SingleInstance_Mutex")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def run_gui() -> int:
    from ..config import load_config

    set_language(load_config().language)
    set_dpi_awareness()
    if not _acquire_single_instance():
        log_error("single instance check: already running")
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None, tr("SnapStep 已在运行（看系统托盘图标）。"), "SnapStep", 0x40
        )
        return 0
    from PySide6.QtWidgets import QApplication

    QApplication(sys.argv)
    tray_app = TrayApp()
    return tray_app.app.exec()
