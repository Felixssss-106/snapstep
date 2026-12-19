"""桌面小组件：录制胶囊、备注弹层、导出完成 toast。

无边框窗口自行绘制不透明卡片，只有圆角外侧透明，
不依赖系统气泡，颜色取自 theme.TOKENS。
"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QDialog, QFrame

from ..i18n import tr


def _tokens() -> dict[str, str]:
    from .theme import TOKENS, current_theme

    return TOKENS[current_theme()]


def _icon(name: str, color: str | None = None):
    from . import icons

    return icons.icon(name, color)


class _Surface:
    """直接绘制窗口底板，避免透明顶层窗口只绘制子控件。"""

    def paintEvent(self, event) -> None:  # noqa: N802
        tokens = _tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(tokens["popover"]))
        painter.setPen(QPen(QColor(tokens["ring"]), 1))
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.drawRoundedRect(rect, 14, 14)
        painter.end()


class _DragFrame(_Surface, QFrame):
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

    可拖动，位置在本次运行内记住；已暂停时圆点变为琥珀色并显示「已暂停」。
    """

    def __init__(self) -> None:
        from PySide6.QtWidgets import QHBoxLayout, QLabel

        self._elapsed = 0
        self._steps = 0
        self._paused = False
        self._last_pos: QPoint | None = None

        self.widget = _DragFrame()
        self.widget.setObjectName("capsule")
        self.widget.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.widget.setAttribute(Qt.WA_TranslucentBackground)
        self.widget.setWindowFlag(Qt.WindowDoesNotAcceptFocus, True)
        self.widget.setFixedHeight(54)
        self.widget.setAttribute(Qt.WA_ShowWithoutActivating)

        layout = QHBoxLayout(self.widget)
        layout.setContentsMargins(16, 0, 9, 0)
        layout.setSpacing(8)

        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.state_label = QLabel(tr("录制中"))
        self.time_label = QLabel("00:00")
        self.count_label = QLabel(tr("0 步"))
        self.count_label.setMinimumWidth(46)
        self.count_label.setFixedHeight(26)
        self.count_label.setAlignment(Qt.AlignCenter)
        sep = QFrame()
        sep.setFixedSize(1, 16)
        self._sep = sep

        self.pause_button = self._icon_button("pause")
        self.pause_button.setFixedWidth(72)
        self.note_button = self._icon_button("message-square-plus")
        self.note_button.setText(tr(" 备注"))
        self.note_button.setFixedWidth(72)
        self.stop_button = self._icon_button("square", danger=True)
        self.stop_button.setText(tr(" 停止"))
        self.stop_button.setFixedWidth(76)
        self.stop_button.setIcon(_icon("square", "#ffffff"))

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

        self.retranslate()
        self._place_default()
        self._timer = QTimer()
        self._timer.timeout.connect(self._tick)
        self._watch = QTimer(self.widget)
        self._watch.setInterval(32)
        self._watch.timeout.connect(self._avoid_cursor)
        self._motion = QPropertyAnimation(self.widget, b"pos", self.widget)
        self._motion.setDuration(290)
        self._motion.setEasingCurve(QEasingCurve.OutCubic)
        self._rest = QElapsedTimer()
        self._motion.finished.connect(self._rest.start)

    def _avoid_cursor(self):
        if (self._paused or self.widget._offset is not None
                or QApplication.queryKeyboardModifiers() & Qt.ControlModifier
                or QApplication.mouseButtons() != Qt.NoButton):
            self._motion.stop()
            self._rest.start()
            return
        if self._motion.state() == QPropertyAnimation.Running:
            return
        if self._rest.isValid() and self._rest.elapsed() < 900:
            return
        point = QCursor.pos()
        frame = self.widget.frameGeometry()
        if not frame.adjusted(-35, -35, 35, 35).contains(point):
            return
        area = self.widget.screen().availableGeometry().adjusted(12, 12, -12, -12)
        if not area.contains(point) and QApplication.screenAt(point) != self.widget.screen():
            return
        origin = frame.topLeft()
        limit = area.bottomRight() - QPoint(frame.width() - 1, frame.height() - 1)

        def bounded(pos):
            return QPoint(max(area.left(), min(limit.x(), pos.x())),
                          max(area.top(), min(limit.y(), pos.y())))

        # 优先沿短边移开，避开屏幕边缘和任务栏。
        candidates = [bounded(origin + delta) for delta in (
            QPoint(0, -174), QPoint(0, 174), QPoint(-frame.width()-70, 0),
            QPoint(frame.width()+70, 0))]
        safe = [pos for pos in candidates if not frame.translated(pos - origin).adjusted(
            -58, -58, 58, 58).contains(point)]
        if not safe:
            return
        dest = min(safe, key=lambda pos: (pos-origin).manhattanLength())
        mid = (origin + dest) * 0.5
        if dest.x() == origin.x():
            mid += QPoint(44 if mid.x() < (area.left()+limit.x())//2 else -44, 0)
        else:
            mid += QPoint(0, 44 if mid.y() < (area.top()+limit.y())//2 else -44)
        self._motion.setStartValue(origin)
        # 二次贝塞尔曲线，起步快、停靠慢。
        for i in range(1, 12):
            t = i / 12
            pos = origin * ((1 - t) ** 2) + mid * (2 * t * (1 - t)) + dest * (t * t)
            self._motion.setKeyValueAt(t, bounded(pos))
        self._motion.setEndValue(dest)
        self._motion.start()

    @staticmethod
    def _icon_button(name: str, danger: bool = False):
        from PySide6.QtWidgets import QPushButton

        button = QPushButton()
        button.setFixedSize(34, 34)
        button.setCursor(Qt.PointingHandCursor)
        button.setIcon(_icon(name))
        button.setProperty("capsule_icon", True)
        button.setProperty("danger", True if danger else False)
        if danger:
            button.setIcon(_icon(name, "#e7000b"))
        return button

    def _style(self) -> None:
        tokens = _tokens()
        self.pause_button.setText(tr(" 继续") if self._paused else tr(" 暂停"))
        dot_color = "#e99a22" if self._paused else "#F53F3F"
        self.dot.setStyleSheet(f"background:{dot_color};border-radius:4px;")
        self.state_label.setStyleSheet(
            f"font-size:13px;font-weight:500;color:{tokens['foreground']};"
        )
        self.time_label.setStyleSheet(
            f"font-family:'Cascadia Mono',Consolas,monospace;font-size:16px;"
            f"font-weight:600;color:{tokens['foreground']};"
        )
        self.count_label.setStyleSheet(
            f"font-size:12px;color:{tokens['foreground']};background:{tokens['muted']};"
            "border-radius:6px;padding:4px 6px;"
        )
        self._sep.setStyleSheet(f"background:{tokens['border']};")
        self.widget.setStyleSheet(
            f"QFrame#capsule{{background:{tokens['popover']};"
            f"border:1px solid {tokens['border']};border-radius:14px;}}"
            f"QLabel{{background:transparent;border:0;color:{tokens['foreground']};}}"
            f"QPushButton{{background:transparent;border:0;border-radius:8px;padding:0;}}"
            f"QPushButton:hover{{background:{tokens['muted']};}}"
            'QPushButton[danger="true"]{background:#d73541;color:white;font-weight:600;}'
            'QPushButton[danger="true"]:hover{background:#b81e2b;}'
        )

    def _place_default(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        self.widget.adjustSize()
        self.widget.move(screen.right() - self.widget.width() - 16, screen.top() + 16)

    # -- 状态 --
    def retranslate(self) -> None:
        self.note_button.setText(tr(" 备注"))
        self.stop_button.setText(tr(" 停止"))
        self.state_label.setText(tr("已暂停") if self._paused else tr("录制中"))
        self._style()
        self._update_labels()
        for button in (self.pause_button, self.note_button, self.stop_button):
            width = button.fontMetrics().horizontalAdvance(button.text()) + 38
            button.setFixedWidth(max(76, width))
        self.widget.adjustSize()

    def show(self, *, opacity=100, avoid=True) -> None:
        self.widget.setWindowOpacity(opacity / 100)
        self._rest.invalidate()
        if avoid:
            self._watch.start()
        self._elapsed = 0
        self._steps = 0
        self._paused = False
        self.state_label.setText(tr("录制中"))
        self.pause_button.setIcon(_icon("pause"))
        self._update_labels()
        self._style()
        self.widget.adjustSize()
        if self._last_pos is None:
            self._place_default()
        self.widget.show()
        self._timer.start(1000)

    def hide(self) -> None:
        self._timer.stop()
        self._watch.stop()
        self._motion.stop()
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
        self._motion.stop()
        self.state_label.setText(tr("已暂停") if paused else tr("录制中"))
        self.pause_button.setIcon(_icon("play" if paused else "pause"))
        self.retranslate()

    def tooltips(self, hotkey: str, pause_hotkey: str, note_hotkey: str) -> None:
        from ..hotkeys import display_hotkey

        self.pause_button.setToolTip(
            tr(
                "{action}录制（{hotkey}）",
                action=tr("继续") if self._paused else tr("暂停"),
                hotkey=display_hotkey(pause_hotkey),
            )
        )
        self.note_button.setToolTip(tr('添加备注（{hotkey}）', hotkey=display_hotkey(note_hotkey)))
        self.stop_button.setToolTip(tr('停止录制（{hotkey}）', hotkey=display_hotkey(hotkey)))

    def _tick(self) -> None:
        if not self._paused:
            self._elapsed += 1
        self._update_labels()

    def _update_labels(self) -> None:
        minutes, seconds = divmod(self._elapsed, 60)
        self.time_label.setText(f"{minutes:02d}:{seconds:02d}")
        self.count_label.setText(tr('{count} 步', count=self._steps))


class Toast:
    """右下角导出完成提示：图标 + 标题 + 说明 + 打开文件夹 / 关闭，自动消失。"""

    def __init__(self) -> None:
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

        self.widget = _DragFrame()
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
        check.setPixmap(_icon("circle-check", "#60dca9").pixmap(18, 18))
        check.setFixedWidth(20)
        root.addWidget(check, 0, Qt.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(2)
        self.title = QLabel(tr("教程已导出"))
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.PlainText)
        body.addWidget(self.title)
        body.addWidget(self.detail)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.setContentsMargins(0, 10, 0, 0)
        self.open_button = QPushButton(tr("打开文件夹"))
        self.open_button.setCursor(Qt.PointingHandCursor)
        self.open_button.setProperty("primary", True)
        self.close_button = QPushButton(tr("关闭"))
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.setProperty("flat", True)
        for button in (self.open_button, self.close_button):
            button.setMinimumHeight(28)
            actions.addWidget(button)
        actions.addStretch(1)
        body.addLayout(actions)
        root.addLayout(body, 1)

        tokens = _tokens()
        self.detail.setProperty("muted", True)
        self.title.setStyleSheet(
            f"font-weight:600;font-size:16px;color:{tokens['foreground']};"
        )
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.close_button.clicked.connect(self.hide)
        self._on_open = None
        self.open_button.clicked.connect(self._open)

    def retranslate(self) -> None:
        self.title.setText(tr("教程已导出"))
        self.open_button.setText(tr("打开文件夹"))
        self.close_button.setText(tr("关闭"))

    def _open(self) -> None:
        if self._on_open is not None:
            try:
                self._on_open()
            except Exception:
                pass

    def show(self, detail: str, on_open) -> None:
        from PySide6.QtGui import QFontMetrics

        self.detail.setToolTip(detail)
        metrics = QFontMetrics(self.detail.font())
        self.detail.setText(metrics.elidedText(detail, Qt.ElideMiddle, 280))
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


class NotePopover(_Surface, QDialog):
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
        self.setFixedWidth(372)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        title = QLabel(tr("添加备注"))
        self.title = title
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText(tr("备注会作为独立步骤插入教程。"))
        self.edit.setFixedHeight(96)
        hint = QLabel(tr("编辑期间已暂停录制。"))
        self.hint = hint
        hint.setWordWrap(True)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QPushButton(tr("取消"))
        self.cancel_button.setProperty("flat", True)
        self.add_button = QPushButton(tr("添加"))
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

        hint.setProperty("muted", True)
        self.cancel_button.clicked.connect(self.reject)
        self.add_button.clicked.connect(self.accept)
        self.add_button.setDefault(True)
        self.add_button.setMinimumWidth(78)
        self.edit.textChanged.connect(
            lambda: self.add_button.setEnabled(bool(self.edit.toPlainText().strip()))
        )

    def retranslate(self) -> None:
        self.title.setText(tr("添加备注"))
        self.hint.setText(tr("编辑期间已暂停录制。"))
        self.edit.setPlaceholderText(tr("备注会作为独立步骤插入教程。"))
        self.cancel_button.setText(tr("取消"))
        self.add_button.setText(tr("添加"))

    def ask(self, anchor_rect) -> str | None:
        self.edit.clear()
        self.add_button.setEnabled(False)
        self.edit.setFocus()
        self.adjustSize()
        screen = QApplication.screenAt(anchor_rect.center()) or QApplication.primaryScreen()
        area = screen.availableGeometry().adjusted(10, 10, -10, -10)
        x = min(anchor_rect.right(), area.right()) - self.width() + 1
        y = anchor_rect.bottom() + 10
        if y + self.height() > area.bottom():
            y = anchor_rect.top() - self.height() - 10
        self.move(max(area.left(), x), max(area.top(), y))
        if self.exec() != QDialog.DialogCode.Accepted:
            return None
        return self.edit.toPlainText().strip() or None

    def accept(self) -> None:  # noqa: D401 (Qt 覆写)
        if self.edit.toPlainText().strip():
            super().accept()
        else:
            self.reject()


class ProgressCard(_DragFrame):
    """后台整理、生成初稿和导出期间持续显示当前阶段。"""

    def __init__(self) -> None:
        super().__init__()
        from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedWidth(356)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(9)
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-size:16px;font-weight:600;")
        self.detail = QLabel()
        self.detail.setProperty("muted", True)
        self.detail.setWordWrap(True)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setFixedHeight(5)
        bar.setStyleSheet(
            f"QProgressBar{{background:{_tokens()['muted']};border:0;border-radius:2px;}}"
            f"QProgressBar::chunk{{background:{_tokens()['primary']};border-radius:2px;}}"
        )
        layout.addWidget(self.title)
        layout.addWidget(self.detail)
        layout.addWidget(bar)

    def stage(self, title: str, detail: str) -> None:
        self.title.setText(title)
        self.detail.setText(detail)
        self.adjustSize()
        if not self.isVisible():
            area = QApplication.primaryScreen().availableGeometry()
            self.move(area.right() - self.width() - 16, area.top() + 16)
            self.show()
        self.repaint()
