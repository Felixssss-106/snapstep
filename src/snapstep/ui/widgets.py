"""桌面小组件：录制胶囊、备注弹层、导出完成 toast。

全部是无边框、透明背景的自绘窗口（FramelessWindowHint + WA_TranslucentBackground），
不依赖系统气泡，颜色取自 theme.TOKENS。
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFrame


def _tokens() -> dict[str, str]:
    from .theme import TOKENS, current_theme

    return TOKENS[current_theme()]


def _icon(name: str, color: str | None = None):
    from . import icons

    return icons.icon(name, color)


class _DragFrame(QFrame):
    """可拖动的无边框卡片：在非按钮区域按下拖动。"""

    def __init__(self) -> None:
        super().__init__()
        self._offset: QPoint | None = None

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        if event.button() == Qt.LeftButton:
            self._offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._offset = None
        super().mouseReleaseEvent(event)


class Capsule:
    """录制中的右上角悬浮胶囊：状态圆点、计时、步数、暂停/备注/停止。

    可拖动，位置在本次运行内记住；已暂停时圆点变灰并显示「已暂停」。
    """

    def __init__(self) -> None:
        from PySide6.QtWidgets import QHBoxLayout, QLabel

        self._elapsed = 0
        self._steps = 0
        self._paused = False
        self._moved_once = False
        self._last_pos: QPoint | None = None

        self.widget = _DragFrame()
        self.widget.setObjectName("capsule")
        self.widget.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.widget.setAttribute(Qt.WA_TranslucentBackground)
        self.widget.setFixedHeight(40)

        layout = QHBoxLayout(self.widget)
        layout.setContentsMargins(14, 0, 6, 0)
        layout.setSpacing(8)

        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.state_label = QLabel("已暂停")
        self.state_label.setVisible(False)
        self.time_label = QLabel("00:00")
        self.count_label = QLabel("0 步")
        sep = QFrame()
        sep.setFixedSize(1, 16)
        self._sep = sep

        self.pause_button = self._icon_button("pause")
        self.note_button = self._icon_button("message-square-plus")
        self.stop_button = self._icon_button("square", danger=True)

        for widget in (
            self.dot,
            self.state_label,
            self.time_label,
            self.count_label,
            sep,
            self.pause_button,
            self.note_button,
            self.stop_button,
        ):
            layout.addWidget(widget)

        self._style()
        self._place_default()
        self._timer = QTimer()
        self._timer.timeout.connect(self._tick)

    @staticmethod
    def _icon_button(name: str, danger: bool = False):
        from PySide6.QtWidgets import QPushButton

        button = QPushButton()
        button.setFixedSize(28, 28)
        button.setCursor(Qt.PointingHandCursor)
        button.setIcon(_icon(name))
        button.setProperty("capsule_icon", True)
        button.setProperty("danger", True if danger else False)
        if danger:
            button.setIcon(_icon(name, "#e7000b"))
        return button

    def _style(self) -> None:
        tokens = _tokens()
        muted = tokens["muted_foreground"]
        dot_color = muted if self._paused else "#F53F3F"
        self.dot.setStyleSheet(f"background:{dot_color};border-radius:4px;")
        self.state_label.setStyleSheet(
            f"font-size:13px;font-weight:500;color:{tokens['foreground']};"
        )
        self.time_label.setStyleSheet(
            f"font-family:'Cascadia Mono',Consolas,monospace;font-size:13px;"
            f"font-weight:500;color:{tokens['foreground']};"
        )
        self.count_label.setStyleSheet(f"font-size:12px;color:{muted};")
        self._sep.setStyleSheet(f"background:{tokens['border']};")
        self.widget.setStyleSheet(
            f"QFrame#capsule{{background:{tokens['popover']};"
            f"border:1px solid {tokens['border']};border-radius:20px;}}"
            f"QLabel{{background:transparent;border:0;color:{tokens['foreground']};}}"
            f"QPushButton{{background:transparent;border:0;border-radius:6px;}}"
            f"QPushButton:hover{{background:{tokens['muted']};}}"
            f"QPushButton[danger=\"true\"]{{background:{tokens['destructive_bg']};}}"
            f"QPushButton[danger=\"true\"]:hover{{background:{tokens['destructive_hover']};}}"
        )

    def _place_default(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        self.widget.adjustSize()
        self.widget.move(screen.right() - self.widget.width() - 16, screen.top() + 16)

    # -- 状态 --
    def show(self) -> None:
        self._elapsed = 0
        self._steps = 0
        self._paused = False
        self.state_label.setVisible(False)
        self.pause_button.setIcon(_icon("pause"))
        self._update_labels()
        self._style()
        self.widget.adjustSize()
        if not self._moved_once:
            self._place_default()
        self.widget.show()
        self._timer.start(1000)

    def hide(self) -> None:
        self._timer.stop()
        self._last_pos = self.widget.pos()
        self.widget.hide()

    def anchor(self):
        """备注弹层的锚点：胶囊下方。"""
        return self.widget.frameGeometry()

    def set_steps(self, count: int) -> None:
        self._steps = count
        self._update_labels()

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self.state_label.setVisible(paused)
        self.pause_button.setIcon(_icon("play" if paused else "pause"))
        self._style()
        self.widget.adjustSize()

    def tooltips(self, hotkey: str, pause_hotkey: str, note_hotkey: str) -> None:
        from ..hotkeys import display_hotkey

        self.pause_button.setToolTip(
            f"{'继续' if self._paused else '暂停'}录制（{display_hotkey(pause_hotkey)}）"
        )
        self.note_button.setToolTip(f"添加备注（{display_hotkey(note_hotkey)}）")
        self.stop_button.setToolTip(f"停止录制（{display_hotkey(hotkey)}）")

    def _tick(self) -> None:
        if not self._paused:
            self._elapsed += 1
        self._update_labels()

    def _update_labels(self) -> None:
        minutes, seconds = divmod(self._elapsed, 60)
        self.time_label.setText(f"{minutes:02d}:{seconds:02d}")
        self.count_label.setText(f"{self._steps} 步")


class Toast:
    """右下角导出完成提示：图标 + 标题 + 说明 + 打开文件夹 / 关闭，自动消失。"""

    def __init__(self) -> None:
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

        self.widget = QFrame()
        self.widget.setObjectName("toast")
        self.widget.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.widget.setAttribute(Qt.WA_TranslucentBackground)
        self.widget.setFixedWidth(356)

        root = QHBoxLayout(self.widget)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)
        check = QLabel()
        check.setPixmap(_icon("circle-check", "#22a06b").pixmap(18, 18))
        check.setFixedWidth(20)
        root.addWidget(check, 0, Qt.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(2)
        self.title = QLabel("教程已导出")
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        body.addWidget(self.title)
        body.addWidget(self.detail)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.setContentsMargins(0, 10, 0, 0)
        self.open_button = QPushButton("打开文件夹")
        self.open_button.setCursor(Qt.PointingHandCursor)
        self.open_button.setProperty("outline", True)
        self.close_button = QPushButton("关闭")
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.setProperty("flat", True)
        for button in (self.open_button, self.close_button):
            button.setMinimumHeight(28)
            actions.addWidget(button)
        actions.addStretch(1)
        body.addLayout(actions)
        root.addLayout(body, 1)

        tokens = _tokens()
        self.widget.setStyleSheet(
            f"QFrame#toast{{background:{tokens['popover']};"
            f"border:1px solid {tokens['border']};border-radius:10px;}}"
            f"QLabel{{background:transparent;border:0;"
            f"color:{tokens['muted_foreground']};font-size:13px;}}"
            f"QPushButton{{background:transparent;border:1px solid transparent;"
            f"border-radius:8px;padding:0 10px;font-size:13px;"
            f"color:{tokens['foreground']};}}"
            f"QPushButton[outline=\"true\"]{{border:1px solid {tokens['border']};}}"
            f"QPushButton:hover{{background:{tokens['muted']};}}"
        )
        self.title.setStyleSheet(
            f"font-weight:500;font-size:13px;color:{tokens['foreground']};"
        )
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.close_button.clicked.connect(self.hide)
        self._on_open = None
        self.open_button.clicked.connect(self._open)

    def _open(self) -> None:
        if self._on_open is not None:
            try:
                self._on_open()
            except Exception:
                pass

    def show(self, detail: str, on_open) -> None:
        self.detail.setText(detail)
        self._on_open = on_open
        self.widget.adjustSize()
        screen = QApplication.primaryScreen().availableGeometry()
        self.widget.move(
            screen.right() - self.widget.width() - 16,
            screen.bottom() - self.widget.height() - 16,
        )
        self.widget.show()
        self.widget.raise_()
        self._timer.start(8000)

    def hide(self) -> None:
        self._timer.stop()
        self.widget.hide()


class NotePopover(QDialog):
    """在弹出的备注输入框里写一条备注（输入期间录制已自动暂停）。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        from PySide6.QtWidgets import (
            QHBoxLayout,
            QLabel,
            QPlainTextEdit,
            QPushButton,
            QVBoxLayout,
        )

        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(320)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)
        title = QLabel("添加备注")
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText("备注会作为独立步骤插入教程。")
        self.edit.setFixedHeight(72)
        hint = QLabel("输入期间录制自动暂停，关闭后继续。")
        hint.setWordWrap(True)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setProperty("flat", True)
        self.add_button = QPushButton("添加")
        self.add_button.setProperty("primary", True)
        for button in (self.cancel_button, self.add_button):
            button.setMinimumHeight(28)
            row.addWidget(button)
        root.addWidget(title)
        root.addWidget(self.edit)
        root.addWidget(hint)
        root.addLayout(row)

        tokens = _tokens()
        self.setStyleSheet(
            f"QDialog{{background:{tokens['popover']};border:1px solid {tokens['border']};"
            f"border-radius:8px;}}"
            f"QLabel{{background:transparent;color:{tokens['muted_foreground']};"
            f"font-size:12px;}}"
            f"QPlainTextEdit{{background:transparent;border:1px solid {tokens['input']};"
            f"border-radius:8px;padding:6px 10px;font-size:14px;"
            f"color:{tokens['foreground']};}}"
        )
        title.setStyleSheet(f"font-weight:500;font-size:14px;color:{tokens['foreground']};")
        self.add_button.setStyleSheet(
            f"QPushButton{{background:{tokens['primary']};"
            f"color:{tokens['primary_foreground']};border:0;border-radius:8px;"
            f"padding:0 10px;font-weight:500;}}"
        )
        self.cancel_button.setStyleSheet(
            f"QPushButton{{background:transparent;border:0;color:{tokens['foreground']};"
            f"border-radius:8px;padding:0 10px;}}"
        )

        self.cancel_button.clicked.connect(self.reject)

    def ask(self, anchor_rect) -> str | None:
        self.edit.clear()
        self.move(anchor_rect.left(), anchor_rect.bottom() + 8)
        if self.exec() != QDialog.Accepted:
            return None
        return self.edit.toPlainText().strip() or None

    def accept(self) -> None:  # noqa: D401 (Qt 覆写)
        if self.edit.toPlainText().strip():
            super().accept()
        else:
            self.reject()
