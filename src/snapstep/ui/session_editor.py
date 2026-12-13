"""录制完成后的步骤整理：纪录片式窗口（左胶片条 + 右文档页内联编辑）。

对应 design/HANDOFF.md 第 5.5 节：
- 窗口 1200 × 760，顶部工具条（文档名 + 元信息 + 跳过整理 / 完成并导出）
- 左侧 208px 胶片条：缩略图 56、序号徽章、标题、动作摘要
- 右侧文档页（640 宽卡片）：元信息、标题、导语、步骤块
  - 选中步骤展开编辑：标题 / 控件名称 / 说明 / 截图（悬浮打码工具条）
  - 其余步骤折叠为「序号 + 标题」一行

按钮与旧版一一对应（上移 / 下移 / 删除 / 替换截图 / 补拍截图 / 打码模式 /
打码选区 / 撤销截图修改 / 完成并导出 / 跳过整理），裁剪区域沿用 QRubberBand。
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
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
    QVBoxLayout,
    QWidget,
)

from ..models import Session, Step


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
        raise ValueError("打码选区位于截图范围之外")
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
        return "输入文字"
    if step.action == "note":
        return "备注"
    if step.action == "shortcut":
        return f"快捷键 {step.shortcut}" if step.shortcut else "快捷键"
    control = (step.control_type or "").lower()
    if "combo" in control or "下拉" in control:
        return "点击下拉框"
    if "button" in control or "按钮" in control:
        return "点击按钮"
    labels = {
        "left_click": "点击目标",
        "right_click": "右键点击",
        "middle_click": "中键点击",
        "drag": "拖动",
        "scroll_up": "向上滚动",
        "scroll_down": "向下滚动",
        "scroll_left": "向左滚动",
        "scroll_right": "向右滚动",
        "press_enter": "按回车",
        "press_tab": "按 Tab",
        "press_escape": "按 Esc",
        "press_up": "按上方向键",
        "press_down": "按下方向键",
        "press_left": "按左方向键",
        "press_right": "按右方向键",
        "press_delete": "按 Delete",
        "press_home": "按 Home",
        "press_end": "按 End",
        "press_page_up": "按 Page Up",
        "press_page_down": "按 Page Down",
        "press_key": "按功能键",
        "click": "点击目标",
    }
    return labels.get(step.action, "操作")


class ScreenshotPreview(QLabel):
    selection_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__("此步骤没有截图")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 180)
        self.setStyleSheet(
            "background:#181a1f; color:#98a2b3; border:1px solid #515966; border-radius:8px;"
        )
        self._source = QPixmap()
        self._shown = QPixmap()
        self._selection_origin = None
        self._rubber_band = QRubberBand(QRubberBand.Rectangle, self)
        self._source_rect: tuple[int, int, int, int] | None = None
        self._allow_capture = True

    def set_allow_capture(self, allow: bool) -> None:
        self._allow_capture = allow
        self.setCursor(Qt.CrossCursor if allow else Qt.ArrowCursor)

    def set_image(self, path: Path | None) -> None:
        self._source = QPixmap(str(path)) if path is not None else QPixmap()
        self._source_rect = None
        if self._source.isNull():
            self.setPixmap(QPixmap())
            self.setText("此步骤没有截图")
        else:
            self.setText("")
            self._update_pixmap()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_pixmap()

    def _update_pixmap(self) -> None:
        if self._source.isNull():
            return
        self._shown = self._source.scaled(
            self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.setPixmap(self._shown)

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.LeftButton
            and not self._source.isNull()
            and self._allow_capture
        ):
            self._selection_origin = event.position().toPoint()
            self._rubber_band.setGeometry(QRect(self._selection_origin, self._selection_origin))
            self._rubber_band.show()

    def mouseMoveEvent(self, event) -> None:
        if self._selection_origin is not None:
            self._rubber_band.setGeometry(
                QRect(self._selection_origin, event.position().toPoint()).normalized()
            )

    def mouseReleaseEvent(self, event) -> None:
        if self._selection_origin is None:
            return
        selected = self._rubber_band.geometry().normalized()
        self._selection_origin = None
        self._rubber_band.hide()
        if selected.width() < 4 or selected.height() < 4 or self._shown.isNull():
            return
        image_rect = self._image_rect()
        selected = selected.intersected(image_rect)
        if selected.isEmpty():
            return
        scale_x = self._source.width() / self._shown.width()
        scale_y = self._source.height() / self._shown.height()
        left = round((selected.left() - image_rect.left()) * scale_x)
        top = round((selected.top() - image_rect.top()) * scale_y)
        right = round((selected.right() + 1 - image_rect.left()) * scale_x)
        bottom = round((selected.bottom() + 1 - image_rect.top()) * scale_y)
        self._source_rect = (left, top, right, bottom)
        self.selection_changed.emit(self._source_rect)

    def _image_rect(self) -> QRect:
        return QRect(
            (self.width() - self._shown.width()) // 2,
            (self.height() - self._shown.height()) // 2,
            self._shown.width(),
            self._shown.height(),
        )


class ScreenshotPane(QWidget):
    """截图 + 悬浮打码工具条（右上角，对应设计稿 shotbar）。"""

    def __init__(self, owner: SessionEditorDialog) -> None:  # noqa: F821
        super().__init__()
        self._owner = owner

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if getattr(self, "toolbar", None) is not None:
            self.toolbar.adjustSize()
            self.toolbar.move(self.width() - self.toolbar.width() - 8, 8)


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
        self.title_label = QLabel(step.title or f"步骤 {step.index}")
        self.title_label.setStyleSheet("font-size:15px;font-weight:600;")
        self.title_edit = QLineEdit(step.title or "")
        self.title_edit.setPlaceholderText(f"步骤 {step.index} 标题")
        self.up_button = owner._icon_button("chevron-up", "上移")
        self.down_button = owner._icon_button("chevron-down", "下移")
        self.delete_button = owner._icon_button("trash", "删除这一步")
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
        detail.setContentsMargins(30, 0, 0, 0)
        detail.setSpacing(6)

        control_row = QHBoxLayout()
        control_label = QLabel("控件名称")
        control_label.setFixedWidth(56)
        control_label.setStyleSheet("font-size:12px;")
        self.control_edit = QLineEdit(step.control_name or "")
        self.control_edit.setReadOnly(True)
        self.control_edit.setFixedWidth(220)
        self.control_edit.setPlaceholderText("自动识别")
        control_row.addWidget(control_label)
        control_row.addWidget(self.control_edit)
        control_row.addStretch(1)
        detail.addLayout(control_row)

        self.description_edit = QPlainTextEdit(step.description or "")
        self.description_edit.setPlaceholderText("一句话描述这一步做了什么")
        self.description_edit.setFixedHeight(64)
        detail.addWidget(self.description_edit)

        self.pane = ScreenshotPane(owner)
        pane_layout = QVBoxLayout(self.pane)
        pane_layout.setContentsMargins(0, 4, 0, 0)
        self.preview = ScreenshotPreview()
        self.preview.set_allow_capture(owner.allow_capture)
        self.preview.selection_changed.connect(owner.set_selection)
        pane_layout.addWidget(self.preview)
        detail.addWidget(self.pane)

        toolbar = QFrame()
        pane_layout_toolbar = QHBoxLayout(toolbar)
        pane_layout_toolbar.setContentsMargins(4, 4, 4, 4)
        pane_layout_toolbar.setSpacing(6)
        toolbar.setObjectName("shotBar")
        toolbar.setStyleSheet(
            f"QFrame#shotBar{{background:{tokens['popover']};"
            f"border:1px solid {tokens['border']};border-radius:8px;}}"
        )
        self.replace_image_button = QPushButton("替换截图…")
        self.replace_image_button.setProperty("flat", True)
        self.replace_image_button.clicked.connect(lambda: owner.replace_image(step))
        self.retaken_image_button = QPushButton("补拍截图")
        self.retaken_image_button.setProperty("flat", True)
        self.retaken_image_button.clicked.connect(lambda: owner.retake_screenshot(step))
        self.redact_mode = QComboBox()
        self.redact_mode.addItem("高斯模糊", "blur")
        self.redact_mode.addItem("纯色遮挡", "solid")
        self.blur_button = QPushButton("打码选区")
        self.blur_button.setProperty("primary", True)
        self.blur_button.setEnabled(False)
        self.blur_button.clicked.connect(lambda: owner.blur_selection(step, self))
        self.undo_image_button = owner._icon_button("undo-2", "撤销截图修改")
        self.undo_image_button.setEnabled(False)
        self.undo_image_button.clicked.connect(lambda: owner.undo_image_change(step))
        for widget in (
            self.replace_image_button,
            self.retaken_image_button,
            self.redact_mode,
            self.blur_button,
            self.undo_image_button,
        ):
            pane_layout_toolbar.addWidget(widget)
        toolbar.adjustSize()
        toolbar.setParent(self.pane)
        self.pane.toolbar = toolbar
        toolbar.move(8, 8)
        toolbar.raise_()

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
            self.preview.setToolTip("隐私模式下不会读取或修改截图。")

        self.title_edit.textEdited.connect(lambda _t: owner._touch())
        self.control_edit.textEdited.connect(lambda _t: owner._touch())
        self.description_edit.textChanged.connect(lambda: owner._touch())
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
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
        title = self.step.title or f"步骤 {self.step.index}"
        self.title_label.setText(title)
        self.title_edit.setText(self.step.title or "")
        self.control_edit.setText(self.step.control_name or "")
        self.description_edit.setPlainText(self.step.description or "")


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
        from .. import __version__
        from . import icons
        from .theme import apply_theme

        self.session = session
        self.session_dir = session_dir
        self.allow_capture = allow_capture
        self.config = config
        self.blocks: list[StepBlock] = []
        self._selected_rect: tuple[int, int, int, int] | None = None
        self._undo_image_paths: dict[int, str] = {}
        self._selected_step: Step | None = None
        self._selection_owner: StepBlock | None = None
        self._loading = False
        self._dirty = False

        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            apply_theme(app)

        dialog = QDialog(parent)
        dialog.setWindowTitle(f"{session.title or '整理录制步骤'} — SnapStep")
        dialog.resize(1200, 760)
        root = QVBoxLayout(dialog)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 工具条 ----
        bar = QFrame()
        bar.setFixedHeight(48)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(16, 0, 12, 0)
        bar_layout.setSpacing(10)
        self.doc_name = QLabel(session.title or "整理录制步骤")
        self.doc_name.setStyleSheet("font-size:14px;font-weight:500;")
        self.doc_meta = QLabel(self._meta_text())
        self.doc_meta.setStyleSheet("font-size:12px;")
        bar_layout.addWidget(self.doc_name)
        bar_layout.addWidget(self.doc_meta)
        bar_layout.addStretch(1)
        self.skip_button = QPushButton("跳过整理")
        self.skip_button.setProperty("flat", True)
        self.skip_button.clicked.connect(self._skip)
        self.finish_button = QPushButton("完成并导出")
        self.finish_button.setDefault(True)
        self.finish_button.setIcon(icons.icon("download", "#fafafa"))
        self.finish_button.clicked.connect(self._accept)
        bar_layout.addWidget(self.skip_button)
        bar_layout.addWidget(self.finish_button)
        root.addWidget(bar)

        # ---- 主体 ----
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body_widget = QWidget()
        body_widget.setLayout(body)
        root.addWidget(body_widget, 1)

        # 左：胶片条
        strip = QWidget()
        strip.setFixedWidth(208)
        strip_layout = QVBoxLayout(strip)
        strip_layout.setContentsMargins(6, 8, 6, 8)
        strip_layout.setSpacing(2)
        strip_head = QHBoxLayout()
        strip_label = QLabel("步骤")
        strip_label.setStyleSheet("font-size:12px;")
        self.strip_count = QLabel(str(len(session.steps)))
        self.strip_count.setStyleSheet("font-size:12px;")
        strip_head.addWidget(strip_label)
        strip_head.addStretch(1)
        strip_head.addWidget(self.strip_count)
        strip_layout.addLayout(strip_head)
        self.step_list = QListWidget()
        self.step_list.setIconSize(QPixmap(56, 32).size())
        self.step_list.currentRowChanged.connect(self._select_row)
        strip_layout.addWidget(self.step_list, 1)
        body.addWidget(strip)

        # 右：文档页滚动区
        from .theme import TOKENS, current_theme

        tokens = TOKENS[current_theme()]
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.doc_desk = QWidget()
        self.doc_desk.setObjectName("docDesk")
        # 用 ID 选择器：无限定的声明会级联到全部子控件，把灰底刷进每个输入框
        self.doc_desk.setStyleSheet(
            f"QWidget#docDesk{{background:{tokens['muted']};}}"
            if current_theme() == "light"
            else f"QWidget#docDesk{{background:{tokens['background']};}}"
        )
        desk_layout = QHBoxLayout(self.doc_desk)
        desk_layout.setContentsMargins(24, 20, 24, 20)
        desk_layout.addStretch(1)
        self.page = QFrame()
        self.page.setFixedWidth(640)
        self.page.setSizePolicy(
            self.page.sizePolicy().horizontalPolicy(),
            self.page.sizePolicy().verticalPolicy().Expanding,
        )
        self.page.setObjectName("docPage")
        self.page.setStyleSheet(
            f"QFrame#docPage{{background:{tokens['card']};border-radius:14px;"
            f"border:1px solid {tokens['border']};}}"
        )
        page_layout = QVBoxLayout(self.page)
        page_layout.setContentsMargins(32, 24, 32, 28)
        page_layout.setSpacing(4)
        self.page_meta = QLabel(
            f"{self._when_text()} · SnapStep v{__version__}"
        )
        self.page_meta.setStyleSheet("font-size:12px;")
        self.page_title = QLineEdit(session.title or "未命名教程")
        self.page_title.setPlaceholderText("教程标题")
        self.page_title.setStyleSheet(
            "font-size:20px;font-weight:600;border:0;padding:0;min-height:30px;"
            "background:transparent;"
        )
        self.page_intro = QPlainTextEdit(session.intro or "")
        self.page_intro.setPlaceholderText("一句话说明这篇教程做什么")
        self.page_intro.setFixedHeight(44)
        self.page_intro.setStyleSheet(
            "font-size:14px;border:0;background:transparent;padding:0;"
        )
        page_layout.addWidget(self.page_meta)
        page_layout.addWidget(self.page_title)
        page_layout.addWidget(self.page_intro)
        self.steps_container = QWidget()
        self.steps_layout = QVBoxLayout(self.steps_container)
        self.steps_layout.setContentsMargins(0, 0, 0, 0)
        self.steps_layout.setSpacing(4)
        page_layout.addWidget(self.steps_container)
        page_layout.addStretch(1)
        desk_layout.addWidget(self.page)
        desk_layout.addStretch(1)
        self.scroll.setWidget(self.doc_desk)
        body.addWidget(self.scroll, 1)

        self.page_title.textEdited.connect(lambda _t: self._touch())
        self.page_intro.textChanged.connect(self._touch)

        self.status_label = QLabel("修改会自动保存；完成后点击「完成并导出」。")
        self.status_label.setStyleSheet("font-size:12px;")
        root.addWidget(self.status_label)

        self._dialog = dialog
        self._load(session)

    # ---------- 构建 ----------

    def _meta_text(self) -> str:
        return f"{len(self.session.steps)} 步 · {self._when_text()} 录制"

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
            block = StepBlock(self, step)
            self.blocks.append(block)
            self.steps_layout.addWidget(block)
            self.step_list.item(index).setText(self._strip_text(step))
        # 缩略图（56px）与序号徽章在第 2 行显示为文本；用图标承载缩略图
        for index, step in enumerate(session.steps):
            item = self.step_list.item(index)
            image = self.session_dir / step.screenshot if step.screenshot else None
            if image and image.is_file():
                from PySide6.QtGui import QIcon

                pixmap = QPixmap(str(image)).scaled(
                    56, 32, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
                )
                item.setIcon(QIcon(pixmap))
        self._loading = False
        if session.steps:
            self.step_list.setCurrentRow(0)
        self._refresh_strip_count()

    def _strip_text(self, step: Step) -> str:
        title = step.title or f"步骤 {step.index}"
        return f"{step.index}  {title}\n     {step_summary(step)}"

    def _refresh_strip_count(self) -> None:
        self.strip_count.setText(str(len(self.session.steps)))

    # ---------- 选择与编辑 ----------

    def _select_row(self, row: int) -> None:
        if self._loading or not (0 <= row < len(self.session.steps)):
            return
        self._save_fields(self._selected_step)
        self._selected_step = self.session.steps[row]
        self._selection_owner = self.blocks[row]
        for index, block in enumerate(self.blocks):
            block.set_selected(index == row)
        block = self.blocks[row]
        block.refresh_from_step()
        image = None
        if self._selected_step.screenshot:
            candidate = self.session_dir / self._selected_step.screenshot
            image = candidate if candidate.is_file() else None
        block.preview.set_image(image)
        block.undo_image_button.setEnabled(
            self.allow_capture and id(self._selected_step) in self._undo_image_paths
        )
        self._selected_rect = None
        block.blur_button.setEnabled(False)
        self.scroll.ensureWidgetVisible(block, 0, 40)

    def _save_fields(self, step: Step | None) -> None:
        if step is None or self._loading:
            return
        title_text = self.page_title.text().strip()
        self.session.title = title_text or None
        intro_text = self.page_intro.toPlainText().strip()
        self.session.intro = intro_text or None
        block = self._selection_owner
        if block is not None and block.step is step:
            step.title = block.title_edit.text().strip() or None
            step.control_name = block.control_edit.text().strip() or None
            step.description = block.description_edit.toPlainText().strip() or None

    def _touch(self) -> None:
        self._dirty = True

    def _first(self) -> Step | None:
        return self.session.steps[0] if self.session.steps else None

    def _last(self) -> Step | None:
        return self.session.steps[-1] if self.session.steps else None

    # ---------- 操作 ----------

    def move_block(self, step: Step, offset: int) -> None:
        index = self.session.steps.index(step)
        target = index + offset
        if not 0 <= target < len(self.session.steps):
            return
        self._save_fields(step)
        self.session.steps[index], self.session.steps[target] = (
            self.session.steps[target],
            self.session.steps[index],
        )
        self._renumber()
        self._reload_lists(target)

    def delete_block(self, step: Step) -> None:
        if len(self.session.steps) <= 1:
            return
        index = self.session.steps.index(step)
        self._save_fields(step)
        del self.session.steps[index]
        self._renumber()
        self._reload_lists(min(index, len(self.session.steps) - 1))

    def _renumber(self) -> None:
        for index, step in enumerate(self.session.steps, start=1):
            step.index = index

    def _reload_lists(self, selected_row: int) -> None:
        self._save_fields(self._selected_step)
        self._load(self.session)
        if self.session.steps:
            self.step_list.setCurrentRow(max(0, min(selected_row, len(self.session.steps) - 1)))

    # ---------- 截图操作 ----------

    def set_selection(self, rect) -> None:
        self._selected_rect = rect
        owner = self._selection_owner
        if owner is not None:
            owner.blur_button.setEnabled(self.allow_capture and rect is not None)

    def _remember_image(self, step: Step) -> None:
        if step.screenshot:
            self._undo_image_paths[id(step)] = step.screenshot

    def replace_image(self, step: Step) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self._dialog,
            "选择步骤截图",
            str(Path.home()),
            "图片 (*.png *.jpg *.jpeg *.bmp)",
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
            self.status_label.setText(f"替换失败：{exc}")
            return
        self._remember_image(step)
        step.screenshot = destination.relative_to(self.session_dir).as_posix()
        self._show_block_image(step)
        self.status_label.setText("已替换截图。")

    def retake_screenshot(self, step: Step) -> None:
        if not self.allow_capture:
            return
        self._save_fields(step)
        self._dialog.hide()
        self.status_label.setText("请切换到要补拍的界面，2 秒后截图。")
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
            self.status_label.setText("已补拍截图。")
            self._show_block_image(step)
        except Exception as exc:
            self.status_label.setText(f"补拍失败：{exc}")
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
            self.status_label.setText(f"打码失败：{exc}")
            return
        self._remember_image(step)
        step.screenshot = destination.relative_to(self.session_dir).as_posix()
        self._show_block_image(step)
        self._selected_rect = None
        block.blur_button.setEnabled(False)
        block.undo_image_button.setEnabled(True)
        self.status_label.setText("已打码所选区域。")

    def undo_image_change(self, step: Step) -> None:
        previous = self._undo_image_paths.pop(id(step), None)
        if previous is None:
            return
        step.screenshot = previous
        self._show_block_image(step)
        block = self._block_for(step)
        if block is not None:
            block.undo_image_button.setEnabled(False)
        self._selected_rect = None
        self.status_label.setText("已撤销上一次截图修改。")

    def _block_for(self, step: Step) -> StepBlock | None:
        for block in self.blocks:
            if block.step is step:
                return block
        return None

    def _show_block_image(self, step: Step) -> None:
        block = self._block_for(step)
        if block is None:
            return
        path = self.session_dir / step.screenshot if step.screenshot else None
        block.preview.set_image(path if path and path.is_file() else None)

    # ---------- 结束 ----------

    def _skip(self) -> None:
        self._dialog.reject()

    def _accept(self) -> None:
        self._save_fields(self._selected_step)
        self._renumber()
        try:
            self.session.save(self.session_dir)
        except OSError as exc:
            QMessageBox.critical(self._dialog, "保存失败", f"会话无法保存：\n{exc}")
            return
        self._dialog.accept()

    def exec(self) -> int:
        return self._dialog.exec()
