"""设计令牌与 QSS 主题（对应 design/shadcn 的 shadcn/ui Nova 预设）。

Qt 的 QSS 不支持 oklch()，这里保存换算好的 sRGB 值；数值来源与
design/shadcn/assets/shadcn.css 一一对应（neutral 主题 + Nova 风格）。
浅色 / 深色各一套，跟随系统主题切换。

注意：QSS 不支持 CSS 变量，所以模板里用 {token} 占位，按主题 format 展开。
"""

from __future__ import annotations

from string import Template

REC_RED = "#F53F3F"  # 品牌录制红（与图标、导出模板一致）

TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "background": "#ffffff",
        "foreground": "#0a0a0a",
        "card": "#ffffff",
        "popover": "#ffffff",
        "primary": "#171717",
        "primary_foreground": "#fafafa",
        "secondary": "#f5f5f5",
        "muted": "#f5f5f5",
        "muted_foreground": "#737373",
        "accent": "#f5f5f5",
        "destructive": "#e7000b",
        "destructive_bg": "#fee2e2",
        "destructive_hover": "#fecaca",
        "border": "#e5e5e5",
        "input": "#e5e5e5",
        "ring": "#a1a1a1",
    },
    "dark": {
        "background": "#0a0a0a",
        "foreground": "#fafafa",
        "card": "#171717",
        "popover": "#171717",
        "primary": "#e5e5e5",
        "primary_foreground": "#171717",
        "secondary": "#262626",
        "muted": "#262626",
        "muted_foreground": "#a1a1a1",
        "accent": "#262626",
        "destructive": "#ff6467",
        "destructive_bg": "#3b1516",
        "destructive_hover": "#4d1c1d",
        "border": "#2e2e2e",
        "input": "#2e2e2e",
        "ring": "#737373",
    },
}

_BASE = Template(
    """
* { font-family: "Geist", "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI",
               "Microsoft YaHei", "PingFang SC", sans-serif;
    font-size: 14px; color: $foreground; }
/* 只有顶级容器负责底色；子控件一律透明，避免每个 QWidget 都刷一层灰底 */
QDialog, QMainWindow, QMenu, QMessageBox { background: $popover; }
QWidget { background: transparent; }
QLabel { background: transparent; }
QToolTip { background: $popover; color: $foreground; border: 1px solid $border;
           padding: 4px 8px; border-radius: 6px; }

/* Button：默认 32px，圆角 8；primary / ghost / outline / destructive */
QPushButton { background: transparent; border: 1px solid transparent; border-radius: 8px;
              padding: 0 10px; min-height: 30px; font-weight: 500; }
QPushButton:hover { background: $muted; }
QPushButton:disabled { color: $muted_foreground; opacity: .5; }
QPushButton:default, QPushButton[primary="true"] {
    background: $primary; color: $primary_foreground; }
QPushButton:default:hover, QPushButton[primary="true"]:hover { background: $foreground; }
QPushButton[outline="true"] { border: 1px solid $border; }
QPushButton[danger="true"] { background: $destructive_bg; color: $destructive; }
QPushButton[danger="true"]:hover { background: $destructive_hover; }
QPushButton[flat="true"] { color: $muted_foreground; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {
    background: $card; border: 1px solid $input; border-radius: 8px;
    padding: 0 10px; min-height: 30px; selection-background-color: $primary;
    selection-color: $primary_foreground; }
QPlainTextEdit, QTextEdit { padding: 6px 10px; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: $ring; }
QLineEdit:read-only { color: $muted_foreground; }
QComboBox::drop-down { border: 0; width: 20px; }
QComboBox QAbstractItemView { background: $popover; border: 1px solid $border;
    selection-background-color: $accent; selection-color: $foreground; padding: 4px; }

QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px;
    border: 1px solid $input; background: transparent; }
QCheckBox::indicator:checked { background: $primary; border-color: $primary;
    image: url(__CHECK_ICON__); }

QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: 0; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 5px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: $muted_foreground; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu { background: $popover; border: 1px solid $border; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 5px 10px; border-radius: 6px; }
QMenu::item:selected { background: $accent; }
QMenu::item:disabled { color: $muted_foreground; }
QMenu::separator { height: 1px; background: $border; margin: 4px -4px; }

QTabWidget::pane { border: 0; }
QTabWidget::tab-bar { left: 0; }
QTabBar { background: $muted; border-radius: 8px; }
QTabBar::tab { background: transparent; padding: 5px 10px; margin: 3px 2px 3px 3px;
               border-radius: 6px; color: $muted_foreground; font-weight: 500; }
QTabBar::tab:selected { background: $card; color: $foreground; }
QTabBar::tab:hover:!selected { color: $foreground; }

QListWidget { background: transparent; border: 0; outline: 0; }
QListWidget::item { border-radius: 8px; padding: 4px 8px; }
QListWidget::item:selected { background: $muted; color: $foreground; }
QListWidget::item:hover:!selected { background: $accent; }

QGroupBox { border: 0; margin: 0; padding: 0; font-weight: 500; }
QDialogButtonBox QPushButton { min-width: 72px; }

QSlider::groove:horizontal { height: 4px; background: $border; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px;
    background: $primary; }
"""
)


def _check_icon() -> str:
    """勾选图标：QSS 无法内联 SVG，用随包资源里的 PNG（resources/ 下）。"""
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "resources" / "check.png"
    return path.as_posix()


def qss(theme: str = "light") -> str:
    """返回某一主题的完整 QSS。theme 只接受 light / dark。"""
    tokens = TOKENS.get(theme, TOKENS["light"])
    return TokenTemplate(_BASE.template.replace("__CHECK_ICON__", _check_icon())).substitute(
        tokens
    )


class TokenTemplate(Template):
    """允许令牌名里带下划线、且只替换 $name 形式。"""

    idpattern = r"(?a:[_a-z][_a-z0-9]*)"


def current_theme() -> str:
    """跟随系统主题；取不到时用浅色。"""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return "light"
    try:
        scheme = app.styleHints().colorScheme()
    except Exception:
        return "light"
    return "dark" if scheme == Qt.ColorScheme.Dark else "light"


def apply_theme(app, theme: str | None = None) -> str:
    """把主题 QSS 套到应用上，返回实际使用的主题名。"""
    theme = theme or current_theme()
    app.setStyleSheet(qss(theme))
    return theme
