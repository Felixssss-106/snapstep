"""整理窗口的时间轴。所有解码工作在单个后台线程执行。"""

from __future__ import annotations

from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ..i18n import tr
from ..models import Session, Step
from ..video import VideoReader


def clock(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


class FilmStrip(QSlider):
    clicked = Signal()

    def __init__(self, session):
        super().__init__(Qt.Horizontal)
        self.session = session
        self.setRange(0, len(session.frame_times) - 1)
        self.setFixedHeight(80)
        self.setCursor(Qt.PointingHandCursor)
        self.thumbs = {}
        self.count = min(14, len(session.frame_times))
        self.setAccessibleName(tr("录屏时间轴，左右方向键逐帧查看"))

    def _seek(self, event):
        times = self.session.frame_times
        target = event.position().x() * times[-1] / max(1, self.width() - 1)
        self.setValue(min(self.maximum(), bisect_left(times, target)))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus()
            self._seek(event)
            self.clicked.emit()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._seek(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        times = self.session.frame_times
        length = max(1, times[-1])
        width = self.width() / self.count
        painter.fillRect(0, 19, self.width(), 54, QColor("#252e40"))
        painter.setPen(QColor("#8492a9"))
        for i in range(self.count):
            x = round(width * i)
            if i in self.thumbs:
                painter.drawImage(QRect(x, 19, round(width * (i+1))-x-1, 54), self.thumbs[i])
            if i % 2 == 0:
                digits = 7 if length < 14000 else 5
                painter.drawText(x + 3, 14, clock(round(length * i / self.count))[:digits])
        for step in self.session.steps:
            if step.event_ms is not None:
                mark = round(step.event_ms / length * (self.width() - 1))
                painter.fillRect(mark, 68, 3, 10, QColor("#48d5c8"))
        x = round(times[self.value()] / length * (self.width() - 1))
        painter.fillRect(x - 1, 0, 3, self.height(), QColor("#ff684d"))
        painter.fillRect(x - 5, 0, 11, 8, QColor("#ff684d"))
        painter.end()


class Timeline(QWidget):
    preview = Signal(QPixmap)
    error = Signal(str)
    applied = Signal(bool)
    reset = Signal()

    def __init__(self, directory: Path, session: Session):
        super().__init__()
        self.directory = directory
        self.session = session
        self.reader = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="SnapStep-Frames")
        self.step = None
        self.image = None
        self.pending = None
        self.request = None
        self.thumb = 0
        self.strip = FilmStrip(session)
        self.strip.valueChanged.connect(self._seek)
        self.strip.clicked.connect(self._seek)
        self.position = QLabel()
        self.position.setStyleSheet("font-family:Consolas;font-size:13px;")
        self.play_timer = QTimer(self)
        self.play_timer.setSingleShot(True)
        self.play_timer.timeout.connect(lambda: self._advance(1))
        self.playing = False
        self.play = QPushButton(tr("播放"))
        self.play.clicked.connect(self._play)
        self.apply = QPushButton(tr("用这帧替换截图"))
        self.apply.setProperty("primary", True)
        self.apply.clicked.connect(lambda: self.applied.emit(False))
        self.insert = QPushButton(tr("添加为新步骤"))
        self.insert.clicked.connect(lambda: self.applied.emit(True))
        restore = QPushButton(tr("返回当前截图"))
        restore.clicked.connect(self.reset.emit)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 6, 16, 4)
        row = QHBoxLayout()
        row.addWidget(self.play)
        for label, delta in ((tr("上一帧"), -1), (tr("下一帧"), 1)):
            button = QPushButton(label)
            button.clicked.connect(lambda _, n=delta: self._advance(n))
            row.addWidget(button)
        row.addWidget(self.position)
        row.addStretch()
        row.addWidget(restore)
        row.addWidget(self.insert)
        row.addWidget(self.apply)
        box.addLayout(row)
        box.addWidget(self.strip)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.select(None)
        self.timer.start(16)

    def close_reader(self):
        self.timer.stop()
        self.play_timer.stop()
        self.pool.shutdown(wait=True, cancel_futures=True)
        if self.reader:
            self.reader.close()
            self.reader = None

    def select(self, step):
        self._stop()
        self.step = step
        self.image = self.request = None
        stamp = (step.frame_ms if step.frame_ms is not None else step.event_ms) if step else 0
        self.strip.blockSignals(True)
        self.strip.setValue(bisect_left(self.session.frame_times, stamp or 0))
        self.strip.blockSignals(False)
        self._update()
        self.strip.update()

    @property
    def stamp(self):
        return self.session.frame_times[self.strip.value()]

    def _update(self):
        self.position.setText(f"{clock(self.stamp)} / {clock(self.session.frame_times[-1])}")
        self.apply.setEnabled(self.image is not None and self.step is not None)
        self.insert.setEnabled(self.image is not None)

    def _advance(self, n):
        self.strip.setValue(self.strip.value() + n)

    def _play(self):
        if self.playing:
            self._stop()
            return
        self.playing = True
        self.play.setText(tr("暂停"))
        if self.strip.value() >= self.strip.maximum():
            self.strip.setValue(0)
        self._seek()

    def _stop(self):
        self.playing = False
        self.play_timer.stop()
        self.play.setText(tr("播放"))

    def _seek(self):
        self.image = None
        self.requested_at = monotonic()
        self.request = (self.stamp, self.step)
        self._update()
        self.timer.start(16)

    def _decode(self, stamp, step, thumbnail):
        if self.reader is None:
            self.reader = VideoReader(self.directory, self.session)
        image = self.reader.read(stamp, step or Step())
        if thumbnail:
            image = image.resize((160, 90))
        return image

    def _poll(self):
        if self.pending:
            task, request, thumb = self.pending
            if not task.done():
                return
            self.pending = None
            try:
                image = task.result()
                pix = QImage(image.tobytes(), image.width, image.height, image.width * 3,
                             QImage.Format_RGB888).copy()
                if thumb is not None:
                    self.strip.thumbs[thumb] = pix
                    self.strip.update()
                elif request is self.request:
                    self.request = None
                    self.image = image
                    self.preview.emit(QPixmap.fromImage(pix))
                    self._update()
                    if self.playing:
                        i = self.strip.value()
                        if i < self.strip.maximum():
                            elapsed = round((monotonic() - self.requested_at) * 1000)
                            delay = self.session.frame_times[i + 1] - self.stamp
                            self.play_timer.start(max(1, delay - elapsed))
                        else:
                            self._stop()
            except Exception as exc:
                self._stop()
                self.error.emit(tr('读取录屏失败，仍可编辑已保存的截图。{error}', error=exc))
                self.timer.stop()
                return
        if self.request:
            task = self.pool.submit(self._decode, *self.request, False)
            self.pending = (task, self.request, None)
        elif self.thumb < self.strip.count:
            times = self.session.frame_times
            target = times[-1] * (self.thumb + 0.5) / self.strip.count
            task = self.pool.submit(self._decode, times[bisect_left(times, target)], None, True)
            self.pending = (task, None, self.thumb)
            self.thumb += 1
        else:
            self.timer.stop()
