"""AutoSuggestBox: text field with suggestion popup that drops stale results."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QListWidget, QWidget

from vgforma_ui.components._popup import PopupSurface
from vgforma_ui.components.text_input import TextInput
from vgforma_ui.theme.tokens import ThemeSnapshot


class AutoSuggestBox(TextInput):
    """Text field with a popup list of matching suggestions and stale-result protection.

    Synchronous usage::

        box = AutoSuggestBox(placeholder="Search tags...")
        box.set_provider(lambda query: [t for t in TAGS if query.lower() in t.lower()])
        box.suggestion_chosen.connect(apply_tag)

    Asynchronous usage::

        box = AutoSuggestBox(debounce_ms=150)
        box.query_requested.connect(lambda query, req_id: start_async_fetch(
            query,
            on_done=lambda items: box.set_suggestions(items, request_id=req_id),
        ))
    """

    suggestion_chosen = Signal(str)
    query_requested = Signal(str, int)

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        *,
        placeholder: str = "",
        size: str = "md",
        max_visible: int = 6,
        debounce_ms: int = 0,
    ) -> None:
        super().__init__(text, parent, placeholder=placeholder, clearable=True, size=size)
        self._provider: Callable[[str], Sequence[str]] | None = None
        self._request_id = 0
        self._max_visible = max(1, int(max_visible))
        self._debounce_ms = max(0, int(debounce_ms))
        self._pending_query: tuple[str, int] | None = None

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(self._dispatch_pending_query)

        self._popup = PopupSurface(self)
        self._list = QListWidget(self._popup)
        self._list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._list.itemClicked.connect(lambda item: self._choose(item.text()))
        self._popup.content_layout().setContentsMargins(6, 6, 6, 6)
        self._popup.content_layout().addWidget(self._list)

        self.textChanged.connect(self._on_text_changed)
        self.textEdited.connect(self._on_text_edited)
        self.installEventFilter(self)

    def set_provider(self, provider: Callable[[str], Sequence[str]] | None) -> None:
        self._provider = provider

    def set_debounce_ms(self, debounce_ms: int) -> None:
        """Configure query debounce delay in milliseconds (0 disables debouncing)."""
        self._debounce_ms = max(0, int(debounce_ms))

    def debounce_ms(self) -> int:
        return self._debounce_ms

    def _invalidate_pending(self) -> int:
        self._debounce_timer.stop()
        self._pending_query = None
        self._request_id += 1
        return self._request_id

    def setText(self, text: str) -> None:
        self._invalidate_pending()
        super().setText(text)
        if not text.strip():
            self._popup.hide()

    def clear(self) -> None:
        self._invalidate_pending()
        super().clear()
        self._popup.hide()

    def set_suggestions(self, items: Sequence[str], *, request_id: int | None = None) -> bool:
        """Populate suggestions, dropping stale responses whose request_id is older than the latest query."""
        if request_id is not None and request_id != self._request_id:
            return False
        self._list.clear()
        cleaned = [str(item) for item in items if str(item)]
        if not cleaned:
            self._popup.hide()
            return True
        self._list.addItems(cleaned)
        self._list.setCurrentRow(0)
        row_h = max(24, self._list.sizeHintForRow(0))
        visible = min(len(cleaned), self._max_visible)
        self._list.setFixedHeight(row_h * visible + 4)
        self._popup.setFixedWidth(max(self.width(), 180))
        self._popup.open_for(self)
        self.setFocus()
        return True

    def current_request_id(self) -> int:
        return self._request_id

    def _on_text_changed(self, text: str) -> None:
        self._invalidate_pending()
        if not text.strip():
            self._popup.hide()

    def _on_text_edited(self, text: str) -> None:
        req_id = self._invalidate_pending()
        if not text.strip():
            self._popup.hide()
            return
        if self._debounce_ms > 0:
            self._pending_query = (text, req_id)
            self._debounce_timer.start(self._debounce_ms)
            return
        self._dispatch_query(text, req_id)

    def _dispatch_pending_query(self) -> None:
        if self._pending_query is None:
            return
        text, req_id = self._pending_query
        self._pending_query = None
        if req_id != self._request_id or not text.strip():
            return
        self._dispatch_query(text, req_id)

    def _dispatch_query(self, text: str, req_id: int) -> None:
        self.query_requested.emit(text, req_id)
        if self._provider is not None:
            self.set_suggestions(self._provider(text), request_id=req_id)

    def _choose(self, text: str) -> None:
        self._invalidate_pending()
        self.setText(text)
        self._popup.hide()
        self.suggestion_chosen.emit(text)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self and self._popup.isVisible() and event.type() == QEvent.Type.KeyPress:
            if isinstance(event, QKeyEvent):
                code = event.key()
                if code == Qt.Key.Key_Down:
                    row = (self._list.currentRow() + 1) % max(1, self._list.count())
                    self._list.setCurrentRow(row)
                    return True
                if code == Qt.Key.Key_Up:
                    row = (self._list.currentRow() - 1) % max(1, self._list.count())
                    self._list.setCurrentRow(row)
                    return True
                if code in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    item = self._list.currentItem()
                    if item is not None:
                        self._choose(item.text())
                        return True
                if code == Qt.Key.Key_Escape:
                    self._popup.hide()
                    return True
        return super().eventFilter(watched, event)

    def _apply_theme(self, t: ThemeSnapshot) -> None:
        super()._apply_theme(t)
