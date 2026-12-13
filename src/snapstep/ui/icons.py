"""Qt 图标辅助：加载随包的 Lucide SVG，按当前主题前景色染色。

QIcon 本身不做主题感知，这里在每次创建时读取当前主题的颜色并给 SVG 重新着色，
浅色主题用深色描边、深色主题用浅色描边。
"""

from __future__ import annotations

from pathlib import Path

ICONS = Path(__file__).resolve().parents[1] / "resources" / "icons"


def icon_path(name: str) -> Path:
    return ICONS / f"{name}.svg"


def _tinted_svg(name: str, color: str) -> bytes:
    source = icon_path(name).read_text(encoding="utf-8")
    return source.replace('stroke="currentColor"', f'stroke="{color}"').encode("utf-8")


def icon(name: str, color: str | None = None):
    """返回 QIcon；color 为空时按当前主题前景色染色。缺失图标返回空 QIcon。"""
    from PySide6.QtGui import QIcon, QPixmap

    from .theme import TOKENS, current_theme

    if color is None:
        color = TOKENS[current_theme()]["foreground"]
    if not icon_path(name).is_file():
        return QIcon()
    icon_ = QIcon()
    from PySide6.QtCore import QByteArray

    pixmap = QPixmap()
    pixmap.loadFromData(QByteArray(_tinted_svg(name, color)), "SVG")
    icon_.addPixmap(pixmap)
    return icon_


def rec_dot(color: str = "#F53F3F"):
    """录制圆点小图标（胶囊/菜单用）。"""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

    size = 16
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(QRectF(4, 4, 8, 8))
    painter.end()
    return QIcon(pixmap)
