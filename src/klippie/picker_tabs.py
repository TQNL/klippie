"""Windows 11 26H2 Home, Emoji (with Fitzpatrick skin tones), Kaomoji, and Symbols offline tabs."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .catalogs import (
    DEFAULT_RECENT_EMOJIS,
    DEFAULT_RECENT_KAOMOJIS,
    DEFAULT_RECENT_SYMBOLS,
    EMOJI_CATALOG,
    EMOJI_CATEGORIES,
    KAOMOJI_CATEGORIES,
    SKIN_TONES,
    SYMBOL_CATEGORIES,
    EmojiEntry,
    apply_skin_tone,
    search_emojis,
    symbol_tooltip,
)
from .icons import make_icon
from .store import ClipItem, ClipboardStore
from .theme import ThemePalette


def _scrollbar_qss(pal: ThemePalette) -> str:
    return (
        f"QScrollArea {{ background: transparent; border: none; }}"
        f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 1px 2px 1px; }}"
        f"QScrollBar::handle:vertical {{ background: {pal.scrollbar}; border-radius: 2px; min-height: 28px; }}"
        f"QScrollBar::handle:vertical:hover {{ background: {pal.scrollbar_hover}; }}"
        f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}"
        f"QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}"
    )


class _FluentSearchBar(QWidget):
    """Win11 search input with magnifying glass, inline × clear button, and bottom accent border."""

    textChanged = pyqtSignal(str)
    enterPressed = pyqtSignal()

    def __init__(self, placeholder: str, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("fluentSearchBar")
        self.setFixedHeight(34)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 6, 2)
        lay.setSpacing(8)

        self._icon = QLabel()
        self._icon.setFixedSize(16, 16)
        lay.addWidget(self._icon)

        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFrame(False)
        self.edit.textChanged.connect(self._on_changed)
        self.edit.returnPressed.connect(self.enterPressed.emit)
        lay.addWidget(self.edit, 1)

        self._clear_btn = QPushButton()
        self._clear_btn.setFixedSize(22, 22)
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clear_btn.setVisible(False)
        self._clear_btn.clicked.connect(self.edit.clear)
        lay.addWidget(self._clear_btn)

        self.apply_theme(palette)

    def _on_changed(self, text: str) -> None:
        self._clear_btn.setVisible(bool(text))
        self.textChanged.emit(text)

    def clear_silent(self) -> None:
        self.edit.blockSignals(True)
        self.edit.clear()
        self._clear_btn.setVisible(False)
        self.edit.blockSignals(False)

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self.setStyleSheet(
            f"#fluentSearchBar {{"
            f"  background: {pal.input_bg};"
            f"  border: 1px solid {pal.input_border};"
            f"  border-bottom: 2px solid {pal.accent};"
            f"  border-radius: 4px;"
            f"}}"
        )
        self._icon.setPixmap(make_icon("search", pal.text_muted, 15).pixmap(15, 15))
        self.edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {pal.text}; font-size: 13.5px; border: none; }}"
        )
        self._clear_btn.setIcon(make_icon("close", pal.text_muted, 11))
        self._clear_btn.setIconSize(QSize(11, 11))
        self._clear_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,20)' if pal.is_dark else 'rgba(0,0,0,12)'}; }}"
        )


class _SkinToneBar(QWidget):
    """Inline 6-circle Fitzpatrick skin-tone selector (Win11 People / Search)."""

    toneChanged = pyqtSignal(int)

    def __init__(self, initial_tone: int, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tone = max(0, min(5, initial_tone))
        self._palette = palette
        self._btns: list[QPushButton] = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 6)
        lay.setSpacing(14)

        for idx, (_mod, color_hex, label) in enumerate(SKIN_TONES):
            btn = QPushButton()
            btn.setFixedSize(26, 26)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setToolTip(label)
            btn.clicked.connect(lambda _c=False, i=idx: self.set_tone(i, emit=True))
            lay.addWidget(btn)
            self._btns.append(btn)
        lay.addStretch(1)
        self.apply_theme(palette)

    def set_tone(self, tone: int, emit: bool = False) -> None:
        self._tone = max(0, min(5, tone))
        self._style_buttons()
        if emit:
            self.toneChanged.emit(self._tone)

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self._style_buttons()

    def _style_buttons(self) -> None:
        pal = self._palette
        for idx, btn in enumerate(self._btns):
            fill = SKIN_TONES[idx][1]
            if idx == self._tone:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  background: {fill};"
                    f"  border: 2.5px solid {pal.accent};"
                    f"  border-radius: 13px;"
                    f"}}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{"
                    f"  background: {fill};"
                    f"  border: 1px solid {'rgba(255,255,255,35)' if pal.is_dark else 'rgba(0,0,0,25)'};"
                    f"  border-radius: 13px;"
                    f"}}"
                    f"QPushButton:hover {{ border: 2px solid {pal.text_muted}; }}"
                )


class _SelectableTile(QPushButton):
    """Grid button with crisp 2px keyboard focus outline matching Win11."""

    def __init__(self, text: str, tooltip: str, font_px: int, card_style: bool, pal: ThemePalette) -> None:
        super().__init__(text)
        self._card_style = card_style
        self._focused = False
        self._palette = pal
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        f = QFont("Noto Color Emoji" if not card_style else "Noto Sans")
        f.setPixelSize(font_px)
        self.setFont(f)
        self.apply_theme(pal)

    def set_kbd_focused(self, focused: bool) -> None:
        if self._focused != focused:
            self._focused = focused
            self.apply_theme(self._palette)

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        if self._card_style:
            bg = pal.card_bg
            hover = pal.card_hover
            pressed = pal.card_pressed
            border = f"2px solid {pal.focus_ring}" if self._focused else f"1px solid {pal.card_border}"
        else:
            bg = "transparent"
            hover = "rgba(255,255,255,18)" if pal.is_dark else "rgba(0,0,0,12)"
            pressed = "rgba(255,255,255,28)" if pal.is_dark else "rgba(0,0,0,20)"
            border = f"2px solid {pal.focus_ring}" if self._focused else "2px solid transparent"

        self.setStyleSheet(
            f"QPushButton {{"
            f"  background: {bg};"
            f"  color: {pal.text};"
            f"  border: {border};"
            f"  border-radius: 4px;"
            f"  padding: 2px;"
            f"}}"
            f"QPushButton:hover {{ background: {hover}; }}"
            f"QPushButton:pressed {{ background: {pressed}; }}"
        )


class EmojiTab(QWidget):
    """Windows 11 Emoji tab: Search emojis + inline 6-circle skin-tone bar + 6-column grid."""

    insertRequested = pyqtSignal(str, str)  # (emoji_char, name)
    skinToneChanged = pyqtSignal(int)

    def __init__(self, store: ClipboardStore, skin_tone: int, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._skin_tone = skin_tone
        self._palette = palette
        self._category = "recent"
        self._tiles: list[tuple[_SelectableTile, str, str]] = []
        self._focused_idx = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 4, 16, 8)
        root.setSpacing(8)

        self.search_bar = _FluentSearchBar("Search emojis", palette, self)
        self.search_bar.textChanged.connect(self._on_search)
        self.search_bar.enterPressed.connect(self.activate_focused)
        root.addWidget(self.search_bar)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root.addWidget(self.scroll, 1)

        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setContentsMargins(0, 2, 4, 8)
        self._body_lay.setSpacing(6)

        self.heading = QLabel("Recent")
        self._body_lay.addWidget(self.heading)

        self.tone_bar = _SkinToneBar(skin_tone, palette, self._body)
        self.tone_bar.toneChanged.connect(self._on_tone_changed)
        self.tone_bar.setVisible(False)
        self._body_lay.addWidget(self.tone_bar)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(4)
        self._grid.setVerticalSpacing(4)
        self._body_lay.addWidget(self._grid_host)
        self._body_lay.addStretch(1)

        self.scroll.setWidget(self._body)
        self.apply_theme(palette)
        self.rebuild()

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self.search_bar.apply_theme(pal)
        self.tone_bar.apply_theme(pal)
        self.scroll.setStyleSheet(_scrollbar_qss(pal))
        self._body.setStyleSheet("background: transparent;")
        self.heading.setStyleSheet(
            f"color: {pal.text}; font-size: 14.5px; font-weight: 400; background: transparent;"
        )
        for tile, _, _ in self._tiles:
            tile.apply_theme(pal)

    def set_category(self, cat_id: str) -> None:
        self._category = cat_id
        self.search_bar.clear_silent()
        self.rebuild()
        self.scroll.verticalScrollBar().setValue(0)

    def set_skin_tone(self, tone: int) -> None:
        self._skin_tone = max(0, min(5, tone))
        self.tone_bar.set_tone(self._skin_tone, emit=False)
        self.rebuild()

    def _on_tone_changed(self, tone: int) -> None:
        self._skin_tone = tone
        self.skinToneChanged.emit(tone)
        self.rebuild()

    def _on_search(self, _text: str) -> None:
        self.rebuild()

    def _recent_entries(self) -> list[EmojiEntry]:
        by_char = {e.char: e for e in EMOJI_CATALOG}
        stored = [val for val, _ in self._store.list_recents("emoji", limit=24)]
        ordered: list[str] = []
        for ch in stored + list(DEFAULT_RECENT_EMOJIS):
            if ch not in ordered:
                ordered.append(ch)
            if len(ordered) >= 24:
                break
        entries: list[EmojiEntry] = []
        for ch in ordered:
            if ch in by_char:
                entries.append(by_char[ch])
            else:
                entries.append(EmojiEntry(char=ch, name=ch, keywords=ch, category="recent", toneable=False))
        return entries

    def rebuild(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._tiles.clear()

        query = self.search_bar.edit.text().strip()
        if query:
            entries = search_emojis(query)
            self.heading.setText(f"Results ({len(entries)})" if entries else "No emojis found")
            show_tones = any(e.toneable for e in entries)
        else:
            cat_title = dict((c[0], c[1]) for c in EMOJI_CATEGORIES).get(self._category, "Recent")
            self.heading.setText(cat_title)
            if self._category == "recent":
                entries = self._recent_entries()
                show_tones = False
            else:
                entries = [e for e in EMOJI_CATALOG if e.category == self._category]
                show_tones = self._category == "people"

        self.tone_bar.setVisible(show_tones)
        cols = 6
        for idx, entry in enumerate(entries):
            rendered = apply_skin_tone(entry.char, self._skin_tone, entry.toneable) if show_tones else entry.char
            tile = _SelectableTile(rendered, entry.name.title(), 26, False, self._palette)
            tile.setFixedSize(47, 46)
            tile.clicked.connect(lambda _c=False, ch=rendered, nm=entry.name: self.insertRequested.emit(ch, nm))
            self._grid.addWidget(tile, idx // cols, idx % cols)
            self._tiles.append((tile, rendered, entry.name))

        self._focused_idx = 0 if self._tiles else -1
        self._update_focus()

    def _update_focus(self) -> None:
        for i, (tile, _, _) in enumerate(self._tiles):
            tile.set_kbd_focused(i == self._focused_idx)
        if 0 <= self._focused_idx < len(self._tiles):
            self.scroll.ensureWidgetVisible(self._tiles[self._focused_idx][0], 0, 12)

    def move_focus(self, delta: int) -> None:
        if not self._tiles:
            return
        self._focused_idx = max(0, min(len(self._tiles) - 1, self._focused_idx + delta))
        self._update_focus()

    def activate_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._tiles):
            _, ch, nm = self._tiles[self._focused_idx]
            self.insertRequested.emit(ch, nm)
            return True
        return False


class _SectionGridTab(QWidget):
    """Shared offline grid view for Windows 11 Kaomoji (3-col pills) and Symbols (6-col tiles)."""

    insertRequested = pyqtSignal(str, str)

    def __init__(
        self,
        kind: str,
        categories: tuple[tuple[str, str, tuple[str, ...]], ...],
        default_recents: tuple[str, ...],
        cols: int,
        tile_w: int,
        tile_h: int,
        font_px: int,
        store: ClipboardStore,
        palette: ThemePalette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._kind = kind
        self._categories = categories
        self._default_recents = default_recents
        self._cols = cols
        self._tile_w = tile_w
        self._tile_h = tile_h
        self._font_px = font_px
        self._store = store
        self._palette = palette
        self._active_cat = "recent"
        self._tiles: list[tuple[_SelectableTile, str, str]] = []
        self._section_headers: dict[str, QLabel] = {}
        self._focused_idx = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 4, 16, 8)
        root.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root.addWidget(self.scroll, 1)

        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setContentsMargins(0, 2, 4, 10)
        self._body_lay.setSpacing(8)
        self.scroll.setWidget(self._body)

        self.apply_theme(palette)
        self.rebuild()

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self.scroll.setStyleSheet(_scrollbar_qss(pal))
        self._body.setStyleSheet("background: transparent;")
        for lbl in self._section_headers.values():
            lbl.setStyleSheet(
                f"color: {pal.text}; font-size: 14.5px; font-weight: 400; background: transparent; padding-top: 4px;"
            )
        for tile, _, _ in self._tiles:
            tile.apply_theme(pal)

    def _recent_values(self) -> list[str]:
        stored = [val for val, _ in self._store.list_recents(self._kind, limit=12)]
        merged: list[str] = []
        for v in stored + list(self._default_recents):
            if v not in merged:
                merged.append(v)
            if len(merged) >= 12:
                break
        return merged

    def rebuild(self) -> None:
        while self._body_lay.count():
            item = self._body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._tiles.clear()
        self._section_headers.clear()

        for cat_id, title, items in self._categories:
            values = self._recent_values() if cat_id == "recent" else list(items)
            lbl = QLabel(title)
            lbl.setStyleSheet(
                f"color: {self._palette.text}; font-size: 14.5px; font-weight: 400; background: transparent; padding-top: 4px;"
            )
            self._body_lay.addWidget(lbl)
            self._section_headers[cat_id] = lbl

            grid_host = QWidget()
            grid = QGridLayout(grid_host)
            grid.setContentsMargins(0, 0, 0, 4)
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(6)
            for idx, val in enumerate(values):
                tip = symbol_tooltip(val) if self._kind == "symbol" else val
                tile = _SelectableTile(val, tip, self._font_px, True, self._palette)
                tile.setFixedSize(self._tile_w, self._tile_h)
                tile.clicked.connect(lambda _c=False, v=val, t=tip: self.insertRequested.emit(v, t))
                grid.addWidget(tile, idx // self._cols, idx % self._cols)
                self._tiles.append((tile, val, tip))
            self._body_lay.addWidget(grid_host)

        self._body_lay.addStretch(1)
        self._focused_idx = 0 if self._tiles else -1
        self._update_focus()

    def scroll_to_category(self, cat_id: str) -> None:
        self._active_cat = cat_id
        lbl = self._section_headers.get(cat_id)
        if lbl is not None:
            self.scroll.verticalScrollBar().setValue(max(0, lbl.y() - 4))

    def _update_focus(self) -> None:
        for i, (tile, _, _) in enumerate(self._tiles):
            tile.set_kbd_focused(i == self._focused_idx)
        if 0 <= self._focused_idx < len(self._tiles):
            self.scroll.ensureWidgetVisible(self._tiles[self._focused_idx][0], 0, 12)

    def move_focus(self, delta: int) -> None:
        if not self._tiles:
            return
        self._focused_idx = max(0, min(len(self._tiles) - 1, self._focused_idx + delta))
        self._update_focus()

    def activate_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._tiles):
            _, v, t = self._tiles[self._focused_idx]
            self.insertRequested.emit(v, t)
            return True
        return False


class KaomojiTab(_SectionGridTab):
    def __init__(self, store: ClipboardStore, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(
            kind="kaomoji",
            categories=KAOMOJI_CATEGORIES,
            default_recents=DEFAULT_RECENT_KAOMOJIS,
            cols=3,
            tile_w=98,
            tile_h=36,
            font_px=12,
            store=store,
            palette=palette,
            parent=parent,
        )


class SymbolsTab(_SectionGridTab):
    def __init__(self, store: ClipboardStore, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(
            kind="symbol",
            categories=SYMBOL_CATEGORIES,
            default_recents=DEFAULT_RECENT_SYMBOLS,
            cols=6,
            tile_w=47,
            tile_h=46,
            font_px=16,
            store=store,
            palette=palette,
            parent=parent,
        )


class HomeTab(QWidget):
    """Windows 11 Home / Recently Used hub (Win + . default, 100% offline: Emoji, Kaomoji, Symbols, Clipboard)."""

    insertRequested = pyqtSignal(str, str, str)  # (kind, value, label)
    openTabRequested = pyqtSignal(str)
    skinToneChanged = pyqtSignal(int)

    def __init__(self, store: ClipboardStore, skin_tone: int, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._skin_tone = skin_tone
        self._palette = palette
        self._tiles: list[tuple[_SelectableTile, str, str, str]] = []
        self._focused_idx = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 4, 16, 8)
        root.setSpacing(8)

        self.search_bar = _FluentSearchBar("Search", palette, self)
        self.search_bar.textChanged.connect(self._on_search)
        self.search_bar.enterPressed.connect(self.activate_focused)
        root.addWidget(self.search_bar)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root.addWidget(self.scroll, 1)

        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setContentsMargins(0, 2, 4, 10)
        self._body_lay.setSpacing(10)
        self.scroll.setWidget(self._body)

        self.apply_theme(palette)
        self.rebuild()

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self.search_bar.apply_theme(pal)
        self.scroll.setStyleSheet(_scrollbar_qss(pal))
        self._body.setStyleSheet("background: transparent;")
        self.rebuild()

    def set_skin_tone(self, tone: int) -> None:
        self._skin_tone = max(0, min(5, tone))
        if self.search_bar.edit.text().strip():
            self.rebuild()

    def _on_search(self, _text: str) -> None:
        self.rebuild()

    def _section_header(self, title: str, target_tab: str) -> QWidget:
        pal = self._palette
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)
        lbl = QLabel(title)
        lbl.setStyleSheet(f"color: {pal.text}; font-size: 14.5px; font-weight: 400; background: transparent;")
        lay.addWidget(lbl)
        lay.addStretch(1)
        btn = QPushButton()
        btn.setFixedSize(26, 26)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setIcon(make_icon("chevron_right", pal.text_muted, 13))
        btn.setIconSize(QSize(13, 13))
        btn.setToolTip(f"Open {title}")
        btn.setStyleSheet(
            f"QPushButton {{ background: {pal.button_bg}; border: 1px solid {pal.button_border}; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {pal.button_hover}; }}"
        )
        btn.clicked.connect(lambda _c=False, t=target_tab: self.openTabRequested.emit(t))
        lay.addWidget(btn)
        return row

    def rebuild(self) -> None:
        while self._body_lay.count():
            item = self._body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._tiles.clear()

        pal = self._palette
        query = self.search_bar.edit.text().strip()
        if query:
            matches = search_emojis(query)
            hdr = QLabel(f"Emoji results ({len(matches)})" if matches else "No matches")
            hdr.setStyleSheet(f"color: {pal.text}; font-size: 14px; background: transparent;")
            self._body_lay.addWidget(hdr)
            show_tones = any(e.toneable for e in matches)
            if show_tones:
                tb = _SkinToneBar(self._skin_tone, pal, self._body)
                tb.toneChanged.connect(self._on_tone_from_search)
                self._body_lay.addWidget(tb)
            grid_host = QWidget()
            grid = QGridLayout(grid_host)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(4)
            grid.setVerticalSpacing(4)
            for idx, entry in enumerate(matches):
                ch = apply_skin_tone(entry.char, self._skin_tone, entry.toneable) if show_tones else entry.char
                tile = _SelectableTile(ch, entry.name.title(), 26, False, pal)
                tile.setFixedSize(47, 46)
                tile.clicked.connect(
                    lambda _c=False, v=ch, nm=entry.name: self.insertRequested.emit("emoji", v, nm)
                )
                grid.addWidget(tile, idx // 6, idx % 6)
                self._tiles.append((tile, "emoji", ch, entry.name))
            self._body_lay.addWidget(grid_host)
            self._body_lay.addStretch(1)
            self._focused_idx = 0 if self._tiles else -1
            self._update_focus()
            return

        # 1. Emoji section (2x6)
        self._body_lay.addWidget(self._section_header("Emoji", "emoji"))
        emoji_host = QWidget()
        eg = QGridLayout(emoji_host)
        eg.setContentsMargins(0, 0, 0, 0)
        eg.setHorizontalSpacing(4)
        eg.setVerticalSpacing(4)
        recent_e = [v for v, _ in self._store.list_recents("emoji", limit=12)]
        merged_e: list[str] = []
        for ch in recent_e + list(DEFAULT_RECENT_EMOJIS):
            if ch not in merged_e:
                merged_e.append(ch)
            if len(merged_e) >= 12:
                break
        for idx, ch in enumerate(merged_e):
            tile = _SelectableTile(ch, ch, 26, False, pal)
            tile.setFixedSize(47, 46)
            tile.clicked.connect(lambda _c=False, v=ch: self.insertRequested.emit("emoji", v, v))
            eg.addWidget(tile, idx // 6, idx % 6)
            self._tiles.append((tile, "emoji", ch, ch))
        self._body_lay.addWidget(emoji_host)

        # 2. Kaomoji section (2x3)
        self._body_lay.addWidget(self._section_header("Kaomoji", "kaomoji"))
        kao_host = QWidget()
        kg = QGridLayout(kao_host)
        kg.setContentsMargins(0, 0, 0, 0)
        kg.setHorizontalSpacing(6)
        kg.setVerticalSpacing(6)
        recent_k = [v for v, _ in self._store.list_recents("kaomoji", limit=6)]
        merged_k: list[str] = []
        for v in recent_k + list(DEFAULT_RECENT_KAOMOJIS):
            if v not in merged_k:
                merged_k.append(v)
            if len(merged_k) >= 6:
                break
        for idx, val in enumerate(merged_k):
            tile = _SelectableTile(val, val, 12, True, pal)
            tile.setFixedSize(98, 36)
            tile.clicked.connect(lambda _c=False, v=val: self.insertRequested.emit("kaomoji", v, v))
            kg.addWidget(tile, idx // 3, idx % 3)
            self._tiles.append((tile, "kaomoji", val, val))
        self._body_lay.addWidget(kao_host)

        # 3. Symbols section (2x6)
        self._body_lay.addWidget(self._section_header("Symbols", "symbols"))
        sym_host = QWidget()
        sg = QGridLayout(sym_host)
        sg.setContentsMargins(0, 0, 0, 0)
        sg.setHorizontalSpacing(6)
        sg.setVerticalSpacing(6)
        recent_s = [v for v, _ in self._store.list_recents("symbol", limit=12)]
        merged_s: list[str] = []
        for v in recent_s + list(DEFAULT_RECENT_SYMBOLS):
            if v not in merged_s:
                merged_s.append(v)
            if len(merged_s) >= 12:
                break
        for idx, val in enumerate(merged_s):
            tip = symbol_tooltip(val)
            tile = _SelectableTile(val, tip, 16, True, pal)
            tile.setFixedSize(47, 44)
            tile.clicked.connect(lambda _c=False, v=val, t=tip: self.insertRequested.emit("symbol", v, t))
            sg.addWidget(tile, idx // 6, idx % 6)
            self._tiles.append((tile, "symbol", val, tip))
        self._body_lay.addWidget(sym_host)

        self._body_lay.addStretch(1)
        self._focused_idx = 0 if self._tiles else -1
        self._update_focus()

    def _on_tone_from_search(self, tone: int) -> None:
        self._skin_tone = tone
        self.skinToneChanged.emit(tone)
        self.rebuild()

    def _update_focus(self) -> None:
        for i, (tile, _, _, _) in enumerate(self._tiles):
            tile.set_kbd_focused(i == self._focused_idx)
        if 0 <= self._focused_idx < len(self._tiles):
            self.scroll.ensureWidgetVisible(self._tiles[self._focused_idx][0], 0, 12)

    def move_focus(self, delta: int) -> None:
        if not self._tiles:
            return
        self._focused_idx = max(0, min(len(self._tiles) - 1, self._focused_idx + delta))
        self._update_focus()

    def activate_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._tiles):
            _, kind, val, lbl = self._tiles[self._focused_idx]
            self.insertRequested.emit(kind, val, lbl)
            return True
        return False
