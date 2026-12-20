"""Regression tests for DataGrid typed numeric sorting and text sorting."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from vgforma_ui import ColumnDef, DataGrid


def _col_values(grid: DataGrid, col: int = 0) -> list[str]:
    model = grid.model()
    return [model.data(model.index(row, col)) for row in range(model.rowCount())]


def test_numeric_column_sorts_numerically_asc_and_desc(qapp: QApplication) -> None:
    grid = DataGrid([ColumnDef("amount", "Amount")])
    grid.set_rows([{"amount": 100}, {"amount": 2}, {"amount": 10}, {"amount": -5}, {"amount": 2.5}])

    grid.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    assert _col_values(grid) == ["-5", "2", "2.5", "10", "100"]

    grid.sortByColumn(0, Qt.SortOrder.DescendingOrder)
    assert _col_values(grid) == ["100", "10", "2.5", "2", "-5"]


def test_text_column_sorts_case_insensitively(qapp: QApplication) -> None:
    grid = DataGrid([ColumnDef("name", "Name")])
    grid.set_rows([{"name": "zebra"}, {"name": "Apple"}, {"name": "banana"}])

    grid.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    assert _col_values(grid) == ["Apple", "banana", "zebra"]


def test_mixed_types_and_empty_cells_sort_deterministically(qapp: QApplication) -> None:
    grid = DataGrid([ColumnDef("val", "Value")])
    grid.set_rows([
        {"val": "beta"},
        {"val": None},
        {"val": 10},
        {"val": ""},
        {"val": 2},
        {"val": "alpha"},
    ])

    grid.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    assert _col_values(grid) == ["2", "10", "alpha", "beta", "", ""]


def test_display_selection_copy_and_edit_preserved(qapp: QApplication) -> None:
    grid = DataGrid([ColumnDef("name", "Name", editable=True), ColumnDef("amount", "Amount")])
    grid.set_rows([{"name": "Item B", "amount": 20}, {"name": "Item A", "amount": 3}])
    grid.sortByColumn(1, Qt.SortOrder.AscendingOrder)

    grid.selectRow(0)
    assert grid.selected_rows() == [{"name": "Item A", "amount": 3}]
    assert grid.copy_selection() == "Item A\t3"

    edited: list[tuple[int, str, object]] = []
    grid.cell_edited.connect(lambda r, k, v: edited.append((r, k, v)))
    idx = grid.model().index(0, 0)
    assert grid.model().setData(idx, "Item A+", Qt.ItemDataRole.EditRole)
    assert grid.model().data(idx) == "Item A+"
    assert edited == [(1, "name", "Item A+")]
