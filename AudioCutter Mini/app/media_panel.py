from __future__ import annotations

from typing import List, Optional

from PySide6 import QtCore, QtGui, QtWidgets


class MediaPanel(QtWidgets.QWidget):
    fileSelected = QtCore.Signal(str)
    filesAdded = QtCore.Signal(list)

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)

        header = QtWidgets.QHBoxLayout()
        self.import_btn = QtWidgets.QPushButton("Import…")
        self.import_btn.clicked.connect(self._on_import)
        header.addWidget(self.import_btn)
        header.addStretch(1)
        layout.addLayout(header)

        self.list = QtWidgets.QListWidget()
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.list.itemDoubleClicked.connect(self._on_double_clicked)
        self.list.itemSelectionChanged.connect(self._emit_selection)
        self.list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self.list, 1)

    def _on_import(self) -> None:
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self,
            "Import Media",
            "",
            "Video Files (*.mp4 *.mov *.mkv *.avi *.m4v);;All Files (*.*)",
        )
        if paths:
            self.add_files(paths)
            self.filesAdded.emit(paths)

    def add_files(self, paths: List[str]) -> None:
        existing = set()
        for i in range(self.list.count()):
            existing.add(self.list.item(i).data(QtCore.Qt.ItemDataRole.UserRole))
        for p in paths:
            if p in existing:
                continue
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(), p)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, p)
            self.list.addItem(item)

    def _emit_selection(self) -> None:
        items = self.list.selectedItems()
        if items:
            p = items[0].data(QtCore.Qt.ItemDataRole.UserRole)
            self.fileSelected.emit(p)

    def _on_double_clicked(self, item: QtWidgets.QListWidgetItem) -> None:
        p = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if p:
            self.fileSelected.emit(p)

    def _on_context_menu(self, pos: QtCore.QPoint) -> None:
        items = self.list.selectedItems()
        menu = QtWidgets.QMenu(self)
        if items:
            act_remove = menu.addAction("Remove")
            act = menu.exec(self.list.mapToGlobal(pos))
            if act == act_remove:
                row = self.list.row(items[0])
                self.list.takeItem(row)


