"""设置对话框：四页签（录制 / AI 文案 / 导出 / 关于）。

布局对应 design/shadcn/bc-settings.html：宽 560、每行「标签 + 说明」在左、
控件靠右，页脚「取消 / 保存」。控件属性名沿用旧版，测试与其它模块依赖不变。
"""

from __future__ import annotations

from pathlib import Path

from ..config import API_PRESETS, API_PROTOCOLS, Config, load_config, save_config


class SettingsDialog:
    """QDialog 表单。用法：

        dialog = SettingsDialog()
        if dialog.run():  # 返回 True 表示已保存
            ...
    """

    def __init__(self, parent=None) -> None:
        from PySide6.QtWidgets import (
            QDialog,
            QHBoxLayout,
            QLabel,
            QPushButton,
            QTabWidget,
            QVBoxLayout,
        )

        from .theme import apply_theme

        self.cfg: Config = load_config()
        self.hotkey_changed = False
        self._preset_names = list(API_PRESETS)

        if parent is None:
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None:
                apply_theme(app)

        dialog = QDialog(parent)
        dialog.setWindowTitle("设置")
        dialog.setMinimumWidth(560)
        root = QVBoxLayout(dialog)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        title = QLabel("设置")
        title.setStyleSheet("font-size:16px;font-weight:500;")
        subtitle = QLabel("配置保存在 ~/.snapstep/config.json，录制中无法修改。")
        subtitle.setProperty("muted", True)
        root.addWidget(title)
        root.addWidget(subtitle)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._record_tab(), "录制")
        self.tabs.addTab(self._ai_tab(), "AI 文案")
        self.tabs.addTab(self._export_tab(), "导出")
        self.tabs.addTab(self._about_tab(), "关于")
        root.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(dialog.reject)
        btn_save = QPushButton("保存")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._save_and_accept)
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_save)
        root.addLayout(footer)

        # 预设切换 → 填充 base_url / model（用户改过就不覆盖）
        self._initial = (self.edit_base_url.text(), self.edit_model.text())
        matching_preset = next(
            (
                name
                for name, preset in API_PRESETS.items()
                if name != "自定义"
                and self.cfg.api.protocol == preset["protocol"]
                and self._initial == (preset["base_url"], preset["model"])
            ),
            "自定义",
        )
        self.combo_preset.setCurrentText(matching_preset)
        self.combo_preset.currentTextChanged.connect(self._apply_preset)

        # AI 页签顶部结论依赖三个字段，等控件都建好后再渲染
        self._refresh_ai_status()
        for widget in (self.edit_base_url, self.edit_model, self.edit_key):
            widget.textChanged.connect(self._refresh_ai_status)

        self._dialog = dialog

    # ---------- 页签 ----------

    def _row(self, label_text: str, desc: str, control):
        """一行设置：左「标签 + 说明」，右控件。返回 QWidget。"""
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 3, 0, 3)
        layout.setSpacing(24)
        text = QVBoxLayout()
        text.setSpacing(1)
        label = QLabel(label_text)
        label.setStyleSheet("font-weight:500;")
        text.addWidget(label)
        if desc:
            hint = QLabel(desc)
            hint.setWordWrap(True)
            hint.setProperty("muted", True)
            text.addWidget(hint)
        layout.addLayout(text, 1)
        if control is not None:
            layout.addWidget(control, 0)
        return row

    def _record_tab(self):
        from PySide6.QtWidgets import (
            QCheckBox,
            QLineEdit,
            QSpinBox,
            QVBoxLayout,
            QWidget,
        )

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(4)
        self.edit_hotkey = QLineEdit(self.cfg.hotkey)
        self.edit_hotkey.setPlaceholderText("<ctrl>+<alt>+s")
        self.edit_hotkey.setFixedWidth(180)
        layout.addWidget(
            self._row(
                "全局快捷键",
                "开始 / 停止录制，后台常驻时随时可用",
                self.edit_hotkey,
            )
        )
        self.spin_settle = QSpinBox()
        self.spin_settle.setRange(0, 5000)
        self.spin_settle.setSuffix(" ms")
        self.spin_settle.setFixedWidth(84)
        self.spin_settle.setValue(self.cfg.capture.settle_max_ms)
        self.spin_settle.setToolTip(
            "点击后持续比对画面，界面停止变化即取「稳定帧」；这里是等待上限。\n"
            "加载慢的界面调大，操作快的场景调小。"
        )
        layout.addWidget(
            self._row(
                "界面稳定等待上限",
                "点击后持续比对画面，界面停止变化即取「稳定帧」；加载慢的界面调大。",
                self.spin_settle,
            )
        )
        self.check_privacy = QCheckBox()
        self.check_privacy.setChecked(self.cfg.privacy.privacy_mode)
        layout.addWidget(
            self._row("隐私模式", "完全不截屏，只记录步骤文字", self.check_privacy)
        )
        self.check_mask = QCheckBox()
        self.check_mask.setChecked(self.cfg.privacy.mask_passwords)
        layout.addWidget(
            self._row(
                "密码框输入自动隐藏", "尽力检测密码框，其中的键入以 •••• 代替", self.check_mask
            )
        )
        self.check_filter = QCheckBox()
        self.check_filter.setChecked(self.cfg.capture.filter_idle_clicks)
        layout.addWidget(
            self._row(
                "自动过滤无变化的无效点击",
                "停止录制时比对相邻步骤的画面，没点出变化且没有输入的点击会被剔除。",
                self.check_filter,
            )
        )
        self.check_control_names = QCheckBox()
        self.check_control_names.setChecked(self.cfg.capture.capture_control_names)
        layout.addWidget(
            self._row(
                "记录控件名称",
                "通过 Windows UI Automation 读取点击 / 快捷键对应的控件名称，仅保存在本机。",
                self.check_control_names,
            )
        )
        self.check_shortcuts = QCheckBox()
        self.check_shortcuts.setChecked(self.cfg.capture.record_shortcuts)
        layout.addWidget(
            self._row(
                "记录快捷键步骤",
                "把 Ctrl+S 等组合键记录为快捷键步骤；关闭后组合键既不记成步骤，也不当作输入文本。",
                self.check_shortcuts,
            )
        )
        layout.addStretch(1)
        return tab

    def _ai_tab(self):
        from PySide6.QtWidgets import (
            QCheckBox,
            QComboBox,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QPushButton,
            QVBoxLayout,
            QWidget,
        )

        from . import icons

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(4)

        self.ai_status = QLabel()
        self.ai_status.setWordWrap(True)
        layout.addWidget(self.ai_status)

        self.combo_preset = QComboBox()
        self.combo_preset.addItems(self._preset_names)
        self.combo_preset.setFixedWidth(180)
        layout.addWidget(
            self._row("预设", "选择后自动填入 Base URL 和模型", self.combo_preset)
        )
        self.combo_protocol = QComboBox()
        self.combo_protocol.addItems(list(API_PROTOCOLS))
        self.combo_protocol.setCurrentText(self.cfg.api.protocol)
        self.combo_protocol.setFixedWidth(180)
        layout.addWidget(
            self._row("协议", "OpenAI 兼容接口或 Anthropic 接口", self.combo_protocol)
        )
        self.edit_base_url = QLineEdit(self.cfg.api.base_url)
        self.edit_base_url.setPlaceholderText("https://your-api-host/v1")
        self.edit_base_url.setFixedWidth(280)
        layout.addWidget(self._row("Base URL", "", self.edit_base_url))
        self.edit_model = QLineEdit(self.cfg.api.model)
        self.edit_model.setPlaceholderText("your-model-name")
        self.edit_model.setFixedWidth(280)
        layout.addWidget(self._row("模型", "", self.edit_model))

        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(4)
        self.edit_key = QLineEdit(self.cfg.api.api_key)
        self.edit_key.setEchoMode(QLineEdit.Password)
        self.edit_key.setFixedWidth(240)
        self.reveal_button = QPushButton()
        self.reveal_button.setFixedSize(28, 28)
        self.reveal_button.setProperty("flat", True)
        self.reveal_button.setIcon(icons.icon("eye"))
        self.reveal_button.setToolTip("显示 / 隐藏 API Key")
        self.reveal_button.setCheckable(True)
        self.reveal_button.toggled.connect(
            lambda shown: self.edit_key.setEchoMode(
                QLineEdit.Normal if shown else QLineEdit.Password
            )
        )
        key_layout.addWidget(self.edit_key)
        key_layout.addWidget(self.reveal_button)
        layout.addWidget(self._row("API Key", "只保存在本机配置文件", key_row))

        self.combo_lang = QComboBox()
        self.combo_lang.addItems(["zh", "en"])
        self.combo_lang.setCurrentText(self.cfg.api.language)
        self.combo_lang.setFixedWidth(120)
        layout.addWidget(self._row("文案语言", "", self.combo_lang))

        self.check_vision = QCheckBox()
        self.check_vision.setChecked(self.cfg.api.vision)
        layout.addWidget(
            self._row(
                "AI 视觉读截图",
                "把截图发给 AI 识别控件，需要支持视觉的模型；开启后每步截图会随请求上传。",
                self.check_vision,
            )
        )
        note = QLabel()
        note.setWordWrap(True)
        note.setProperty("muted", True)
        note.setText("默认只发送操作文字摘要；打开「AI 视觉读截图」后截图才会发给该 API。")
        layout.addWidget(note)
        layout.addStretch(1)
        self._ai_note = note
        self._ai_note_icon = icons
        return tab

    def _export_tab(self):
        from PySide6.QtWidgets import (
            QCheckBox,
            QComboBox,
            QHBoxLayout,
            QLineEdit,
            QPushButton,
            QVBoxLayout,
            QWidget,
        )

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(4)
        self.combo_format = QComboBox()
        self.combo_format.addItems(["html", "md", "docx", "pdf"])
        self.combo_format.setCurrentText(self.cfg.export.format)
        self.combo_format.setFixedWidth(120)
        layout.addWidget(
            self._row(
                "默认格式",
                "HTML 适合直接发人，Markdown 适合贴 wiki / 仓库，Word 适合正式文档，PDF 适合打印",
                self.combo_format,
            )
        )
        dir_row = QWidget()
        dir_layout = QHBoxLayout(dir_row)
        dir_layout.setContentsMargins(0, 0, 0, 0)
        dir_layout.setSpacing(8)
        self.edit_export_dir = QLineEdit(self.cfg.export.dir)
        self.edit_export_dir.setPlaceholderText("默认：<会话目录>\\export")
        self.edit_export_dir.setFixedWidth(200)
        btn_browse = QPushButton("浏览…")
        btn_browse.clicked.connect(self._browse_export_dir)
        dir_layout.addWidget(self.edit_export_dir)
        dir_layout.addWidget(btn_browse)
        layout.addWidget(
            self._row(
                "导出目录",
                "留空时导出到会话目录下的 export；自定义目录会按 "
                "SnapStep-<时间戳> 建子文件夹，多次导出互不覆盖。",
                dir_row,
            )
        )
        self.check_embed = QCheckBox()
        self.check_embed.setChecked(self.cfg.export.embed_images)
        layout.addWidget(
            self._row(
                "HTML 内嵌截图",
                "导出为单文件，截图以 base64 内嵌，方便直接分享",
                self.check_embed,
            )
        )
        self.check_mask_sensitive = QCheckBox()
        self.check_mask_sensitive.setChecked(self.cfg.export.mask_sensitive)
        layout.addWidget(
            self._row(
                "自动打码敏感信息",
                "导出时自动打码手机号 / 邮箱 / 身份证 / 银行卡；只替换导出文本里的敏感串。",
                self.check_mask_sensitive,
            )
        )
        self.edit_team = QLineEdit(self.cfg.export.team)
        self.edit_team.setPlaceholderText("团队/公司名，显示在教程页脚")
        self.edit_team.setFixedWidth(280)
        layout.addWidget(self._row("团队署名", "显示在导出教程页脚，可留空", self.edit_team))
        template_row = QWidget()
        template_layout = QHBoxLayout(template_row)
        template_layout.setContentsMargins(0, 0, 0, 0)
        template_layout.setSpacing(8)
        self.edit_template = QLineEdit(self.cfg.export.template)
        self.edit_template.setPlaceholderText("含 guide.html.j2 的目录")
        self.edit_template.setFixedWidth(200)
        btn_template = QPushButton("浏览…")
        btn_template.clicked.connect(self._browse_template_dir)
        template_layout.addWidget(self.edit_template)
        template_layout.addWidget(btn_template)
        layout.addWidget(
            self._row("HTML 模板", "自定义模板目录，留空用内置模板", template_row)
        )
        layout.addStretch(1)
        return tab

    def _about_tab(self):
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

        from .. import __version__
        from . import icons

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(4)

        self.version_label = QLabel(f"SnapStep v{__version__} · 开源版 Scribe / Tango 平替")
        self.version_label.setStyleSheet("font-weight:500;")
        check_button = QPushButton("检查更新")
        check_button.setProperty("outline", True)
        check_button.setIcon(icons.icon("refresh-cw"))
        check_button.clicked.connect(self._check_updates)
        version_row = QWidget()
        version_layout = QHBoxLayout(version_row)
        version_layout.setContentsMargins(0, 0, 0, 0)
        version_layout.addWidget(self.version_label)
        version_layout.addStretch(1)
        version_layout.addWidget(check_button)
        layout.addWidget(version_row)

        from ..config import config_dir

        data_label = QLabel("配置、会话、截图都在 ~/.snapstep，删掉目录即彻底清除")
        data_label.setProperty("muted", True)
        open_button = QPushButton("打开")
        open_button.setProperty("outline", True)
        open_button.setIcon(icons.icon("folder-open"))
        open_button.clicked.connect(
            lambda: self._open_path(config_dir())
        )
        data_row = QWidget()
        data_layout = QHBoxLayout(data_row)
        data_layout.setContentsMargins(0, 0, 0, 0)
        data_layout.addWidget(data_label)
        data_layout.addStretch(1)
        data_layout.addWidget(open_button)
        layout.addWidget(data_row)

        link_label = QLabel("问题反馈和功能建议请提 Issue")
        link_label.setProperty("muted", True)
        link = QLabel(
            '<a href="https://github.com/Felixssss-106/snapstep">'
            "github.com/Felixssss-106/snapstep</a>"
        )
        link.setOpenExternalLinks(True)
        link.setTextFormat(link.textFormat().RichText)
        link_row = QWidget()
        link_layout = QHBoxLayout(link_row)
        link_layout.setContentsMargins(0, 0, 0, 0)
        link_layout.addWidget(link_label)
        link_layout.addStretch(1)
        link_layout.addWidget(link)
        layout.addWidget(link_row)
        layout.addStretch(1)
        return tab

    # ---------- 行为 ----------

    def _refresh_ai_status(self) -> None:
        from . import icons

        configured = bool(
            self.edit_base_url.text().strip()
            and self.edit_key.text().strip()
            and self.edit_model.text().strip()
        )
        color = "#22a06b" if configured else "#b8860b"
        text = (
            "已配置，教程文案将由 AI 生成。调用失败时自动退回本地模板文案，教程永远能生成。"
            if configured
            else "未配置 AI，教程文案使用本地模板。填写 Base URL、模型和 API Key 后启用 AI。"
        )
        self.ai_status.setText(f'<span style="color:{color}">●</span> {text}')
        self._refresh_ai_status_icon = icons

    def _check_updates(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        from ..updates import check_for_update

        update = check_for_update()
        if update is None:
            QMessageBox.information(self._dialog, "检查更新", "当前已是最新版本。")
            return
        QMessageBox.information(
            self._dialog,
            "检查更新",
            f"有新版本 v{update.version}\n{update.release_url}",
        )

    @staticmethod
    def _open_path(path: Path) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _browse_export_dir(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        chosen = QFileDialog.getExistingDirectory(
            self._dialog, "选择导出目录", self.edit_export_dir.text() or str(Path.home())
        )
        if chosen:
            self.edit_export_dir.setText(chosen)

    def _browse_template_dir(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        chosen = QFileDialog.getExistingDirectory(
            self._dialog, "选择 HTML 模板目录", self.edit_template.text() or str(Path.home())
        )
        if chosen:
            self.edit_template.setText(chosen)

    def _apply_preset(self, name: str) -> None:
        preset = API_PRESETS.get(name)
        if not preset or name == "自定义":
            return
        if preset["protocol"] in API_PROTOCOLS:
            self.combo_protocol.setCurrentText(preset["protocol"])
        if (self.edit_base_url.text(), self.edit_model.text()) != self._initial:
            return
        self.edit_base_url.setText(preset["base_url"])
        self.edit_model.setText(preset["model"])

    def run(self) -> bool:
        """打开对话框；返回 True 表示用户保存了设置。"""
        return self._dialog.exec() == self._dialog.Accepted

    def _save_and_accept(self) -> None:
        from .tray import safe_hotkey

        new_hotkey = safe_hotkey(self.edit_hotkey.text().strip())
        self.hotkey_changed = new_hotkey != self.cfg.hotkey
        self.cfg.hotkey = new_hotkey
        self.cfg.capture.settle_max_ms = self.spin_settle.value()
        self.cfg.capture.filter_idle_clicks = self.check_filter.isChecked()
        self.cfg.capture.capture_control_names = self.check_control_names.isChecked()
        self.cfg.capture.record_shortcuts = self.check_shortcuts.isChecked()
        self.cfg.privacy.privacy_mode = self.check_privacy.isChecked()
        self.cfg.privacy.mask_passwords = self.check_mask.isChecked()
        self.cfg.api.protocol = self.combo_protocol.currentText()
        self.cfg.api.base_url = self.edit_base_url.text().strip()
        self.cfg.api.model = self.edit_model.text().strip()
        self.cfg.api.api_key = self.edit_key.text().strip()
        self.cfg.api.language = self.combo_lang.currentText()
        self.cfg.api.vision = self.check_vision.isChecked()
        self.cfg.export.format = self.combo_format.currentText()
        self.cfg.export.embed_images = self.check_embed.isChecked()
        self.cfg.export.mask_sensitive = self.check_mask_sensitive.isChecked()
        self.cfg.export.team = self.edit_team.text().strip()
        self.cfg.export.template = self.edit_template.text().strip()
        self.cfg.export.dir = self.edit_export_dir.text().strip()
        try:
            save_config(self.cfg)
        except OSError as exc:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(
                self._dialog,
                "保存失败",
                f"设置无法写入配置文件：\n{exc}",
            )
            return
        self._dialog.accept()
