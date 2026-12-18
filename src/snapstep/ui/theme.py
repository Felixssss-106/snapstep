"""剪辑工作台默认采用深色主题，教程校对可单独使用浅色主题。"""

from __future__ import annotations

from string import Template

REC_RED = "#F53F3F"  # 品牌录制红（与图标、导出模板一致）

TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "background": "#ffffff",
        "foreground": "#15171d",
        "card": "#ffffff",
        "popover": "#ffffff",
        "primary": "#1d2028",
        "primary_foreground": "#fafafa",
        "secondary": "#eff2f6",
        "muted": "#eff2f6",
        "muted_foreground": "#626a79",
        "accent": "#eff2f6",
        "destructive": "#e7000b",
        "destructive_bg": "#fee2e2",
        "destructive_hover": "#fecaca",
        "border": "#dfe3eb",
        "input": "#dfe3eb",
        "ring": "#aeb5c3",
    },
    "dark": {
        "background": "#11151d",
        "foreground": "#fafafa",
        "card": "#171c26",
        "popover": "#202632",
        "primary": "#3265da",
        "primary_foreground": "#ffffff",
        "secondary": "#2b2f39",
        "muted": "#303a4b",
        "muted_foreground": "#aeb5c3",
        "accent": "#32466b",
        "destructive": "#ff6467",
        "destructive_bg": "#3b1516",
        "destructive_hover": "#4d1c1d",
        "border": "#3d4351",
        "input": "#465269",
        "ring": "#709dff",
    },
}

_BASE = Template(
    """
* { font-family: "Geist", "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI",
               "Microsoft YaHei", "PingFang SC", sans-serif;
    font-size: 14px; color: $foreground; }
/* 只有顶级容器负责底色；子控件一律透明，避免每个 QWidget 都刷一层灰底 */
QWidget { background: transparent; }
QDialog, QMainWindow, QMenu, QMessageBox { background: $popover; }
QWidget#workspace { background: $background; }
QFrame#toolbar { border-bottom: 1px solid $border; }
QWidget#stepsPanel { background: $popover; border-right: 1px solid $border; }
QFrame#detailsPanel { background: $popover; border-left: 1px solid $border; }
QLabel[muted="true"] { color: $muted_foreground; font-size: 12px; }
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
QPushButton:default:hover, QPushButton[primary="true"]:hover { background: #416ed6; color: white; }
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
QCheckBox::indicator:checked { background: #3467d4; border-color: #3467d4;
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
QTabBar::tab { background: transparent; padding: 7px 16px; margin: 3px 2px 3px 3px;
               border-radius: 6px; color: $muted_foreground; font-weight: 500; }
QTabBar::tab:selected { background: $primary; color: $primary_foreground; }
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
    return "dark"


def apply_theme(app, theme: str | None = None) -> str:
    """把主题 QSS 套到应用上，返回实际使用的主题名。"""
    theme = theme or current_theme()
    app.setStyleSheet(qss(theme))
    return theme
