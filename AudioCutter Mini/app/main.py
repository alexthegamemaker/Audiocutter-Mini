from __future__ import annotations

import os
import sys
from typing import List, Tuple

try:
    import numpy as np  # type: ignore
except Exception:
    np = None  # type: ignore
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from app.analysis import AnalysisParams, detect_keep_segments
from app.ffmpeg_utils import (
    extract_mono_wav,
    int16_to_float32,
    read_wav_mono_int16,
    export_video_with_cuts,
)
from app.timeline import TimelineWidget, build_waveform
from app.media_panel import MediaPanel
from app.theme import apply_dark_theme
from app.analysis import merge_intervals as merge_like
from app.start_screen import StartScreen
from app.project_store import save_project


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AudioCutter Mini")
        self.setMinimumSize(960, 640)

        self.input_video_path: str | None = None
        self.input_video_paths: List[str] = []
        self.keep_segments: List[Tuple[float, float]] = []

        self._init_start()

    def _init_start(self) -> None:
        self.start = StartScreen()
        self.start.openProject.connect(self._open_project)
        self.start.exportProject.connect(self._export_project_from_start)
        self.setCentralWidget(self.start)

    def _init_ui(self) -> None:
        central = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(central)

        # Toolbar
        toolbar = QtWidgets.QToolBar()
        act_import = toolbar.addAction("Import…")
        act_import.triggered.connect(self.on_add_files)
        act_analyze = toolbar.addAction("Analyze")
        act_analyze.triggered.connect(self.on_analyze)
        act_export = toolbar.addAction("Export…")
        act_export.triggered.connect(self.on_export)
        layout.addWidget(toolbar)

        # Main split view
        hsplit = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        # Left: media panel
        self.media_panel = MediaPanel()
        self.media_panel.fileSelected.connect(self._on_media_selected)
        self.media_panel.filesAdded.connect(self._on_files_added)
        hsplit.addWidget(self.media_panel)

        # Center: preview + timeline
        center = QtWidgets.QWidget()
        center_layout = QtWidgets.QVBoxLayout(center)

        # Parameters
        params_group = QtWidgets.QGroupBox("Detection Parameters")
        form = QtWidgets.QFormLayout(params_group)

        self.window_ms = QtWidgets.QSpinBox()
        self.window_ms.setRange(10, 1000)
        self.window_ms.setValue(50)
        self.window_ms.setSuffix(" ms")

        # Threshold mode
        self.mode_combo = QtWidgets.QComboBox()
        self.mode_combo.addItems(["Percentile", "dBFS"])
        self.mode_combo.currentIndexChanged.connect(self.on_mode_changed)

        self.percentile = QtWidgets.QDoubleSpinBox()
        self.percentile.setRange(1.0, 99.0)
        self.percentile.setDecimals(1)
        self.percentile.setSingleStep(1.0)
        self.percentile.setValue(30.0)
        self.percentile.setSuffix(" %")

        self.dbfs = QtWidgets.QDoubleSpinBox()
        self.dbfs.setRange(-120.0, 0.0)
        self.dbfs.setDecimals(1)
        self.dbfs.setSingleStep(1.0)
        self.dbfs.setValue(-35.0)
        self.dbfs.setSuffix(" dB")

        self.min_keep_ms = QtWidgets.QSpinBox()
        self.min_keep_ms.setRange(0, 10000)
        self.min_keep_ms.setValue(200)
        self.min_keep_ms.setSuffix(" ms")

        self.min_cut_ms = QtWidgets.QSpinBox()
        self.min_cut_ms.setRange(0, 10000)
        self.min_cut_ms.setValue(150)
        self.min_cut_ms.setSuffix(" ms")

        self.padding_ms = QtWidgets.QSpinBox()
        self.padding_ms.setRange(0, 2000)
        self.padding_ms.setValue(50)
        self.padding_ms.setSuffix(" ms")

        form.addRow("Window size:", self.window_ms)
        form.addRow("Threshold mode:", self.mode_combo)
        form.addRow("Threshold percentile:", self.percentile)
        form.addRow("Threshold dBFS:", self.dbfs)
        form.addRow("Min keep length:", self.min_keep_ms)
        form.addRow("Join across gaps <:", self.min_cut_ms)
        form.addRow("Padding around keeps:", self.padding_ms)
        layout.addWidget(params_group)

        # Video preview + timeline
        preview_group = QtWidgets.QGroupBox("Preview")
        preview_layout = QtWidgets.QVBoxLayout(preview_group)
        self.video_widget = QVideoWidget()
        preview_layout.addWidget(self.video_widget, 3)
        self.timeline = TimelineWidget()
        self.timeline.requestCutSelection.connect(self.on_cut_selection)
        self.timeline.playheadMoved.connect(self._on_timeline_seek)
        self.timeline.scrollChanged.connect(self._on_timeline_scroll)
        preview_layout.addWidget(self.timeline, 1)
        center_layout.addWidget(preview_group, 4)

        # Actions
        action_row = QtWidgets.QHBoxLayout()
        self.analyze_btn = QtWidgets.QPushButton("Analyze")
        self.analyze_btn.clicked.connect(self.on_analyze)
        self.analyze_btn.setEnabled(False)
        self.play_btn = QtWidgets.QPushButton("Play/Pause")
        self.play_btn.clicked.connect(self.on_toggle_play)
        self.preview_toggle = QtWidgets.QCheckBox("Preview cuts")
        self.preview_toggle.setChecked(False)
        self.export_btn = QtWidgets.QPushButton("Export…")
        self.export_btn.clicked.connect(self.on_export)
        self.export_btn.setEnabled(False)
        action_row.addStretch(1)
        action_row.addWidget(self.preview_toggle)
        action_row.addWidget(self.play_btn)
        action_row.addWidget(self.analyze_btn)
        action_row.addWidget(self.export_btn)
        center_layout.addLayout(action_row)

        hsplit.addWidget(center)

        # Right: details
        details = QtWidgets.QGroupBox("Details")
        details_layout = QtWidgets.QVBoxLayout(details)
        details_layout.addWidget(QtWidgets.QLabel("Detection Parameters"))
        details_layout.addWidget(params_group)
        hsplit.addWidget(details)
        hsplit.setStretchFactor(0, 1)
        hsplit.setStretchFactor(1, 3)
        hsplit.setStretchFactor(2, 1)
        layout.addWidget(hsplit, 1)

        # Results
        self.results = QtWidgets.QPlainTextEdit()
        self.results.setReadOnly(True)
        layout.addWidget(self.results, 0)

        # Horizontal scroll bar for long timelines
        self.hscroll = QtWidgets.QScrollBar(QtCore.Qt.Horizontal)
        self.hscroll.valueChanged.connect(self._on_scrollbar_changed)
        layout.addWidget(self.hscroll)

        # Shortcuts help
        shortcuts_row = QtWidgets.QHBoxLayout()
        shortcuts_btn = QtWidgets.QPushButton("Shortcuts…")
        shortcuts_btn.clicked.connect(self._show_shortcuts)
        shortcuts_row.addStretch(1)
        shortcuts_row.addWidget(shortcuts_btn)
        layout.addLayout(shortcuts_row)

        self.setCentralWidget(central)
        self.statusBar().showMessage("Select a video to begin")
        # Initialize threshold controls state
        self.on_mode_changed()

        # Autosave timer
        self._autosave_timer = QtCore.QTimer(self)
        self._autosave_timer.setInterval(60_000)
        self._autosave_timer.timeout.connect(self._autosave)
        self._autosave_timer.start()

    def _init_player(self) -> None:
        self.player = QMediaPlayer(self)
        self.audio_out = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_out)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self._on_player_position)
        self._ignore_position = False

    def _open_project(self, proj: dict) -> None:
        # Create editor UI if not already
        self.project = proj
        if not hasattr(self, "video_widget"):
            self._init_ui()
            self._init_player()
        # Load state
        self.input_video_paths = proj.get("video_paths", [])
        self.input_video_path = proj.get("current_video") or (self.input_video_paths[0] if self.input_video_paths else None)
        if self.input_video_path:
            self.player.setSource(QtCore.QUrl.fromLocalFile(self.input_video_path))
        self.media_panel.add_files(self.input_video_paths)
        self.keep_segments = [tuple(seg) for seg in proj.get("keep_segments", [])]
        p = proj.get("params", {})
        self.window_ms.setValue(int(p.get("window_ms", 50)))
        mode = (p.get("threshold_mode") or "percentile").lower()
        self.mode_combo.setCurrentIndex(0 if mode == "percentile" else 1)
        self.percentile.setValue(float(p.get("threshold_percentile", 30.0)))
        self.dbfs.setValue(float(p.get("threshold_dbfs", -35.0)))
        self.min_keep_ms.setValue(int(p.get("min_keep_ms", 200)))
        self.min_cut_ms.setValue(int(p.get("min_cut_ms", 150)))
        self.padding_ms.setValue(int(p.get("padding_ms", 50)))
        self.statusBar().showMessage(f"Opened project: {proj.get('name','Untitled')}")

    def _export_project_from_start(self, proj: dict) -> None:
        # Shortcut: open then immediately export via normal flow
        self._open_project(proj)
        self.on_export()

    def _autosave(self) -> None:
        if not hasattr(self, "project"):
            return
        data = dict(self.project)
        data["video_paths"] = list(self.input_video_paths)
        data["current_video"] = self.input_video_path or ""
        data["keep_segments"] = [[float(s), float(e)] for s, e in self.keep_segments]
        data["params"] = {
            "window_ms": int(self.window_ms.value()),
            "threshold_mode": ("percentile" if self.mode_combo.currentIndex() == 0 else "dbfs"),
            "threshold_percentile": float(self.percentile.value()),
            "threshold_dbfs": float(self.dbfs.value()),
            "min_keep_ms": int(self.min_keep_ms.value()),
            "min_cut_ms": int(self.min_cut_ms.value()),
            "padding_ms": int(self.padding_ms.value()),
        }
        try:
            save_project(self.project["id"], data)
            self.statusBar().showMessage("Autosaved", 2000)
            self.project = data
        except Exception:
            pass

    # Media panel callbacks
    def _on_media_selected(self, path: str) -> None:
        self.input_video_path = path
        self.player.setSource(QtCore.QUrl.fromLocalFile(path))
        self.analyze_btn.setEnabled(True)
        self.export_btn.setEnabled(False)
        self.keep_segments = []
        self.results.setPlainText("")
        # Build waveform immediately for visual context
        try:
            wav_path, sr, tmpdir = extract_mono_wav(path, 16000)
            audio_i16 = read_wav_mono_int16(wav_path)
            audio_f32 = int16_to_float32(audio_i16)
            wave = build_waveform(audio_f32, sr, pixels_per_second=100.0)
            self.timeline.set_waveform(wave)
        except Exception:
            pass

    def _on_files_added(self, paths: List[str]) -> None:
        if paths and not self.input_video_path:
            self._on_media_selected(paths[0])

    def on_browse(self) -> None:
        dlg = QtWidgets.QFileDialog(self)
        dlg.setFileMode(QtWidgets.QFileDialog.ExistingFile)
        dlg.setNameFilter("Video Files (*.mp4 *.mov *.mkv *.avi *.m4v);;All Files (*.*)")
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            path = dlg.selectedFiles()[0]
            self.input_video_path = path
            self.input_video_paths = [path]
            self.file_label.setText(path)
            self._refresh_file_list()
            self.analyze_btn.setEnabled(True)
            # Load into player
            self.player.setSource(QtCore.QUrl.fromLocalFile(path))
            self.export_btn.setEnabled(False)
            self.keep_segments = []
            self.results.setPlainText("")
            self.statusBar().showMessage("Ready to analyze")

    def on_add_files(self) -> None:
        dlg = QtWidgets.QFileDialog(self)
        dlg.setFileMode(QtWidgets.QFileDialog.ExistingFiles)
        dlg.setNameFilter("Video Files (*.mp4 *.mov *.mkv *.avi *.m4v);;All Files (*.*)")
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            paths = dlg.selectedFiles()
            if paths:
                self.input_video_paths = list(dict.fromkeys(self.input_video_paths + paths))
                if not self.input_video_path:
                    self.input_video_path = self.input_video_paths[0]
                self.file_label.setText(f"{len(self.input_video_paths)} files selected")
                self._refresh_file_list()
                self.analyze_btn.setEnabled(True)
                self.export_btn.setEnabled(False)
                self.keep_segments = []
                self.results.setPlainText("")
                self.statusBar().showMessage("Ready to analyze selected file")

    def _refresh_file_list(self) -> None:
        self.file_list.clear()
        for p in self.input_video_paths:
            self.file_list.addItem(p)
        # Select current
        for i in range(self.file_list.count()):
            if self.file_list.item(i).text() == (self.input_video_path or ""):
                self.file_list.setCurrentRow(i)
                break

    def on_list_selection(self) -> None:
        items = self.file_list.selectedItems()
        if items:
            self.input_video_path = items[0].text()
            self.file_label.setText(self.input_video_path)
            self.player.setSource(QtCore.QUrl.fromLocalFile(self.input_video_path))
            self.keep_segments = []
            self.results.setPlainText("")
            self.export_btn.setEnabled(False)

    def _gather_params(self) -> AnalysisParams:
        mode = "percentile" if self.mode_combo.currentIndex() == 0 else "dbfs"
        return AnalysisParams(
            window_ms=int(self.window_ms.value()),
            threshold_mode=mode,
            threshold_percentile=float(self.percentile.value()),
            threshold_dbfs=float(self.dbfs.value()),
            min_keep_ms=int(self.min_keep_ms.value()),
            min_cut_ms=int(self.min_cut_ms.value()),
            padding_ms=int(self.padding_ms.value()),
        )

    def on_mode_changed(self) -> None:
        is_percentile = self.mode_combo.currentIndex() == 0
        self.percentile.setEnabled(is_percentile)
        self.dbfs.setEnabled(not is_percentile)

    def on_analyze(self) -> None:
        if not self.input_video_path:
            return
        self.results.setPlainText("Extracting audio and analyzing…")
        QtWidgets.QApplication.processEvents()

        try:
            wav_path, sr, tmpdir = extract_mono_wav(self.input_video_path, 16000)
        except Exception as e:
            self.results.setPlainText(f"Error extracting audio: {e}")
            return

        try:
            audio_i16 = read_wav_mono_int16(wav_path)
            audio_f32 = int16_to_float32(audio_i16)
            params = self._gather_params()
            segments = detect_keep_segments(audio_f32, sr, params)
            self.keep_segments = segments
            self._render_segments(segments)
            # Build waveform for timeline
            wave = build_waveform(audio_f32, sr, pixels_per_second=100.0)
            self.timeline.set_waveform(wave)
            self.timeline.set_keep_segments(segments)
            self.export_btn.setEnabled(len(segments) > 0)
            self.statusBar().showMessage(f"Analysis complete: {len(segments)} keep segments")
        except Exception as e:
            self.results.setPlainText(f"Error analyzing audio: {e}")
        finally:
            try:
                tmpdir.cleanup()
            except Exception:
                pass

    def _render_segments(self, segments: List[Tuple[float, float]]) -> None:
        if not segments:
            self.results.setPlainText("No segments detected. Entire video will be kept on export.")
            return
        lines = ["Detected keep segments (seconds):"]
        for idx, (s, e) in enumerate(segments):
            lines.append(f"{idx+1:02d}. {s:.2f} → {e:.2f}  (len {(e - s):.2f}s)")
        self.results.setPlainText("\n".join(lines))

    def on_cut_selection(self, start_s: float, end_s: float) -> None:
        # Remove [start_s, end_s] from keep_segments
        new_segments: List[Tuple[float, float]] = []
        for s, e in self.keep_segments:
            if end_s <= s or start_s >= e:
                new_segments.append((s, e))
            else:
                if s < start_s:
                    new_segments.append((s, max(s, start_s)))
                if end_s < e:
                    new_segments.append((min(end_s, e), e))
        self.keep_segments = merge_like(new_segments)
        self.timeline.set_keep_segments(self.keep_segments)
        self._render_segments(self.keep_segments)

    def on_toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            # If preview cuts is enabled, ensure we start inside a keep segment
            if self.preview_toggle.isChecked() and self.keep_segments:
                pos_s = self.player.position() / 1000.0
                idx = self._find_segment_index(pos_s)
                if idx is None:
                    # Jump to first segment start
                    self._seek_seconds(self.keep_segments[0][0])
            self.player.play()

    def _on_player_position(self, pos_ms: int) -> None:
        pos_s = float(pos_ms) / 1000.0
        self.timeline.set_playhead(pos_s)
        if self._ignore_position:
            return
        if not self.preview_toggle.isChecked() or not self.keep_segments:
            return
        # Enforce playing only keep segments by skipping cuts
        idx = self._find_segment_index(pos_s)
        if idx is None:
            # Between segments or before first — jump to next start, or pause if after last
            for start, end in self.keep_segments:
                if pos_s < start - 0.01:
                    self._seek_seconds(start)
                    return
            # After last segment
            self.player.pause()
            return
        # If nearing the end of this segment, jump to the next
        start, end = self.keep_segments[idx]
        if pos_s >= end - 0.02:  # 20ms guard
            next_idx = idx + 1
            if next_idx < len(self.keep_segments):
                self._seek_seconds(self.keep_segments[next_idx][0])
            else:
                self.player.pause()
            return

    def _seek_seconds(self, t_s: float) -> None:
        self._ignore_position = True
        self.player.setPosition(int(max(0.0, t_s) * 1000.0))
        QtCore.QTimer.singleShot(150, self._clear_ignore_position)

    def _clear_ignore_position(self) -> None:
        self._ignore_position = False

    def _find_segment_index(self, t_s: float) -> int | None:
        for i, (s, e) in enumerate(self.keep_segments):
            if s - 1e-3 <= t_s <= e + 1e-3:
                return i
        return None

    def _on_timeline_scroll(self, scroll_s: float, view_s: float, total_s: float) -> None:
        # Map seconds to scrollbar range
        max_scroll = max(0.0, total_s - view_s)
        if max_scroll <= 0.0:
            self.hscroll.setEnabled(False)
            self.hscroll.setRange(0, 0)
            return
        self.hscroll.setEnabled(True)
        self.hscroll.setRange(0, 10000)
        value = int((scroll_s / max_scroll) * 10000.0)
        if self.hscroll.value() != value:
            self.hscroll.blockSignals(True)
            self.hscroll.setValue(value)
            self.hscroll.blockSignals(False)

    def _on_scrollbar_changed(self, value: int) -> None:
        total = self.timeline.get_total_seconds()
        view = self.timeline.get_view_seconds()
        max_scroll = max(0.0, total - view)
        if max_scroll <= 0.0:
            return
        s = (value / 10000.0) * max_scroll
        self.timeline.set_scroll_seconds(s)

    def _show_shortcuts(self) -> None:
        lines = [
            "Global:",
            "  Space: Play/Pause",
            "Timeline:",
            "  Mouse wheel: Zoom in/out",
            "  Drag: Select range",
            "  Delete/Backspace: Cut selection",
            "  Preview cuts checkbox: Toggle skipping quiet parts during playback",
            "Editor:",
            "  Ctrl+Z / Ctrl+Y: Undo / Redo (planned)",
        ]
        QtWidgets.QMessageBox.information(self, "Shortcuts", "\n".join(lines))

    def _on_timeline_seek(self, t_s: float) -> None:
        self._seek_seconds(t_s)

    def on_export(self) -> None:
        if not self.input_video_path:
            return
        suggested = os.path.splitext(os.path.basename(self.input_video_path))[0] + "_cut.mp4"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export Video", suggested, "MP4 Video (*.mp4)")
        if not path:
            return
        self.statusBar().showMessage("Exporting with ffmpeg… This may take a while…")
        self.export_btn.setEnabled(False)
        QtWidgets.QApplication.processEvents()
        try:
            export_video_with_cuts(self.input_video_path, path, self.keep_segments, reencode=True)
            self.statusBar().showMessage(f"Export finished: {path}")
        except Exception as e:
            self.statusBar().showMessage("Export failed")
            QtWidgets.QMessageBox.critical(self, "Export failed", str(e))
        finally:
            self.export_btn.setEnabled(True)


def main() -> None:
    app = QtWidgets.QApplication(sys.argv)
    apply_dark_theme(app)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()


