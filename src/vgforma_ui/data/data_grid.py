"""DataGrid: sortable, resizable, editable table view with Ctrl+C copy support."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView, QWidget

from vgforma_ui.components._base import check_choice, mark_scrollbars, set_props, themed
from vgforma_ui.theme.tokens import ThemeSnapshot

_ROOT = QModelIndex()
_SORT_ROLE = int(Qt.ItemDataRole.UserRole) + 1


def _sort_key(value: Any) -> tuple[int, float, str]:
    """Return a total-order sort key preserving numeric order and case-insensitive text order.

    Ordering groups:
      0: finite numeric values (int, float, Decimal — excluding bool and NaN)
      1: non-empty text / other values (case-insensitive)
      2: empty / None / NaN values
    """
    if value is None or value == "":
        return (2, 0.0, "")
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        num = float(value)
        if math.isnan(num):
            return (2, 0.0, "")
        return (0, num, "")
    text = str(value)
    if not text:
        return (2, 0.0, "")
    return (1, 0.0, text.casefold())


class _DataGridSortProxy(QSortFilterProxyModel):
    def lessThan(self, source_left: QModelIndex, source_right: QModelIndex) -> bool:
        model = self.sourceModel()
        if model is None:
            return super().lessThan(source_left, source_right)
        left = model.data(source_left, _SORT_ROLE)
        right = model.data(source_right, _SORT_ROLE)
        return _sort_key(left) < _sort_key(right)


@dataclass(frozen=True)
class ColumnDef:
    """Column definition for :class:`DataGrid`."""

    key: str
    title: str
    width: int | None = None
    editable: bool = False
    align: str = "left"

    def __post_init__(self) -> None:
        check_choice("align", self.align, ("left", "center", "right"))


class _TableModel(QAbstractTableModel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._columns: list[ColumnDef] = []
        self._rows: list[dict[str, Any]] = []
        self.edited_callback = None

    def set_columns(self, columns: Sequence[ColumnDef]) -> None:
        self.beginResetModel()
        self._columns = list(columns)
        self.endResetModel()

    def set_rows(self, rows: Sequence[Mapping[str, Any]]) -> None:
        self.beginResetModel()
        self._rows = [dict(r) for r in rows]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = _ROOT) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = _ROOT) -> int:
        return 0 if parent.isValid() else len(self._columns)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            if 0 <= section < len(self._columns):
                return self._columns[section].title
        return super().headerData(section, orientation, role)

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        base = super().flags(index)
        if index.isValid() and 0 <= index.column() < len(self._columns) and self._columns[index.column()].editable:
            return base | Qt.ItemFlag.ItemIsEditable
        return base

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        col = self._columns[index.column()]
        value = self._rows[index.row()].get(col.key, None)
        if role == _SORT_ROLE:
            return value
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return "" if value is None else str(value)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            mapping = {
                "left": Qt.AlignmentFlag.AlignLeft,
                "center": Qt.AlignmentFlag.AlignHCenter,
                "right": Qt.AlignmentFlag.AlignRight,
            }
            return int(mapping[col.align] | Qt.AlignmentFlag.AlignVCenter)
        return None

    def setData(self, index: QModelIndex, value: Any, role: int = Qt.ItemDataRole.EditRole) -> bool:
        if not index.isValid() or role != Qt.ItemDataRole.EditRole:
            return False
        col = self._columns[index.column()]
        if not col.editable:
            return False
        self._rows[index.row()][col.key] = value
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole, _SORT_ROLE])
        if self.edited_callback is not None:
            self.edited_callback(index.row(), col.key, value)
        return True


class DataGrid(QTableView):
    """Sortable, resizable, editable data table with Ctrl+C copy support.

        grid = DataGrid([ColumnDef("name", "Name", editable=True), ColumnDef("count", "Count", align="right")])
        grid.set_rows([{"name": "Rings", "count": 120}])
    """

    cell_edited = Signal(int, str, object)
    row_activated = Signal(dict)

    def __init__(
        self,
        columns: Sequence[ColumnDef] = (),
        parent: QWidget | None = None,
        *,
        sortable: bool = True,
        multi_select: bool = True,
    ) -> None:
        super().__init__(parent)
        set_props(self, vgf="data-grid")
        mark_scrollbars(self)
        self._source = _TableModel(self)
        self._source.edited_callback = lambda r, k, v: self.cell_edited.emit(r, k, v)
        self._proxy = _DataGridSortProxy(self)
        self._proxy.setSourceModel(self._source)
        self._proxy.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setModel(self._proxy)

        self.setSortingEnabled(sortable)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection if multi_select
            else QAbstractItemView.SelectionMode.SingleSelection
        )
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        self.activated.connect(self._on_activated)

        if columns:
            self.set_columns(columns)
        self._apply_theme(themed(self))

    def set_columns(self, columns: Sequence[ColumnDef]) -> None:
        self._source.set_columns(columns)
        for index, col in enumerate(columns):
            if col.width is not None:
                self.setColumnWidth(index, col.width)

    def set_rows(self, rows: Sequence[Mapping[str, Any]]) -> None:
        self._source.set_rows(rows)

    def rows(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._source._rows]

    def selected_rows(self) -> list[dict[str, Any]]:
        seen: list[int] = []
        for idx in self.selectionModel().selectedRows():
            src = self._proxy.mapToSource(idx).row()
            if src not in seen:
                seen.append(src)
        return [dict(self._source._rows[r]) for r in seen]

    def copy_selection(self) -> str:
        """Copy selected rows as tab-separated values to the system clipboard."""
        indexes = sorted(self.selectedIndexes(), key=lambda i: (i.row(), i.column()))
        if not indexes:
            return ""
        lines: list[list[str]] = []
        cur_row = -1
        for idx in indexes:
            if idx.row() != cur_row:
                cur_row = idx.row()
                lines.append([])
            lines[-1].append(str(idx.data(Qt.ItemDataRole.DisplayRole) or ""))
        text = "\n".join("\t".join(cols) for cols in lines)
        QGuiApplication.clipboard().setText(text)
        return text

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection()
            event.accept()
            return
        super().keyPressEvent(event)

    def _on_activated(self, index: QModelIndex) -> None:
        if index.isValid():
            row = self._proxy.mapToSource(index).row()
            self.row_activated.emit(dict(self._source._rows[row]))

    def _apply_theme(self, _theme: ThemeSnapshot) -> None:
        self.viewport().update()
