from __future__ import annotations

from typing import List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from .project_store import list_projects, create_project, delete_project, rename_project, ensure_project_thumbnail, compute_project_stats


class ProjectCard(QtWidgets.QFrame):
    openRequested = QtCore.Signal(str)  # project_id
    renameRequested = QtCore.Signal(str)
    deleteRequested = QtCore.Signal(str)
    exportRequested = QtCore.Signal(str)

    def __init__(self, project: dict, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.project = project
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setObjectName("ProjectCard")
        self.setFixedWidth(260)
        self.setFixedHeight(220)
        card = QtWidgets.QFrame()
        card.setObjectName("Card")
        card.setFrameShape(QtWidgets.QFrame.StyledPanel)
        card.setStyleSheet("#Card{border:1px solid #2a2a2a;border-radius:8px;background:#1a1a1a}")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4,4,4,4)
        layout.addWidget(card)
        v = QtWidgets.QVBoxLayout(card)

        # Thumbnail area
        tn_path = ensure_project_thumbnail(project)
        pix = QtGui.QPixmap(tn_path) if tn_path else QtGui.QPixmap()
        if pix.isNull():
            pix = QtGui.QPixmap(240, 120)
            pix.fill(QtGui.QColor(32,32,32))
        self.thumb = QtWidgets.QLabel()
        self.thumb.setPixmap(pix.scaled(240, 120, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
        self.thumb.setAlignment(QtCore.Qt.AlignCenter)
        v.addWidget(self.thumb)

        title_row = QtWidgets.QHBoxLayout()
        self.title = QtWidgets.QLabel(project.get("name") or "Untitled")
        self.menu_btn = QtWidgets.QToolButton()
        self.menu_btn.setText("⋮")
        self.menu_btn.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        menu = QtWidgets.QMenu(self)
        act_rename = menu.addAction("Rename")
        act_export = menu.addAction("Export")
        menu.addSeparator()
        act_delete = menu.addAction("Delete")
        self.menu_btn.setMenu(menu)
        act_rename.triggered.connect(lambda: self.renameRequested.emit(project["id"]))
        act_delete.triggered.connect(lambda: self.deleteRequested.emit(project["id"]))
        act_export.triggered.connect(lambda: self.exportRequested.emit(project["id"]))
        title_row.addWidget(self.title)
        title_row.addStretch(1)
        title_row.addWidget(self.menu_btn)
        v.addLayout(title_row)
        open_btn = QtWidgets.QPushButton("Open")
        open_btn.clicked.connect(lambda: self.openRequested.emit(project["id"]))
        v.addWidget(open_btn)


class StartScreen(QtWidgets.QWidget):
    openProject = QtCore.Signal(dict)  # project dict
    exportProject = QtCore.Signal(dict)

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        # Hero create bar
        hero = QtWidgets.QFrame()
        hero.setStyleSheet("QFrame{background:#0c6ea8;border-radius:12px}")
        hero_l = QtWidgets.QHBoxLayout(hero)
        hero_title = QtWidgets.QLabel("Create project")
        hero_title.setStyleSheet("QLabel{font-size:20px;font-weight:600;color:white}")
        hero_btn = QtWidgets.QPushButton("+")
        hero_btn.setFixedSize(36,36)
        hero_btn.setStyleSheet("QPushButton{background:white;color:#0c6ea8;border-radius:18px;font-size:20px;font-weight:700}")
        hero_btn.clicked.connect(self._new_project)
        hero_l.addWidget(hero_title)
        hero_l.addStretch(1)
        hero_l.addWidget(hero_btn)
        layout.addWidget(hero)

        # Projects header with sort & drag-and-drop
        ph = QtWidgets.QHBoxLayout()
        ph.addWidget(QtWidgets.QLabel("Projects"))
        ph.addStretch(1)
        self.sort_combo = QtWidgets.QComboBox()
        self.sort_combo.addItems(["Recent", "Name", "Size", "Duration"])
        self.sort_combo.currentIndexChanged.connect(self.refresh)
        ph.addWidget(QtWidgets.QLabel("Sort:"))
        ph.addWidget(self.sort_combo)
        layout.addLayout(ph)

        # Grid of cards in a scroll area
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        container = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(container)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)

        # Enable drag-and-drop import
        self.setAcceptDrops(True)
        self._dropped_files: list[str] = []
        self.refresh()

    def refresh(self) -> None:
        # Clear grid
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        projs = list_projects()
        # Derive sort key
        mode = self.sort_combo.currentText() if hasattr(self, 'sort_combo') else 'Recent'
        if mode == "Name":
            projs.sort(key=lambda p: (p.get("name") or "").lower())
        elif mode == "Size":
            projs.sort(key=lambda p: int(p.get("total_size_bytes") or 0), reverse=True)
        elif mode == "Duration":
            projs.sort(key=lambda p: float(p.get("duration_seconds") or 0.0), reverse=True)
        else:
            projs.sort(key=lambda p: int(p.get("updated_at") or 0), reverse=True)
        cols = 3
        for idx, p in enumerate(projs):
            card = ProjectCard(p)
            card.openRequested.connect(self._open)
            card.renameRequested.connect(self._rename)
            card.deleteRequested.connect(self._delete)
            card.exportRequested.connect(self._export)
            r, c = divmod(idx, cols)
            self.grid.addWidget(card, r, c)

    def _new_project(self) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "New Project", "Name:")
        if not ok:
            return
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Add media", "", "Video Files (*.mp4 *.mov *.mkv *.avi *.m4v);;All Files (*.*)")
        proj = create_project(name, paths)
        self.refresh()
        self.openProject.emit(proj)

    def _open(self, pid: str) -> None:
        from .project_store import load_project
        proj = load_project(pid)
        self.openProject.emit(proj)

    def _rename(self, pid: str) -> None:
        name, ok = QtWidgets.QInputDialog.getText(self, "Rename Project", "New name:")
        if ok and name:
            rename_project(pid, name)
            self.refresh()

    def _delete(self, pid: str) -> None:
        if QtWidgets.QMessageBox.question(self, "Delete", "Delete this project?") == QtWidgets.QMessageBox.Yes:
            delete_project(pid)
            self.refresh()

    def _export(self, pid: str) -> None:
        from .project_store import load_project
        self.exportProject.emit(load_project(pid))

    # Drag and drop support
    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:  # type: ignore[override]
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event: QtGui.QDropEvent) -> None:  # type: ignore[override]
        urls = event.mimeData().urls()
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if not paths:
            return
        name, ok = QtWidgets.QInputDialog.getText(self, "New Project", "Name:", text="Imported")
        if not ok:
            return
        proj = create_project(name, paths)
        self.refresh()
        self.openProject.emit(proj)


