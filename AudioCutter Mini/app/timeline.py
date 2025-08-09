from __future__ import annotations

from dataclasses import dataclass
import math
from typing import List, Tuple, Optional

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover
    np = None  # type: ignore
from PySide6 import QtCore, QtGui, QtWidgets


@dataclass
class WaveformData:
    # Downsampled min/max pairs per pixel column for fast drawing
    # Shape: (num_columns, 2) where [:,0]=min, [:,1]=max in [-1,1]
    min_max: np.ndarray
    duration_s: float
    samples_per_column_s: float


class TimelineWidget(QtWidgets.QWidget):
    playheadMoved = QtCore.Signal(float)  # seconds
    selectionChanged = QtCore.Signal(float, float)  # start_s, end_s (may be same)
    requestCutSelection = QtCore.Signal(float, float)  # start_s, end_s
    scrollChanged = QtCore.Signal(float, float, float)  # scroll_s, view_s, total_s

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self._wave: Optional[WaveformData] = None
        self._keep_segments: List[Tuple[float, float]] = []
        self._zoom_px_per_s: float = 100.0
        self._scroll_s: float = 0.0
        self._playhead_s: float = 0.0
        self._sel_anchor_s: Optional[float] = None
        self._sel_start_s: Optional[float] = None
        self._sel_end_s: Optional[float] = None

        self._bg_cut = QtGui.QColor(30, 30, 30)
        self._bg_keep = QtGui.QColor(50, 80, 50)
        self._wave_color = QtGui.QColor(200, 220, 255)
        self._grid_color = QtGui.QColor(80, 80, 90)
        self._playhead_color = QtGui.QColor(255, 50, 50)
        self._selection_color = QtGui.QColor(255, 255, 255, 40)

        self._wheel_zoom_sensitivity = 1.15
        self.setCursor(QtCore.Qt.CrossCursor)

    def minimumSizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(400, 140)

    # Public API
    def set_waveform(self, wave: WaveformData) -> None:
        self._wave = wave
        self._scroll_s = 0.0
        self._playhead_s = 0.0
        self._sel_anchor_s = None
        self._sel_start_s = None
        self._sel_end_s = None
        self.update()

    def set_keep_segments(self, segments: List[Tuple[float, float]]) -> None:
        self._keep_segments = list(segments)
        self.update()

    def set_playhead(self, t_s: float) -> None:
        self._playhead_s = max(0.0, t_s)
        self.ensure_time_visible(self._playhead_s)
        self.update()

    def get_selection(self) -> Optional[Tuple[float, float]]:
        if self._sel_start_s is None or self._sel_end_s is None:
            return None
        a, b = self._sel_start_s, self._sel_end_s
        if abs(a - b) < 1e-6:
            return None
        return (min(a, b), max(a, b))

    def clear_selection(self) -> None:
        self._sel_anchor_s = None
        self._sel_start_s = None
        self._sel_end_s = None
        self.update()

    def ensure_time_visible(self, t_s: float) -> None:
        if self._zoom_px_per_s <= 0:
            return
        view_start = self._scroll_s
        view_end = self._scroll_s + (self.width() / self._zoom_px_per_s)
        margin = (view_end - view_start) * 0.1
        if t_s < view_start + margin:
            self._scroll_s = max(0.0, t_s - margin)
            self._emit_scroll()
        elif t_s > view_end - margin:
            self._scroll_s = max(0.0, t_s - (view_end - view_start) + margin)
            self._emit_scroll()

    # Events
    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        if self._wave is None:
            return
        # Zoom around cursor x
        degrees = event.angleDelta().y() / 8.0
        steps = degrees / 15.0
        factor = pow(self._wheel_zoom_sensitivity, steps)
        old_zoom = self._zoom_px_per_s
        mouse_x = event.position().x()
        focus_time = self.x_to_time(mouse_x)
        self._zoom_px_per_s = float(np.clip(self._zoom_px_per_s * factor, 20.0, 800.0))
        # Adjust scroll to keep focus_time at the same x
        if self._zoom_px_per_s > 0:
            self._scroll_s = max(0.0, focus_time - mouse_x / self._zoom_px_per_s)
            self._emit_scroll()
        self.update()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            t = self.x_to_time(event.position().x())
            # Move playhead on click
            self.set_playhead(t)
            self.playheadMoved.emit(t)
            self._sel_anchor_s = t
            self._sel_start_s = t
            self._sel_end_s = t
            self.selectionChanged.emit(self._sel_start_s, self._sel_end_s)
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._sel_anchor_s is not None:
            t = self.x_to_time(event.position().x())
            self._sel_end_s = t
            self.selectionChanged.emit(self._sel_start_s or 0.0, self._sel_end_s)
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            # finalize selection
            pass
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        key = event.key()
        mod = event.modifiers()
        if key == QtCore.Qt.Key_Space:
            # Delegate play/pause to parent
            self.parent().event(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, key, mod))
            return
        if key in (QtCore.Qt.Key_Delete, QtCore.Qt.Key_Backspace):
            sel = self.get_selection()
            if sel is not None:
                self.requestCutSelection.emit(sel[0], sel[1])
                self.clear_selection()
            return
        super().keyPressEvent(event)

    # Painting
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, False)
        rect = self.rect()
        painter.fillRect(rect, self._bg_cut)

        # Draw keep segments background
        for s, e in self._keep_segments:
            x1 = self.time_to_x(s)
            x2 = self.time_to_x(e)
            r = QtCore.QRectF(x1, rect.top(), x2 - x1, rect.height())
            painter.fillRect(r, self._bg_keep)

        # Grid every 1s
        if self._zoom_px_per_s > 0:
            start_s = max(0.0, self._scroll_s)
            end_s = start_s + rect.width() / self._zoom_px_per_s
            first_tick = int(math.floor(start_s))
            last_tick = int(math.ceil(end_s))
            pen = QtGui.QPen(self._grid_color)
            pen.setStyle(QtCore.Qt.DotLine)
            painter.setPen(pen)
            for t in range(first_tick, last_tick + 1):
                x = self.time_to_x(float(t))
                painter.drawLine(int(x), rect.top(), int(x), rect.bottom())

        # Waveform
        if self._wave is not None and self._zoom_px_per_s > 0:
            painter.setPen(QtGui.QPen(self._wave_color))
            center_y = rect.center().y()
            h = rect.height() * 0.8
            top = center_y - h / 2
            bottom = center_y + h / 2

            # Determine which columns to draw based on scroll and zoom
            sps = self._wave.samples_per_column_s
            # columns have fixed time width sps; map visible time range to column indices
            start_time = self._scroll_s
            end_time = start_time + rect.width() / self._zoom_px_per_s
            total_cols = self._wave.min_max.shape[0] if np is not None else len(self._wave.min_max)
            start_col = max(0, int((start_time / sps)))
            end_col = min(total_cols - 1, int(math.ceil(end_time / sps)))
            for col in range(start_col, end_col + 1):
                t0 = col * sps
                x = self.time_to_x(t0)
                vmin, vmax = (self._wave.min_max[col] if np is not None else self._wave.min_max[col])
                y1 = center_y - (vmax * (h / 2))
                y2 = center_y - (vmin * (h / 2))
                painter.drawLine(int(x), int(y1), int(x), int(y2))

        # Selection overlay
        if self._sel_start_s is not None and self._sel_end_s is not None:
            x1 = self.time_to_x(self._sel_start_s)
            x2 = self.time_to_x(self._sel_end_s)
            r = QtCore.QRectF(min(x1, x2), rect.top(), abs(x2 - x1), rect.height())
            painter.fillRect(r, self._selection_color)

        # Playhead
        x = self.time_to_x(self._playhead_s)
        painter.setPen(QtGui.QPen(self._playhead_color, 2))
        painter.drawLine(int(x), rect.top(), int(x), rect.bottom())

    # Helpers
    def time_to_x(self, t_s: float) -> float:
        return (t_s - self._scroll_s) * self._zoom_px_per_s

    def x_to_time(self, x: float) -> float:
        if self._zoom_px_per_s <= 0:
            return 0.0
        return max(0.0, self._scroll_s + (x / self._zoom_px_per_s))

    def get_total_seconds(self) -> float:
        return float(self._wave.duration_s) if self._wave is not None else 0.0

    def get_view_seconds(self) -> float:
        return (self.width() / self._zoom_px_per_s) if self._zoom_px_per_s > 0 else 0.0

    def set_scroll_seconds(self, s: float) -> None:
        total = self.get_total_seconds()
        view = self.get_view_seconds()
        max_scroll = max(0.0, total - view)
        s2 = max(0.0, min(float(s), max_scroll))
        if abs(s2 - self._scroll_s) > 1e-6:
            self._scroll_s = s2
            self._emit_scroll()
            self.update()

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:  # type: ignore[override]
        self._emit_scroll()
        return super().resizeEvent(event)

    def _emit_scroll(self) -> None:
        self.scrollChanged.emit(self._scroll_s, self.get_view_seconds(), self.get_total_seconds())


