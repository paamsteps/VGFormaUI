"""NumberBox: numeric input with min/max clamping, step buttons and QLocale formatting."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QLocale, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QWheelEvent
from PySide6.QtWidgets import QHBoxLayout, QWidget

from vgforma_ui.components._base import check_choice, themed
from vgforma_ui.components._styleable import styleable
from vgforma_ui.components.icons import IconButton
from vgforma_ui.components.text_input import TextInput
from vgforma_ui.theme.tokens import SIZES, ThemeSnapshot


@styleable
class NumberBox(QWidget):
    """Numeric entry with min/max bounds, stepping buttons and locale-aware formatting.

        box = NumberBox(value=10, minimum=0, maximum=100, step=5)
        box.value_changed.connect(apply_limit)

    Programmatic :meth:`set_value` updates without emitting :attr:`value_changed`; user edits,
    step buttons, arrow keys and wheel scrolling emit it when the value changes.
    """

    value_changed = Signal(float)
    error_changed = Signal(str)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        value: float = 0.0,
        minimum: float = 0.0,
        maximum: float = 100.0,
        step: float = 1.0,
        decimals: int = 0,
        prefix: str = "",
        suffix: str = "",
        placeholder: str = "",
        size: str = "md",
        locale: QLocale | None = None,
    ) -> None:
        if minimum > maximum:
            raise ValueError("minimum cannot exceed maximum")
        if step <= 0:
            raise ValueError("step must be greater than 0")
        if decimals < 0:
            raise ValueError("decimals cannot be negative")
        super().__init__(parent)
        self._size = check_choice("size", size, SIZES)
        self._minimum = float(minimum)
        self._maximum = float(maximum)
        self._step = float(step)
        self._decimals = int(decimals)
        self._prefix = prefix
        self._suffix = suffix
        self._locale = locale or QLocale()
        self._value = self._clamp(value)

        self._input = TextInput(placeholder=placeholder, size=self._size, parent=self)
        self._input.installEventFilter(self)
        self._input.editingFinished.connect(self._commit_text)
        self._input.error_changed.connect(self.error_changed)
        self.setFocusProxy(self._input)

        self._down = IconButton("chevron-down", self.tr("Decrease"), self)
        self._down.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._down.clicked.connect(self.step_down)

        self._up = IconButton("chevron-up", self.tr("Increase"), self)
        self._up.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._up.clicked.connect(self.step_up)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._input, 1)
        layout.addWidget(self._down)
        layout.addWidget(self._up)

        self._refresh_text()
        self._apply_theme(themed(self))

    def value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = self._clamp(value)
        self._refresh_text()

    def minimum(self) -> float:
        return self._minimum

    def maximum(self) -> float:
        return self._maximum

    def set_range(self, minimum: float, maximum: float) -> None:
        if minimum > maximum:
            raise ValueError("minimum cannot exceed maximum")
        self._minimum, self._maximum = float(minimum), float(maximum)
        self._value = self._clamp(self._value)
        self._refresh_text()

    def step_up(self) -> None:
        self._user_set(self._value + self._step)

    def step_down(self) -> None:
        self._user_set(self._value - self._step)

    def error(self) -> str:
        return self._input.error()

    def set_error(self, message: str | None) -> None:
        self._input.set_error(message)

    def is_read_only(self) -> bool:
        return self._input.isReadOnly()

    def set_read_only(self, read_only: bool) -> None:
        self._input.setReadOnly(bool(read_only))
        self._refresh_text()

    def text_input(self) -> TextInput:
        return self._input

    def _clamp(self, raw: float) -> float:
        clamped = max(self._minimum, min(self._maximum, float(raw)))
        return round(clamped, self._decimals)

    def _format(self, value: float) -> str:
        if self._decimals == 0:
            body = self._locale.toString(int(round(value)))
        else:
            body = self._locale.toString(value, "f", self._decimals)
        return f"{self._prefix}{body}{self._suffix}"

    def _parse(self, text: str) -> float | None:
        cleaned = text.strip()
        if self._prefix and cleaned.startswith(self._prefix):
            cleaned = cleaned[len(self._prefix):].strip()
        if self._suffix and cleaned.endswith(self._suffix):
            cleaned = cleaned[:-len(self._suffix)].strip()
        if not cleaned:
            return None
        number, ok = self._locale.toDouble(cleaned)
        if not ok:
            try:
                number = float(cleaned)
            except ValueError:
                return None
        return number

    def _refresh_text(self) -> None:
        self._input.setText(self._format(self._value))
        active = self.isEnabled() and not self._input.isReadOnly()
        self._down.setEnabled(active and self._value > self._minimum)
        self._up.setEnabled(active and self._value < self._maximum)

    def _user_set(self, candidate: float) -> None:
        next_val = self._clamp(candidate)
        changed = next_val != self._value
        self._value = next_val
        self._refresh_text()
        if changed:
            self.value_changed.emit(self._value)

    def _commit_text(self) -> None:
        if self.is_read_only():
            self._refresh_text()
            return
        parsed = self._parse(self._input.text())
        if parsed is None:
            self._refresh_text()
            return
        self._user_set(parsed)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._input:
            if self.is_read_only():
                return super().eventFilter(watched, event)
            if event.type() == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
                if event.key() == Qt.Key.Key_Up:
                    self.step_up()
                    return True
                if event.key() == Qt.Key.Key_Down:
                    self.step_down()
                    return True
                if event.key() == Qt.Key.Key_PageUp:
                    self._user_set(self._value + self._step * 10)
                    return True
                if event.key() == Qt.Key.Key_PageDown:
                    self._user_set(self._value - self._step * 10)
                    return True
            elif event.type() == QEvent.Type.Wheel and isinstance(event, QWheelEvent):
                if self._input.hasFocus():
                    delta = event.angleDelta().y()
                    if delta > 0:
                        self.step_up()
                    elif delta < 0:
                        self.step_down()
                    return True
        return super().eventFilter(watched, event)

    def _apply_theme(self, t: ThemeSnapshot) -> None:
        active = self.isEnabled() and not self._input.isReadOnly()
        self._down.setEnabled(active and self._value > self._minimum)
        self._up.setEnabled(active and self._value < self._maximum)
