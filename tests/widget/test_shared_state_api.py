"""Tests for shared control state APIs: loading, error, read-only, selected (2.4)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from vgforma_ui import (
    Button,
    Checkbox,
    ComboBox,
    LoadingOverlay,
    NumberBox,
    PathInput,
    Switch,
    TextArea,
    TextInput,
    ThemeManager,
)


def test_shared_error_and_read_only_states(qapp, qtbot, tmp_path):
    ThemeManager.install(qapp)
    sample = tmp_path / "a.txt"
    sample.write_text("hi", encoding="utf-8")

    ti = TextInput()
    ta = TextArea()
    nb = NumberBox(value=5)
    pi = PathInput(str(sample))
    cb = ComboBox("Mode", ["Fast", "Exact"])
    for w in (ti, ta, nb, pi, cb):
        qtbot.addWidget(w)

    for w in (ti, ta, nb, pi, cb):
        w.set_error("Required")
        assert w.error() == "Required"
        w.set_error(None)
        assert w.error() == ""

        w.set_read_only(True)
        assert w.is_read_only()
        w.set_read_only(False)
        assert not w.is_read_only()

    assert cb.property("invalid") == "false"
    cb.set_error("Invalid choice")
    assert cb.property("invalid") == "true"


def test_shared_selected_and_loading_states(qapp, qtbot):
    ThemeManager.install(qapp)

    btn = Button("Pin")
    chk = Checkbox("Agree")
    sw = Switch("Auto")
    for w in (btn, chk, sw):
        qtbot.addWidget(w)
        w.show()

    btn.set_selected(True)
    assert btn.is_selected() and btn.isCheckable()

    chk.set_selected(True)
    assert chk.is_selected()
    chk.set_read_only(True)
    qtbot.mouseClick(chk, Qt.MouseButton.LeftButton)
    assert chk.is_selected()

    sw.set_selected(True)
    assert sw.is_selected()
    sw.set_read_only(True)
    qtbot.mouseClick(sw, Qt.MouseButton.LeftButton)
    assert sw.is_selected()

    host = QWidget()
    qtbot.addWidget(host)
    overlay = LoadingOverlay(host, show_delay_ms=0, minimum_visible_ms=0)
    assert not overlay.is_loading()
    overlay.set_loading(True, message="Working")
    assert overlay.is_loading()
    overlay.set_loading(False)
    assert not overlay.is_loading()


def test_number_box_read_only_blocks_user_edits_and_survives_theme_change(qapp, qtbot):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent

    tm = ThemeManager.install(qapp)
    box = NumberBox(value=20, minimum=0, maximum=100, step=1)
    qtbot.addWidget(box)
    box.show()
    box.text_input().setFocus()

    changes: list[float] = []
    box.value_changed.connect(changes.append)

    box.set_read_only(True)
    assert not box._up.isEnabled()
    assert not box._down.isEnabled()

    for key in (
        Qt.Key.Key_Up,
        Qt.Key.Key_Down,
        Qt.Key.Key_PageUp,
        Qt.Key.Key_PageDown,
    ):
        qtbot.keyClick(box.text_input(), key)
    assert box.value() == 20.0
    assert changes == []

    wheel_up = QWheelEvent(
        QPointF(5, 5),
        QPointF(5, 5),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    qapp.sendEvent(box.text_input(), wheel_up)
    assert box.value() == 20.0
    assert changes == []

    # Read-only state survives theme changes
    tm.set_mode("dark")
    assert box.is_read_only()
    assert not box._up.isEnabled()
    assert not box._down.isEnabled()

    # Programmatic setter remains usable
    box.set_value(35)
    assert box.value() == 35.0
    assert not box._up.isEnabled()
    assert not box._down.isEnabled()

    # Normal user edits work again when read-only is disabled
    box.set_read_only(False)
    assert box._up.isEnabled()
    assert box._down.isEnabled()
    qtbot.keyClick(box.text_input(), Qt.Key.Key_Up)
    assert box.value() == 36.0
    assert changes == [36.0]