def build_waveform(audio_f32, sample_rate_hz: int, pixels_per_second: float = 100.0) -> WaveformData:
    length = None
    if np is not None and hasattr(audio_f32, "shape"):
        try:
            length = int(audio_f32.shape[0])
        except Exception:
            length = None
    if length is None:
        try:
            length = len(audio_f32)
        except Exception:
            length = 0
    duration = float(length) / float(sample_rate_hz) if sample_rate_hz > 0 else 0.0
    if np is None:
        import math
        from .np_compat import downsample_min_max
        if sample_rate_hz <= 0 or not audio_f32:
            return WaveformData(min_max=[(0.0, 0.0)], duration_s=0.0, samples_per_column_s=1.0)
        samples_per_column = max(1, int(sample_rate_hz / pixels_per_second))
        mm = downsample_min_max(audio_f32, samples_per_column)
        return WaveformData(min_max=mm, duration_s=float(len(audio_f32)) / float(sample_rate_hz), samples_per_column_s=float(samples_per_column) / float(sample_rate_hz))
    else:
        if duration <= 0.0:
            return WaveformData(min_max=np.zeros((1, 2), dtype=np.float32), duration_s=0.0, samples_per_column_s=1.0)
        samples_per_column = max(1, int(sample_rate_hz / pixels_per_second))
        total_columns = int(np.ceil(audio_f32.shape[0] / samples_per_column))
        pad = total_columns * samples_per_column - audio_f32.shape[0]
        if pad > 0:
            audio = np.pad(audio_f32, (0, pad), mode='constant')
        else:
            audio = audio_f32
        frames = audio.reshape(total_columns, samples_per_column)
        vmin = frames.min(axis=1)
        vmax = frames.max(axis=1)
        min_max = np.stack([vmin, vmax], axis=1).astype(np.float32)
        return WaveformData(min_max=min_max, duration_s=duration, samples_per_column_s=float(samples_per_column) / float(sample_rate_hz))


