"""录制整理窗口：步骤列表、可缩放画布、说明编辑与视频选帧。"""

from __future__ import annotations

import time
import uuid
from copy import deepcopy
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygon, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRubberBand,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..i18n import set_language, tr
from ..models import Session, Step, TypedRun


def blur_image_region(
    source: Path, destination: Path, rect: tuple[int, int, int, int]
) -> None:
    redact_image_region(source, destination, rect, mode="blur")


def redact_image_region(
    source: Path,
    destination: Path,
    rect: tuple[int, int, int, int],
    *,
    mode: str = "blur",
) -> None:
    """将截图选区模糊或纯色遮挡后另存，保留原始图片以便撤销。"""
    with Image.open(source) as opened:
        image = opened.convert("RGB")
    left, top, right, bottom = rect
    box = (
        max(0, left),
        max(0, top),
        min(image.width, right),
        min(image.height, bottom),
    )
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError(tr("打码选区位于截图范围之外"))
    if mode == "solid":
        ImageDraw.Draw(image).rectangle(box, fill=(36, 38, 44))
    else:
        crop = image.crop(box)
        radius = max(8, min(crop.size) // 8)
        image.paste(crop.filter(ImageFilter.GaussianBlur(radius)), box[:2])
    image.save(destination, format="PNG")


def step_summary(step: Step) -> str:
    """胶片条第二行：把动作翻译成一句人话。"""
    typed = step.typed_text()
    if typed:
        return tr("输入文字")
    if step.action == "note":
        return tr("备注")
    if step.action == "shortcut":
        return tr('快捷键 {shortcut}', shortcut=step.shortcut) if step.shortcut else tr("快捷键")
    control = (step.control_type or "").lower()
    if step.action not in {"click", "left_click"}:
        control = ""
    if "combo" in control or "下拉" in control:
        return tr("点击下拉框")
    if "button" in control or "按钮" in control:
        return tr("点击按钮")
    labels = {
        "left_click": tr("点击目标"),
        "double_click": tr("双击目标"),
        "select_rect": tr("框选区域"),
        "right_click": tr("右键点击"),
        "middle_click": tr("中键点击"),
        "drag": tr("拖动"),
        "scroll_up": tr("向上滚动"),
        "scroll_down": tr("向下滚动"),
        "scroll_left": tr("向左滚动"),
        "scroll_right": tr("向右滚动"),
        "press_enter": tr("按回车"),
        "press_tab": tr("按 Tab"),
        "press_escape": tr("按 Esc"),
        "press_up": tr("按上方向键"),
        "press_down": tr("按下方向键"),
        "press_left": tr("按左方向键"),
        "press_right": tr("按右方向键"),
        "press_delete": tr("按 Delete"),
        "press_home": tr("按 Home"),
        "press_end": tr("按 End"),
        "press_page_up": tr("按 Page Up"),
        "press_page_down": tr("按 Page Down"),
        "press_key": tr("按功能键"),
        "click": tr("点击目标"),
    }
    return labels.get(step.action, tr("操作"))


class ScreenshotPreview(QLabel):
    selection_changed = Signal(object)
    target_moved = Signal(int, int, int)

    def __init__(self) -> None:
        super().__init__(tr("此步骤没有截图"))
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 180)
        self.setStyleSheet(
            "background:#181a1f; color:#98a2b3; border:1px solid #515966; border-radius:8px;"
        )
        self._source = QPixmap()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.zoom = 1.0
        self.offset = QPoint()
        self.pan_origin = None
        self._selection_origin = None
        self._rubber_band = QRubberBand(QRubberBand.Rectangle, self)
        self._source_rect: tuple[int, int, int, int] | None = None
        self._allow_capture = True
        self.setMouseTracking(True)
        self.target_step = None
        self._drag_handle = None

    def set_target(self, step):
        self.target_step = step
        self._drag_handle = None
        self.update()

    def _handles(self):
        step = self.target_step
        if not step or not step.has_target or self._source.isNull() or not self._allow_capture:
            return []
        rect = self._image_rect()
        width = step.monitor_width or self._source.width()
        height = step.monitor_height or self._source.height()

        def project(x, y):
            rx = (x - step.monitor_left) / width
            ry = (y - step.monitor_top) / height
            return rect.topLeft() + QPoint(round(max(0, min(1, rx)) * (rect.width() - 1)),
                                           round(max(0, min(1, ry)) * (rect.height() - 1)))

        points = [project(step.click_x, step.click_y)]
        has_end = step.drag_end_x is not None and step.drag_end_y is not None
        if step.action in ('drag', 'select_rect') and has_end:
            points.append(project(step.drag_end_x, step.drag_end_y))
        if self._drag_handle:
            index, _, position = self._drag_handle
            points[index] = position
        return points

    def _hit(self, point):
        handles = self._handles()
        for index in reversed(range(len(handles))):
            delta = handles[index] - point
            if QPoint.dotProduct(delta, delta) <= 16 ** 2:
                return index
        return None

    def _paint_target(self, painter):
        handles = self._handles()
        if not handles:
            return
        painter.setRenderHint(QPainter.Antialiasing)
        red = QColor('#ff454f')
        start = handles[0]
        if len(handles) == 2 and self.target_step.action == 'select_rect':
            painter.setPen(QPen(red, 2, Qt.DashLine))
            painter.setBrush(QColor(255, 64, 72, 32))
            painter.drawRect(QRect(*handles).normalized())
        elif len(handles) == 2 or self.target_step.action.startswith('scroll_'):
            directions = {'scroll_up': QPoint(0, -40), 'scroll_down': QPoint(0, 40),
                          'scroll_left': QPoint(-40, 0), 'scroll_right': QPoint(40, 0)}
            end = handles[1] if len(handles) == 2 else start + directions[self.target_step.action]
            painter.setPen(QPen(red, 3))
            painter.drawLine(start, end)
            delta = end - start
            length = max(1, QPoint.dotProduct(delta, delta) ** 0.5)
            axis = delta * (14 / length)
            wing = QPoint(-axis.y(), axis.x()) * 0.5
            painter.setBrush(red)
            painter.drawPolygon(QPolygon([end, end-axis+wing, end-axis-wing]))
        for index, point in enumerate(handles):
            radius = 13 if index == 0 else 7
            painter.setBrush(Qt.NoBrush if index == 0 else red)
            painter.setPen(QPen(Qt.white, 5))
            painter.drawEllipse(point, radius, radius)
            painter.setPen(QPen(red, 3))
            painter.drawEllipse(point, radius, radius)
            painter.drawPoint(point)

    def _move_handle(self, pointer):
        index, offset, _ = self._drag_handle
        rect = self._image_rect()
        point = pointer - offset
        point.setX(max(rect.left(), min(rect.right(), point.x())))
        point.setY(max(rect.top(), min(rect.bottom(), point.y())))
        self._drag_handle = index, offset, point
        self.update()

    def set_allow_capture(self, allow: bool) -> None:
        self._allow_capture = allow
        self.setCursor(Qt.CrossCursor if allow else Qt.ArrowCursor)

    def set_image(self, path: Path | None) -> None:
        self.set_frame(QPixmap(str(path)) if path else QPixmap())
        self.scale_view(0)

    def set_frame(self, pixmap):
        self._drag_handle = None
        self._source = pixmap
        self._source_rect = None
        self.setText(tr("此步骤没有截图") if pixmap.isNull() else "")
        self.update()

    def scale_view(self, factor, anchor=None):
        old = self.zoom
        self.zoom = min(8.0, max(1.0, self.zoom * factor))
        center = self.rect().center()
        point = (anchor or center) - center
        self.offset = point + (self.offset - point) * (self.zoom / old)
        if self.zoom == 1:
            self.offset = QPoint()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._source.isNull():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(self._image_rect(), self._source)
            self._paint_target(painter)
            painter.end()

    def wheelEvent(self, event):
        self.scale_view(1.25 if event.angleDelta().y() > 0 else 0.8, event.position().toPoint())
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.scale_view(0 if self.zoom > 1 else 2.5, event.position().toPoint())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self.pan_origin = event.position().toPoint()
            return
        if (
            event.button() == Qt.LeftButton
            and not self._source.isNull()
            and self._allow_capture
        ):
            point = event.position().toPoint()
            index = self._hit(point)
            if index is not None:
                handle = self._handles()[index]
                self._drag_handle = index, point - handle, handle
                self.setCursor(Qt.ClosedHandCursor)
                return
            self._selection_origin = point
            self._rubber_band.setGeometry(QRect(self._selection_origin, self._selection_origin))
            self._rubber_band.show()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_handle:
            self._move_handle(event.position().toPoint())
            return
        if self._allow_capture:
            hit = self._hit(event.position().toPoint())
            self.setCursor(Qt.OpenHandCursor if hit is not None else Qt.CrossCursor)
        if self.pan_origin is not None:
            point = event.position().toPoint()
            self.offset += point - self.pan_origin
            self.pan_origin = point
            self.update()
            return
        if self._selection_origin is not None:
            self._rubber_band.setGeometry(
                QRect(self._selection_origin, event.position().toPoint()).normalized()
            )

    def mouseReleaseEvent(self, event) -> None:
        self.pan_origin = None
        if self._drag_handle and event.button() == Qt.LeftButton:
            self._move_handle(event.position().toPoint())
            index, _, point = self._drag_handle
            self._drag_handle = None
            self.setCursor(Qt.OpenHandCursor)
            if point != self._handles()[index]:
                rect = self._image_rect()
                step = self.target_step
                width = step.monitor_width or self._source.width()
                height = step.monitor_height or self._source.height()
                local = point - rect.topLeft()
                x = round(local.x() * width / max(1, rect.width() - 1))
                y = round(local.y() * height / max(1, rect.height() - 1))
                self.target_moved.emit(index, step.monitor_left + min(width - 1, x),
                                       step.monitor_top + min(height - 1, y))
            self.update()
            return
        if self._selection_origin is None:
            return
        selected = self._rubber_band.geometry().normalized()
        self._selection_origin = None
        self._rubber_band.hide()
        if selected.width() < 4 or selected.height() < 4 or self._source.isNull():
            return
        image_rect = self._image_rect()
        selected = selected.intersected(image_rect)
        if selected.isEmpty():
            return
        scale_x = self._source.width() / image_rect.width()
        scale_y = self._source.height() / image_rect.height()
        left = round((selected.left() - image_rect.left()) * scale_x)
        top = round((selected.top() - image_rect.top()) * scale_y)
        right = round((selected.right() + 1 - image_rect.left()) * scale_x)
        bottom = round((selected.bottom() + 1 - image_rect.top()) * scale_y)
        self._source_rect = (left, top, right, bottom)
        self.selection_changed.emit(self._source_rect)

    def _image_rect(self) -> QRect:
        size = self._source.size().scaled(self.size(), Qt.KeepAspectRatio) * self.zoom
        dx = max(0, (size.width() - self.width()) // 2)
        dy = max(0, (size.height() - self.height()) // 2)
        self.offset = QPoint(max(-dx, min(dx, self.offset.x())), max(-dy, min(dy, self.offset.y())))
        rect = QRect(QPoint(), size)
        rect.moveCenter(self.rect().center() + self.offset)
        return rect


class StepBlock(QFrame):
    """文档页里的一个步骤块：选中时展开编辑，否则折叠为一行。"""

    def __init__(self, owner: SessionEditorDialog, step: Step) -> None:
        super().__init__()
        self._owner = owner
        self.step = step
        self.setObjectName("stepBlock")
        self.setStyleSheet(
            "QFrame#stepBlock{background:transparent;border:0;}"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 10, 0, 10)
        root.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(10)
        from .theme import TOKENS, current_theme

        tokens = TOKENS[current_theme()]
        self.num = QLabel(str(step.index))
        self.num.setFixedSize(20, 20)
        self.num.setAlignment(Qt.AlignCenter)
        self.num.setStyleSheet(
            f"background:{tokens['primary']};color:{tokens['primary_foreground']};"
            "border-radius:10px;font-size:12px;font-weight:500;"
        )
        self.title_label = QLabel(step.title or tr('步骤 {index}', index=step.index))
        self.title_label.setStyleSheet("font-size:15px;font-weight:600;")
        self.title_edit = QLineEdit(step.title or "")
        self.title_edit.setPlaceholderText(tr('步骤 {index} 标题', index=step.index))
        self.up_button = owner._icon_button("chevron-up", tr("上移"))
        self.down_button = owner._icon_button("chevron-down", tr("下移"))
        self.delete_button = owner._icon_button("trash", tr("删除这一步"))
        self.up_button.clicked.connect(lambda: owner.move_block(step, -1))
        self.down_button.clicked.connect(lambda: owner.move_block(step, 1))
        self.delete_button.clicked.connect(lambda: owner.delete_block(step))
        self.tools = QWidget()
        tools_layout = QHBoxLayout(self.tools)
        tools_layout.setContentsMargins(0, 0, 0, 0)
        tools_layout.setSpacing(2)
        for button in (self.up_button, self.down_button, self.delete_button):
            tools_layout.addWidget(button)
        header.addWidget(self.num)
        header.addWidget(self.title_label, 1)
        header.addWidget(self.title_edit, 1)
        header.addWidget(self.tools)
        root.addLayout(header)

        self.detail = QWidget()
        detail = QVBoxLayout(self.detail)
        detail.setContentsMargins(0, 6, 0, 0)
        detail.setSpacing(6)

        control_row = QHBoxLayout()
        control_label = QLabel(tr("控件名称"))
        control_label.setFixedWidth(max(56, control_label.sizeHint().width()))
        control_label.setStyleSheet("font-size:12px;")
        self.control_edit = QLineEdit(step.control_name or "")
        self.control_edit.setMinimumWidth(100)
        self.control_edit.setPlaceholderText(tr("自动识别"))
        control_row.addWidget(control_label)
        control_row.addWidget(self.control_edit)
        detail.addLayout(control_row)

        action_row = QHBoxLayout()
        action_label = QLabel(tr("动作类型"))
        action_label.setFixedWidth(max(56, action_label.sizeHint().width()))
        action_label.setStyleSheet("font-size:12px;")
        self.action_combo = QComboBox()
        self.action_combo.addItem(tr("左键点击"), "left_click")
        self.action_combo.addItem(tr("双击"), "double_click")
        self.action_combo.addItem(tr("右键点击"), "right_click")
        self.action_combo.addItem(tr("中键点击"), "middle_click")
        self.action_combo.addItem(tr("拖动"), "drag")
        self.action_combo.addItem(tr("框选"), "select_rect")
        self.action_combo.addItem(tr("向上滚动"), "scroll_up")
        self.action_combo.addItem(tr("向下滚动"), "scroll_down")
        self.action_combo.addItem(tr("向左滚动"), "scroll_left")
        self.action_combo.addItem(tr("向右滚动"), "scroll_right")
        self.action_combo.addItem(tr("快捷键"), "shortcut")
        self.action_combo.addItem(tr("按键"), "press_key")
        self.action_combo.addItem(tr("按 Enter"), "press_enter")
        self.action_combo.addItem(tr("按 Tab"), "press_tab")
        self.action_combo.addItem(tr("按 Esc"), "press_escape")
        self.action_combo.addItem(tr("按上方向键"), "press_up")
        self.action_combo.addItem(tr("按下方向键"), "press_down")
        self.action_combo.addItem(tr("按左方向键"), "press_left")
        self.action_combo.addItem(tr("按右方向键"), "press_right")
        self.action_combo.addItem(tr("按 Delete"), "press_delete")
        self.action_combo.addItem(tr("按 Home"), "press_home")
        self.action_combo.addItem(tr("按 End"), "press_end")
        self.action_combo.addItem(tr("按 Page Up"), "press_page_up")
        self.action_combo.addItem(tr("按 Page Down"), "press_page_down")
        self.action_combo.addItem(tr("备注"), "note")
        self.action_combo.setCurrentIndex(
            max(0, self.action_combo.findData(step.action))
        )
        self.action_combo.currentIndexChanged.connect(self._action_changed)
        action_row.addWidget(action_label)
        action_row.addWidget(self.action_combo)
        detail.addLayout(action_row)

        self.input_edit = None
        if step.typed_runs and not step.has_secret():
            input_row = QHBoxLayout()
            input_label = QLabel(tr("最终输入"))
            input_label.setFixedWidth(max(56, input_label.sizeHint().width()))
            input_label.setStyleSheet("font-size:12px;")
            self.input_edit = QLineEdit(step.typed_text())
            self.input_edit.setPlaceholderText(tr("核对输入法最终提交的文字"))
            self.input_edit.textEdited.connect(lambda _t: owner._touch())
            input_row.addWidget(input_label)
            input_row.addWidget(self.input_edit, 1)
            detail.addLayout(input_row)

        self.description_edit = QPlainTextEdit(step.description or "")
        self.description_edit.setPlaceholderText(tr("一句话描述这一步做了什么"))
        self.description_edit.setFixedHeight(104)
        detail.addWidget(self.description_edit)

        self.pane = QWidget()
        pane_layout = QVBoxLayout(self.pane)
        pane_layout.setContentsMargins(0, 4, 0, 0)
        self.preview = owner.preview
        detail.addWidget(self.pane)

        toolbar = QFrame()
        pane_layout_toolbar = QHBoxLayout(toolbar)
        pane_layout_toolbar.setContentsMargins(4, 4, 4, 4)
        pane_layout_toolbar.setSpacing(6)
        toolbar.setObjectName("shotBar")
        toolbar.setStyleSheet("QFrame#shotBar{border:1px solid #748098;border-radius:8px;}")
        self.replace_image_button = QPushButton(tr("替换截图…"))
        self.replace_image_button.setProperty("flat", True)
        self.replace_image_button.clicked.connect(lambda: owner.replace_image(step))
        self.retaken_image_button = QPushButton(tr("补拍截图"))
        self.retaken_image_button.setProperty("flat", True)
        self.retaken_image_button.clicked.connect(lambda: owner.retake_screenshot(step))
        self.redact_mode = QComboBox()
        self.redact_mode.addItem(tr("高斯模糊"), "blur")
        self.redact_mode.addItem(tr("纯色遮挡"), "solid")
        self.blur_button = QPushButton(tr("打码选区"))
        self.blur_button.setProperty("primary", True)
        self.blur_button.setEnabled(False)
        self.blur_button.clicked.connect(lambda: owner.blur_selection(step, self))
        self.undo_image_button = owner._icon_button("undo-2", tr("撤销截图修改"))
        self.undo_image_button.setEnabled(False)
        self.undo_image_button.clicked.connect(lambda: owner.undo_image_change(step))
        images = QHBoxLayout()
        images.addWidget(self.replace_image_button)
        images.addWidget(self.retaken_image_button)
        pane_layout.addLayout(images)
        for widget in (
            self.redact_mode,
            self.blur_button,
            self.undo_image_button,
        ):
            pane_layout_toolbar.addWidget(widget)
        pane_layout.insertWidget(0, toolbar)

        root.addWidget(self.detail)

        if not owner.allow_capture:
            for button in (
                self.replace_image_button,
                self.retaken_image_button,
                self.blur_button,
                self.undo_image_button,
                self.redact_mode,
            ):
                button.setEnabled(False)
            self.preview.setToolTip(tr("隐私模式下不会读取或修改截图。"))

        self.title_edit.textEdited.connect(lambda _t: owner._touch())
        self.control_edit.textEdited.connect(lambda _t: owner._touch())
        self.description_edit.textChanged.connect(lambda: owner._touch())
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        self.setVisible(selected)
        self.title_edit.setVisible(selected)
        self.title_label.setVisible(not selected)
        self.tools.setVisible(selected)
        self.detail.setVisible(selected)
        if selected:
            self.up_button.setEnabled(self.step is not self._owner._first())
            self.down_button.setEnabled(self.step is not self._owner._last())
            self.delete_button.setEnabled(len(self._owner.session.steps) > 1)

    def refresh_from_step(self) -> None:
        self.num.setText(str(self.step.index))
        title = self.step.title or tr('步骤 {index}', index=self.step.index)
        self.title_label.setText(title)
        self.title_edit.setText(self.step.title or "")
        self.control_edit.setText(self.step.control_name or "")
        self.action_combo.blockSignals(True)
        action_index = self.action_combo.findData(self.step.action)
        if action_index >= 0:
            self.action_combo.setCurrentIndex(action_index)
        self.action_combo.blockSignals(False)
        if self.input_edit is not None:
            self.input_edit.setText(self.step.typed_text())
        self.description_edit.setPlainText(self.step.description or "")

    def _action_changed(self) -> None:
        from dataclasses import replace

        from ..writer import TemplateWriter

        action = self.action_combo.currentData()
        if not action or action == self.step.action:
            return
        writer = TemplateWriter(
            getattr(getattr(self._owner.config, "api", None), "language", "zh")
        )
        self._owner._save_fields(self.step)
        old_default = replace(self.step, description=None, title=None)
        writer._fill_step(old_default)
        new_step = replace(self.step, action=action, description=None, title=None, scroll_phase="")
        writer._fill_step(new_step)
        if not self.step.description or self.step.description == old_default.description:
            self.description_edit.setPlainText(new_step.description or "")
        if self.step.title == old_default.title:
            self.title_edit.setText(new_step.title or "")
        self.step.action = action
        self.step.scroll_phase = ""
        self._owner.preview.set_target(self.step)
        self._owner._touch()
        try:
            row = self._owner.session.steps.index(self.step)
        except ValueError:
            return
        self._owner.step_list.item(row).setText(self._owner._strip_text(self.step))


class SessionEditorDialog:
    """文档式整理窗口。用法与旧版一致：exec() 返回 QDialog.Accepted / Rejected。"""

    def __init__(
        self,
        session: Session,
        session_dir: Path,
        allow_capture: bool = True,
        parent=None,
        config=None,
    ) -> None:
        from ..config import load_config
        from . import icons
        from .theme import apply_theme

        config = config if config is not None else load_config()
        set_language(config.language)
        self.session = session
        self.session_dir = session_dir
        self.allow_capture = allow_capture
        self.config = config
        self.blocks: list[StepBlock | None] = []
        self._selected_rect: tuple[int, int, int, int] | None = None
        self._undo_image_paths: dict[int, tuple[str, int | None]] = {}
        self._selected_step: Step | None = None
        self._selection_owner: StepBlock | None = None
        self._loading = False
        self._dirty = False
        self._undo = []
        self._redo = []

        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            apply_theme(app)

        class ReviewDialog(QDialog):
            def reject(inner):
                self._save_fields(self._selected_step)
                if self.session.to_dict() != self._initial:
                    choice = QMessageBox.question(
                        inner, tr("关闭编辑器"), tr("保存修改为本地草稿吗？关闭后不会导出教程。"),
                        QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                        QMessageBox.Save,
                    )
                    if choice == QMessageBox.Cancel:
                        return
                    if choice == QMessageBox.Save and not self._save_draft():
                        return
                super().reject()

        dialog = ReviewDialog(parent)
        dialog.setWindowTitle(f"{session.title or tr('整理录制步骤')} — SnapStep")
        dialog.resize(1380, 820)
        root = QVBoxLayout(dialog)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 工具条 ----
        bar = QFrame()
        bar.setObjectName("toolbar")
        bar.setFixedHeight(54)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(16, 0, 12, 0)
        bar_layout.setSpacing(10)
        self.doc_name = QLabel(session.title or tr("整理录制步骤"))
        self.doc_name.setMaximumWidth(280)
        self.doc_name.setStyleSheet("font-size:14px;font-weight:500;")
        self.doc_meta = QLabel(self._meta_text())
        self.doc_meta.setProperty("muted", True)
        bar_layout.addWidget(self.doc_name)
        bar_layout.addWidget(self.doc_meta)
        bar_layout.addStretch(1)
        self.mode = QComboBox()
        self.mode.addItems([tr("剪辑工作台"), tr("大图选帧"), tr("教程校对")])
        self.mode.setMinimumWidth(142)
        self.mode.setToolTip(tr("切换编辑器布局"))
        bar_layout.addWidget(self.mode)
        self.skip_button = QPushButton(tr("保存草稿"))
        self.skip_button.setProperty("flat", True)
        self.skip_button.clicked.connect(self._skip)
        self.finish_button = QPushButton(tr("完成并导出"))
        self.finish_button.setToolTip(tr("导出前请逐张检查输入法候选框、通知和敏感文字。"))
        self.finish_button.setProperty("primary", True)
        self.finish_button.setIcon(icons.icon("download", "#ffffff"))
        self.finish_button.clicked.connect(self._accept)
        bar_layout.addWidget(self.skip_button)
        bar_layout.addWidget(self.finish_button)
        root.addWidget(bar)

        # ---- 主体 ----
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body_widget = QWidget()
        body_widget.setObjectName("workspace")
        body_widget.setLayout(body)
        root.addWidget(body_widget, 1)

        # 左：胶片条
        strip = QWidget()
        strip.setObjectName("stepsPanel")
        strip.setFixedWidth(220)
        strip_layout = QVBoxLayout(strip)
        strip_layout.setContentsMargins(8, 12, 8, 8)
        strip_layout.setSpacing(2)
        strip_head = QHBoxLayout()
        strip_label = QLabel(tr("操作步骤"))
        strip_label.setStyleSheet("font-size:14px;font-weight:600;padding-left:6px;")
        self.strip_count = QLabel(str(len(session.steps)))
        self.strip_count.setProperty("muted", True)
        strip_head.addWidget(strip_label)
        strip_head.addStretch(1)
        strip_head.addWidget(self.strip_count)
        strip_layout.addLayout(strip_head)
        self.step_list = QListWidget()
        self.step_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        for label, keys, callback in (
            (tr("合并"), "Ctrl+M", self.merge_selected),
            (tr("撤销"), "Ctrl+Z", self.undo),
            (tr("重做"), "Ctrl+Y", self.redo),
        ):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.setToolTip(tr('{action}步骤操作（列表中按 {keys}）', action=label, keys=keys))
            button.clicked.connect(callback)
            bar_layout.insertWidget(bar_layout.count() - 2, button)
            self._shortcut(keys, callback)
        self._shortcut("Delete", lambda: self.delete_block(self._selected_step))
        self._shortcut("Alt+Up", lambda: self.move_block(self._selected_step, -1))
        self._shortcut("Alt+Down", lambda: self.move_block(self._selected_step, 1))
        self.step_list.setIconSize(QPixmap(56, 32).size())
        self.step_list.currentRowChanged.connect(self._select_row)
        strip_layout.addWidget(self.step_list, 1)
        body.addWidget(strip)

        center = QVBoxLayout()
        center.setContentsMargins(14, 8, 14, 10)
        zoom = QHBoxLayout()
        self.preview = ScreenshotPreview()
        self.preview.set_allow_capture(allow_capture)
        self.preview.selection_changed.connect(self.set_selection)
        self.preview.target_moved.connect(self._move_target)
        self.preview_label = QLabel(tr("步骤截图"))
        zoom.addWidget(self.preview_label)
        zoom.addStretch()
        for text, factor in ((tr("缩小"), 0.8), (tr("适应窗口"), 0), (tr("放大"), 1.25)):
            button = QPushButton(text)
            button.clicked.connect(lambda _, value=factor: self.preview.scale_view(value))
            zoom.addWidget(button)
        center.addLayout(zoom)
        center.addWidget(self.preview, 1)
        body.addLayout(center, 1)
        self.scroll = QScrollArea()
        self.scroll.setFixedWidth(342)
        self.scroll.setWidgetResizable(True)
        self.page = QFrame()
        self.page.setObjectName("detailsPanel")
        page_layout = QVBoxLayout(self.page)
        page_layout.setContentsMargins(12, 12, 16, 12)
        page_layout.setSpacing(8)
        page_layout.addWidget(QLabel(tr("步骤详情")))
        self.steps_container = QWidget()
        self.steps_layout = QVBoxLayout(self.steps_container)
        self.steps_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(self.steps_container)
        page_layout.addSpacing(12)
        page_layout.addWidget(QLabel(tr("教程标题与简介")))
        self.page_title = QLineEdit(session.title or tr("未命名教程"))
        self.page_intro = QPlainTextEdit(session.intro or "")
        self.page_intro.setFixedHeight(70)
        page_layout.addWidget(self.page_title)
        page_layout.addWidget(self.page_intro)
        page_layout.addStretch(1)
        self.scroll.setWidget(self.page)
        body.addWidget(self.scroll)
        self.mode.currentIndexChanged.connect(self._change_mode)
        self.strip = strip
        self.timeline = None
        if allow_capture and session.frame_times and (session_dir / "recording.mkv").is_file():
            from .timeline import Timeline

            self.timeline = Timeline(session_dir, session)
            self.timeline.preview.connect(self._preview_frame)
            self.timeline.applied.connect(self._apply_frame)
            self.timeline.reset.connect(self._return_to_step)
            dialog.finished.connect(self.timeline.close_reader)
            root.addWidget(self.timeline)

        self.page_title.textEdited.connect(lambda _t: self._touch())
        self.page_intro.textChanged.connect(self._touch)

        self.status_label = QLabel(
            tr("拖动红色标记调整目标 · 滚轮缩放 · 右键拖动画面 · 左键框选打码"
            " · Ctrl / Shift 多选步骤 · Alt + ↑↓ 排序")
        )
        self.status_label.setProperty("muted", True)
        self.status_label.setContentsMargins(16, 6, 16, 10)
        root.addWidget(self.status_label)
        if self.timeline:
            self.timeline.error.connect(self.status_label.setText)
        self.step_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for button in dialog.findChildren(QPushButton):
            button.setAutoDefault(False)

        self._dialog = dialog
        self._thumb_timer = QTimer(dialog)
        self._thumb_timer.timeout.connect(self._load_thumbnail)
        dialog.finished.connect(self._thumb_timer.stop)
        self._load(session)
        self._initial = session.to_dict()
        self._dirty = False
        self._change_mode(0)

    def _change_mode(self, mode):
        from .theme import TOKENS, qss

        self.scroll.setVisible(mode != 1)
        self.scroll.setFixedWidth(426 if mode == 2 else 342)
        self.strip.setFixedWidth(174 if mode == 1 else 220)
        color = TOKENS["dark"]["primary"]
        style = qss("dark")
        font_size = 17 if mode == 2 else 14
        self._dialog.setStyleSheet(style + f"""
            QPushButton[primary="true"] {{background:{color}; color:white; padding:0 14px;}}
            QPushButton[primary="true"]:disabled {{background:#525d71;color:#dde2ec;}}
            QPushButton[primary="true"]:enabled:hover {{background:#466ee4;}}
            QComboBox {{padding-right:18px;}}
            QPlainTextEdit {{font-size:{font_size}px;}}
            """)
        self.step_list.setStyleSheet(
            "QListWidget::item{padding:7px 5px;border-radius:7px;margin:2px 0;}"
            f"QListWidget::item:selected{{background:{color};color:white;}}"
        )
        for block in self.blocks:
            if block is not None:
                self._style_block(block)
        if self._selection_owner:
            self._selection_owner.set_selected(True)

    def _style_block(self, block):
        from . import icons

        proofreading = self.mode.currentIndex() == 2
        block.description_edit.setFixedHeight(160 if proofreading else 104)
        for button, name in ((block.up_button, "chevron-up"), (block.down_button, "chevron-down"),
                             (block.delete_button, "trash"), (block.undo_image_button, "undo-2")):
            button.setIcon(icons.icon(name, "#edf0ff"))

    # ---------- 构建 ----------

    def _meta_text(self) -> str:
        return tr('{count} 步 · {when} 录制', count=len(self.session.steps), when=self._when_text())

    def _when_text(self) -> str:
        from ..recents import RecentSession

        return RecentSession(
            dir=self.session_dir,
            title="",
            steps=0,
            created_at=self.session.created_at,
            screenshot=None,
        ).when_text or self.session.created_at

    def _icon_button(self, name: str, tooltip: str) -> QPushButton:
        from . import icons

        button = QPushButton()
        button.setFixedSize(28, 28)
        button.setCursor(Qt.PointingHandCursor)
        button.setProperty("flat", True)
        button.setToolTip(tooltip)
        button.setIcon(icons.icon(name))
        return button

    def _load(self, session: Session) -> None:
        self._loading = True
        self.step_list.clear()
        for block in self.blocks:
            if block is None:
                continue
            block.setParent(None)
            block.deleteLater()
        self.blocks.clear()
        self._selected_step = None
        self._selection_owner = None
        for step in session.steps:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, id(step))
            self.step_list.addItem(item)
        for index, step in enumerate(session.steps):
            self.blocks.append(None)
            self.step_list.item(index).setText(self._strip_text(step))
        # 每轮事件循环解码一张，长录制也能先打开整理窗口。
        self._thumb_index = 0
        self._thumb_timer.start(1)
        self._loading = False
        if session.steps:
            self.step_list.setCurrentRow(0)
        self._refresh_strip_count()

    def _load_thumbnail(self) -> None:
        from PySide6.QtGui import QIcon

        if self._thumb_index >= len(self.session.steps):
            self._thumb_timer.stop()
            return
        index = self._thumb_index
        self._thumb_index += 1
        step = self.session.steps[index]
        if self.allow_capture and step.screenshot:
            image = self.session_dir / step.screenshot
            if image.is_file():
                pixmap = QPixmap(str(image)).scaled(
                    56, 32, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                )
                self.step_list.item(index).setIcon(QIcon(pixmap))

    def _strip_text(self, step: Step) -> str:
        title = step.title or tr('步骤 {index}', index=step.index)
        return f"{step.index}  {title}\n     {step_summary(step)}"

    def _refresh_strip_count(self) -> None:
        self.strip_count.setText(str(len(self.session.steps)))
        self.doc_meta.setText(self._meta_text())

    # ---------- 选择与编辑 ----------

    def _select_row(self, row: int) -> None:
        if self._loading or not (0 <= row < len(self.session.steps)):
            return
        self._save_fields(self._selected_step)
        if self._selection_owner:
            previous = self._selection_owner.step
            self._selection_owner.set_selected(False)
            self._selection_owner.title_label.setText(
                previous.title or tr("步骤 {index}", index=previous.index)
            )
            self.step_list.item(self.blocks.index(self._selection_owner)).setText(
                self._strip_text(previous)
            )
        self._selected_step = self.session.steps[row]
        block = self.blocks[row]
        if block is None:
            block = StepBlock(self, self._selected_step)
            self.blocks[row] = block
            self._style_block(block)
            self.steps_layout.addWidget(block)
        self._selection_owner = block
        block.set_selected(True)
        block.refresh_from_step()
        self._return_to_step()
        block.undo_image_button.setEnabled(
            self.allow_capture and id(self._selected_step) in self._undo_image_paths
        )
        self._selected_rect = None
        block.blur_button.setEnabled(False)
        self.scroll.verticalScrollBar().setValue(0)

    def _return_to_step(self):
        if self._selected_step:
            self._show_block_image(self._selected_step)
        elif self.timeline:
            self.timeline.select(None)
            self.preview.set_image(None)

    def _preview_frame(self, frame):
        self.preview.set_frame(frame)
        self.preview_label.setText(tr("录屏预览 · 尚未应用"))
        self.preview.set_allow_capture(False)
        self.set_selection(None)

    def _apply_frame(self, insert):
        from ..capture import save_screenshot

        timeline = self.timeline
        if not timeline or timeline.image is None or not self.allow_capture:
            return
        step = self._selected_step
        row = self.step_list.currentRow()
        if not step and not insert:
            return
        try:
            path = save_screenshot(timeline.image, self.session_dir, row + 1, "png",
                                   f"-pick-{uuid.uuid4().hex[:8]}")
        except OSError as exc:
            self.status_label.setText(tr('保存画面失败：{error}', error=exc))
            return
        self._checkpoint()
        if insert:
            item = Step(action="note", title=tr("补充说明"), screenshot=path,
                        event_ms=timeline.stamp, frame_ms=timeline.stamp,
                        monitor_left=step.monitor_left if step else self.session.video_left,
                        monitor_top=step.monitor_top if step else self.session.video_top,
                        monitor_width=timeline.image.width, monitor_height=timeline.image.height)
            self.session.steps.insert(row + 1, item)
            self._reload_lists([row + 1])
        else:
            self._remember_image(step)
            step.screenshot = path
            step.frame_ms = timeline.stamp
            self._show_block_image(step)
        self.status_label.setText(tr("画面已应用。可继续修改说明、打码，或点击撤销。"))

    def _save_fields(self, step: Step | None) -> None:
        if step is None or self._loading:
            return
        title_text = self.page_title.text().strip()
        self.session.title = title_text or None
        intro_text = self.page_intro.toPlainText().strip()
        self.session.intro = intro_text or None
        block = self._selection_owner
        if block is not None and block.step is step:
            from dataclasses import replace

            from ..writer import TemplateWriter

            step.title = block.title_edit.text().strip() or None
            step.description = block.description_edit.toPlainText().strip() or None
            name = block.control_edit.text().strip() or None
            text = block.input_edit.text() if block.input_edit is not None else step.typed_text()
            if name != step.control_name or text != step.typed_text():
                api = getattr(self.config, "api", None)
                writer = TemplateWriter(getattr(api, "language", "zh"))
                previous = replace(step, description=None, title=None)
                writer._fill_step(previous)
                step.control_name = name
                if text != step.typed_text():
                    step.typed_runs = [TypedRun(text)] if text else []
                updated = replace(step, description=None, title=None)
                writer._fill_step(updated)
                if step.description == previous.description:
                    step.description = updated.description
                    block.description_edit.setPlainText(step.description or "")
                if step.title == previous.title:
                    step.title = updated.title
                    block.title_edit.setText(step.title or "")

    def _move_target(self, index, x, y):
        from dataclasses import replace

        from ..writer import TemplateWriter

        step = self._selected_step
        self._checkpoint()
        writer = TemplateWriter(getattr(getattr(self.config, 'api', None), 'language', 'zh'))
        previous = replace(step, title=None, description=None)
        writer._fill_step(previous)
        step.monitor_width = step.monitor_width or self.preview._source.width()
        step.monitor_height = step.monitor_height or self.preview._source.height()
        if index == 0:
            step.click_x, step.click_y = x, y
        else:
            step.drag_end_x, step.drag_end_y = x, y
        if step.description == previous.description:
            updated = replace(step, title=None, description=None)
            writer._fill_step(updated)
            step.description = updated.description
            self._selection_owner.description_edit.setPlainText(step.description or '')
        self._touch()
        self.status_label.setText(tr('已调整标记位置，可拖动红色标记继续调整，或点击撤销。'))

    def _touch(self) -> None:
        self._dirty = True

    def _first(self) -> Step | None:
        return self.session.steps[0] if self.session.steps else None

    def _last(self) -> Step | None:
        return self.session.steps[-1] if self.session.steps else None

    # ---------- 操作 ----------

    def _shortcut(self, keys, callback):
        shortcut = QShortcut(keys, self.step_list)
        shortcut.setContext(Qt.WidgetShortcut)
        shortcut.activated.connect(callback)

    def _rows(self, step):
        rows = sorted(item.row() for item in self.step_list.selectedIndexes())
        if step is None:
            return []
        row = self.session.steps.index(step)
        return rows if row in rows else [row]

    def _snapshot(self):
        self._save_fields(self._selected_step)
        rows = self._rows(self._selected_step)
        current = self.step_list.currentRow()
        if current in rows:
            rows.remove(current)
            rows.insert(0, current)
        return deepcopy(self.session.steps), rows

    def _checkpoint(self):
        self._undo.append(self._snapshot())
        del self._undo[:-40]
        self._redo.clear()

    def _restore(self, source, destination):
        if source:
            destination.append(self._snapshot())
            self.session.steps, rows = source.pop()
            self._undo_image_paths.clear()
            self._reload_lists(rows)

    def undo(self):
        self._restore(self._undo, self._redo)

    def redo(self):
        self._restore(self._redo, self._undo)

    def move_block(self, step: Step, offset: int) -> None:
        rows = self._rows(step)
        steps = self.session.steps
        if not rows or rows[0] + offset < 0 or rows[-1] + offset >= len(steps):
            return
        self._checkpoint()
        for row in rows if offset < 0 else reversed(rows):
            steps.insert(row + offset, steps.pop(row))
        self._reload_lists([row + offset for row in rows])

    def delete_block(self, step: Step) -> None:
        rows = self._rows(step)
        if not rows or len(rows) == len(self.session.steps):
            self.status_label.setText(tr("请至少保留一个步骤。"))
            return
        self._checkpoint()
        for row in reversed(rows):
            del self.session.steps[row]
        self._reload_lists([min(rows[0], len(self.session.steps) - 1)])

    def merge_selected(self):
        rows = self._rows(self._selected_step)
        if len(rows) < 2 or rows[-1] - rows[0] + 1 != len(rows):
            self.status_label.setText(tr("请选择至少两个连续步骤。合并后保留首步动作和截图。"))
            return
        self._checkpoint()
        steps = self.session.steps
        group = steps[rows[0]:rows[-1] + 1]
        first = group[0]
        first.description = "\n".join(
            step.description or step.title or step_summary(step) for step in group
        )
        first.typed_runs = [run for step in group for run in step.typed_runs]
        del steps[rows[0]+1:rows[-1]+1]
        self._reload_lists([rows[0]])
        self.status_label.setText(tr("已合并说明并保留首步动作和截图。可点击撤销恢复。"))

    def _renumber(self) -> None:
        for index, step in enumerate(self.session.steps, start=1):
            if step.title == f"步骤 {step.index}":
                step.title = f"步骤 {index}"
            step.index = index

    def _reload_lists(self, rows: list[int]) -> None:
        count = len(self.session.steps)
        intro = self.page_intro.toPlainText()
        if intro.startswith("共 ") and " 个步骤，由 SnapStep 于" in intro:
            self.page_intro.setPlainText(f"共 {count} 个步骤，由 SnapStep 于" +
                                         intro.split(" 个步骤，由 SnapStep 于", 1)[1])
        self._renumber()
        self._load(self.session)
        self.step_list.clearSelection()
        self.step_list.setCurrentRow(rows[0])
        for row in rows:
            self.step_list.item(row).setSelected(True)
        self.step_list.setFocus()
        self._touch()

    # ---------- 截图操作 ----------

    def set_selection(self, rect) -> None:
        self._selected_rect = rect
        owner = self._selection_owner
        if owner is not None:
            owner.blur_button.setEnabled(self.allow_capture and rect is not None)

    def _remember_image(self, step: Step) -> None:
        if step.screenshot:
            self._undo_image_paths[id(step)] = step.screenshot, step.frame_ms

    def replace_image(self, step: Step) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self._dialog,
            tr("选择步骤截图"),
            str(Path.home()),
            tr("图片 (*.png *.jpg *.jpeg *.bmp)"),
        )
        if not source:
            return
        images_dir = self.session_dir / "images"
        images_dir.mkdir(parents=True, exist_ok=True)
        filename = f"step-{step.index:02d}-replacement-{uuid.uuid4().hex[:8]}.png"
        destination = images_dir / filename
        try:
            with Image.open(source) as opened:
                opened.convert("RGB").save(destination, format="PNG")
        except (OSError, ValueError) as exc:
            self.status_label.setText(tr('替换失败：{error}', error=exc))
            return
        self._remember_image(step)
        step.screenshot = destination.relative_to(self.session_dir).as_posix()
        self._show_block_image(step)
        self.status_label.setText(tr("已替换截图。"))

    def retake_screenshot(self, step: Step) -> None:
        if not self.allow_capture:
            return
        self._save_fields(step)
        self._dialog.hide()
        self.status_label.setText(tr("请切换到要补拍的界面，2 秒后截图。"))
        QTimer.singleShot(2000, lambda: self._capture_retake(step))

    def _capture_retake(self, step: Step) -> None:
        from pynput.mouse import Controller

        from ..capture import ScreenCapture, save_screenshot

        try:
            x, y = Controller().position
            image, monitor = ScreenCapture().capture_point(x, y)
            self._remember_image(step)
            step.click_x = x
            step.click_y = y
            step.monitor_left = monitor.get("left", 0)
            step.monitor_top = monitor.get("top", 0)
            step.monitor_width = monitor.get("width", 0)
            step.monitor_height = monitor.get("height", 0)
            suffix = f"-retake-{int(time.time())}"
            step.screenshot = save_screenshot(
                image, self.session_dir, step.index, "png", suffix
            )
            step.cand_immediate = None
            step.cand_settled = None
            self.status_label.setText(tr("已补拍截图。"))
            self._show_block_image(step)
        except Exception as exc:
            self.status_label.setText(tr('补拍失败：{error}', error=exc))
        finally:
            self._dialog.show()
            self._dialog.raise_()

    def blur_selection(self, step: Step, block: StepBlock) -> None:
        if self._selected_step is not step or self._selected_rect is None:
            return
        if not step.screenshot:
            return
        source = self.session_dir / step.screenshot
        images_dir = self.session_dir / "images"
        images_dir.mkdir(parents=True, exist_ok=True)
        destination = images_dir / (
            f"step-{step.index:02d}-redacted-{uuid.uuid4().hex[:8]}.png"
        )
        try:
            mode = block.redact_mode.currentData()
            redact_image_region(source, destination, self._selected_rect, mode=mode)
        except (OSError, ValueError) as exc:
            self.status_label.setText(tr('打码失败：{error}', error=exc))
            return
        self._remember_image(step)
        step.screenshot = destination.relative_to(self.session_dir).as_posix()
        self._show_block_image(step)
        self._selected_rect = None
        block.blur_button.setEnabled(False)
        block.undo_image_button.setEnabled(True)
        self.status_label.setText(tr("已打码所选区域。"))

    def undo_image_change(self, step: Step) -> None:
        previous = self._undo_image_paths.pop(id(step), None)
        if previous is None:
            return
        step.screenshot, step.frame_ms = previous
        self._show_block_image(step)
        block = self._block_for(step)
        if block is not None:
            block.undo_image_button.setEnabled(False)
        self._selected_rect = None
        self.status_label.setText(tr("已撤销上一次截图修改。"))

    def _block_for(self, step: Step) -> StepBlock | None:
        for block in self.blocks:
            if block is not None and block.step is step:
                return block
        return None

    def _show_block_image(self, step: Step) -> None:
        block = self._block_for(step)
        if block is None:
            return
        path = None
        if self.allow_capture and step.screenshot:
            path = self.session_dir / step.screenshot
        if path and (not path.is_file() or not path.resolve().is_relative_to(
                self.session_dir.resolve())):
            path = None
        if self.timeline:
            self.timeline.select(step)
        self.preview.set_allow_capture(self.allow_capture)
        self.preview_label.setText(tr('第 {index} 步 · 当前截图', index=step.index))
        self.set_selection(None)
        block.preview.set_image(path)
        self.preview.set_target(step)
        block.undo_image_button.setEnabled(id(step) in self._undo_image_paths)
        if path:
            self.step_list.item(self.blocks.index(block)).setIcon(QIcon(
                self.preview._source.scaled(56, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            ))

    # ---------- 结束 ----------

    def _skip(self) -> None:
        if self._save_draft():
            self._dialog.done(QDialog.DialogCode.Rejected)

    def _accept(self) -> None:
        if self._save_draft():
            self._dialog.accept()

    def _save_draft(self) -> bool:
        self._save_fields(self._selected_step)
        self._renumber()
        try:
            self.session.save(self.session_dir)
        except OSError as exc:
            QMessageBox.critical(
                self._dialog, tr("保存失败"), tr("会话无法保存：\n{error}", error=exc)
            )
            return False
        return True

    def exec(self) -> int:
        screen = self._dialog.screen()
        if screen:
            size = screen.availableGeometry().size()
            self._dialog.resize(min(1380, size.width() - 32), min(820, size.height() - 52))
        return self._dialog.exec()
