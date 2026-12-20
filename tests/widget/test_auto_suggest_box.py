"""Regression tests for AutoSuggestBox stale-result protection and debouncing."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from vgforma_ui import AutoSuggestBox


def test_programmatic_clear_invalidates_stale_request_and_hides_popup(qapp: QApplication) -> None:
    box = AutoSuggestBox()
    box.textEdited.emit("ring")
    request = box.current_request_id()
    box.setText("")
    assert not box.set_suggestions(["Old suggestion"], request_id=request)
    assert not box._popup.isVisible()


def test_fast_query_changes_reject_delayed_results_and_keep_latest(qapp: QApplication) -> None:
    box = AutoSuggestBox()
    box.textEdited.emit("ri")
    stale_id = box.current_request_id()

    box.textEdited.emit("ring")
    latest_id = box.current_request_id()
    assert latest_id > stale_id

    assert box.set_suggestions(["Ring A", "Ring B"], request_id=latest_id)
    assert not box.set_suggestions(["Stale Ri"], request_id=stale_id)
    assert [box._list.item(i).text() for i in range(box._list.count())] == ["Ring A", "Ring B"]


def test_clear_method_hides_open_popup_and_invalidates_request(qapp: QApplication) -> None:
    box = AutoSuggestBox()
    box.set_provider(lambda q: [f"{q}-1", f"{q}-2"])
    box.setText("ring")
    box.textEdited.emit("ring")
    req = box.current_request_id()
    assert box._popup.isVisible()

    box.clear()
    assert not box._popup.isVisible()
    assert not box.set_suggestions(["Late"], request_id=req)


def test_keyboard_navigation_and_selection_preserved(qapp: QApplication) -> None:
    box = AutoSuggestBox()
    chosen: list[str] = []
    box.suggestion_chosen.connect(chosen.append)
    assert box.set_suggestions(["Alpha", "Beta"])
    assert box._list.currentRow() == 0

    down = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier)
    assert box.eventFilter(box, down)
    assert box._list.currentRow() == 1

    enter = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    assert box.eventFilter(box, enter)
    assert chosen == ["Beta"]
    assert box.text() == "Beta"
    assert not box._popup.isVisible()


def test_debounced_query_requested_only_emits_latest(qapp: QApplication) -> None:
    box = AutoSuggestBox(debounce_ms=25)
    seen: list[tuple[str, int]] = []
    box.query_requested.connect(lambda q, req: seen.append((q, req)))

    box.textEdited.emit("a")
    box.textEdited.emit("ab")
    latest = box.current_request_id()
    assert seen == []

    box._dispatch_pending_query()
    assert seen == [("ab", latest)]
