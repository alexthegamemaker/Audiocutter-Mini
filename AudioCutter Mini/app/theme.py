from __future__ import annotations

from PySide6 import QtWidgets


def apply_dark_theme(app: QtWidgets.QApplication) -> None:
    qss = """
    * { font-family: 'Segoe UI', sans-serif; }
    QWidget { background: #151515; color: #E0E0E0; }
    QGroupBox { border: 1px solid #2a2a2a; margin-top: 12px; }
    QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
    QPushButton { background: #2b2b2b; border: 1px solid #3a3a3a; padding: 6px 10px; }
    QPushButton:hover { background: #323232; }
    QPushButton:pressed { background: #3a3a3a; }
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QListWidget {
        background: #1e1e1e; border: 1px solid #333; }
    QSlider::groove:horizontal { height: 6px; background: #222; }
    QSlider::handle:horizontal { background: #555; width: 12px; margin: -4px 0; }
    QMenu { background: #202020; border: 1px solid #333; }
    QMenu::item:selected { background: #2f2f2f; }
    """
    app.setStyleSheet(qss)


