"""Fast, lazy-built Home, Emoji (with skin tones), Kaomoji, and Symbols offline tabs using parent QSS."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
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
from .store import ClipboardStore
from .theme import ThemePalette


def _picker_scroll_qss(pal: ThemePalette) -> str:
    """Scrollbar & transparent frame stylesheet applied directly to QScrollArea."""
    return (
        f"QScrollArea {{ background: transparent; border: none; }}"
        f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 1px 2px 1px; }}"
        f"QScrollBar::handle:vertical {{ background: {pal.scrollbar}; border-radius: 1px; min-height: 28px; }}"
        f"QScrollBar::handle:vertical:hover {{ background: {pal.scrollbar_hover}; }}"
        f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}"
        f"QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}"
    )


def _picker_body_qss(pal: ThemePalette) -> str:
    """Single shared container stylesheet for all sharp tiles & section headers inside the scroll body."""
    hover_transparent = "rgba(255,255,255,16)" if pal.is_dark else "rgba(17,24,39,10)"
    press_transparent = "rgba(255,255,255,26)" if pal.is_dark else "rgba(17,24,39,18)"
    return (
        f"#pickerBody {{ background: transparent; }}"
        f"QPushButton[tile='emoji'] {{"
        f"  background: transparent; color: {pal.text}; border: 2px solid transparent; border-radius: 2px; padding: 2px;"
        f"}}"
        f"QPushButton[tile='emoji']:hover {{ background: {hover_transparent}; }}"
        f"QPushButton[tile='emoji']:pressed {{ background: {press_transparent}; }}"
        f"QPushButton[tile='emoji'][kbdFocused='true'] {{ border: 2px solid {pal.focus_ring}; }}"
        f"QPushButton[tile='card'] {{"
        f"  background: {pal.card_bg}; color: {pal.text}; border: 1px solid {pal.card_border}; border-radius: 2px; padding: 2px;"
        f"}}"
        f"QPushButton[tile='card']:hover {{ background: {pal.card_hover}; }}"
        f"QPushButton[tile='card']:pressed {{ background: {pal.card_pressed}; }}"
        f"QPushButton[tile='card'][kbdFocused='true'] {{ border: 2px solid {pal.focus_ring}; }}"
        f"QLabel[secHdr='true'] {{"
        f"  color: {pal.text}; font-size: 13.5px; font-weight: 600; background: transparent; padding-top: 4px;"
        f"}}"
        f"QPushButton[secChev='true'] {{"
        f"  background: {pal.button_bg}; border: 1px solid {pal.button_border}; border-radius: 2px;"
        f"}}"
        f"QPushButton[secChev='true']:hover {{ background: {pal.button_hover}; }}"
    )


def _set_tile_focused(btn: QPushButton, focused: bool) -> None:
    if bool(btn.property("kbdFocused")) == focused:
        return
    btn.setProperty("kbdFocused", focused)
    st = btn.style()
    if st is not None:
        st.unpolish(btn)
        st.polish(btn)
    btn.update()


def _make_tile(text: str, tooltip: str, font_px: int, card_style: bool, max_w: int | None = None) -> QPushButton:
    btn = QPushButton(text)
    btn.setProperty("tile", "card" if card_style else "emoji")
    btn.setProperty("kbdFocused", False)
    btn.setToolTip(tooltip)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    f = QFont("Noto Color Emoji" if not card_style else "Noto Sans")
    eff_px = font_px
    if card_style and max_w is not None and len(text) > 4:
        # Auto-shrink wide Kaomojis so they never clip inside their pills
        f.setPixelSize(eff_px)
        while eff_px > 9 and QFontMetrics(f).horizontalAdvance(text) > max_w - 8:
            eff_px -= 1
            f.setPixelSize(eff_px)
    else:
        f.setPixelSize(eff_px)
    btn.setFont(f)
    return btn


class _FluentSearchBar(QWidget):
    """Win11 search input with magnifying glass, inline × clear button, and bottom accent border."""

    textChanged = pyqtSignal(str)
    enterPressed = pyqtSignal()
    navDelta = pyqtSignal(int)

    def __init__(self, placeholder: str, palette: ThemePalette, cols: int = 6, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._cols = cols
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
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit, 1)

        self._clear_btn = QPushButton()
        self._clear_btn.setFixedSize(22, 22)
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._clear_btn.setVisible(False)
        self._clear_btn.clicked.connect(self.edit.clear)
        lay.addWidget(self._clear_btn)

        self.apply_theme(palette)

    def eventFilter(self, obj, event: QEvent) -> bool:
        if obj is self.edit and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                self.navDelta.emit(self._cols)
                return True
            if key == Qt.Key.Key_Up:
                self.navDelta.emit(-self._cols)
                return True
            if not self.edit.text():
                if key == Qt.Key.Key_Right:
                    self.navDelta.emit(1)
                    return True
                if key == Qt.Key.Key_Left:
                    self.navDelta.emit(-1)
                    return True
        return super().eventFilter(obj, event)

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
            f"  border-radius: 2px;"
            f"}}"
        )
        self._icon.setPixmap(make_icon("search", pal.text_muted, 15).pixmap(15, 15))
        self.edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {pal.text}; font-size: 13px; border: none; }}"
        )
        self._clear_btn.setIcon(make_icon("close", pal.text_muted, 11))
        self._clear_btn.setIconSize(QSize(11, 11))
        self._clear_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 2px; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,20)' if pal.is_dark else 'rgba(0,0,0,12)'}; }}"
        )


class _SkinToneBar(QWidget):
    """Inline 6-swatch Fitzpatrick skin-tone selector (sharp architectural squares)."""

    toneChanged = pyqtSignal(int)

    def __init__(self, initial_tone: int, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tone = max(0, min(5, initial_tone))
        self._palette = palette
        self._btns: list[QPushButton] = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 6)
        lay.setSpacing(12)

        for idx, (_mod, _color_hex, label) in enumerate(SKIN_TONES):
            btn = QPushButton()
            btn.setFixedSize(24, 24)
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
                    f"QPushButton {{ background: {fill}; border: 2px solid {pal.accent}; border-radius: 3px; }}"
                )
            else:
                border_col = "rgba(255,255,255,35)" if pal.is_dark else "rgba(0,0,0,28)"
                btn.setStyleSheet(
                    f"QPushButton {{ background: {fill}; border: 1px solid {border_col}; border-radius: 3px; }}"
                    f"QPushButton:hover {{ border: 2px solid {pal.text_muted}; }}"
                )


class EmojiTab(QWidget):
    """Offline Emoji tab: Search emojis + inline 6-swatch skin-tone bar + 7-column grid."""

    insertRequested = pyqtSignal(str, str)
    skinToneChanged = pyqtSignal(int)

    def __init__(self, store: ClipboardStore, skin_tone: int, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._skin_tone = skin_tone
        self._palette = palette
        self._category = "recent"
        self._tiles: list[tuple[QPushButton, str, str]] = []
        self._focused_idx = 0
        self._built_key: tuple[str, str, int, int] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        self.search_bar = _FluentSearchBar("Search emojis", palette, cols=7, parent=self)
        self.search_bar.textChanged.connect(lambda _: self.rebuild(force=True))
        self.search_bar.enterPressed.connect(self.activate_focused)
        self.search_bar.navDelta.connect(self.move_focus)
        root.addWidget(self.search_bar)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root.addWidget(self.scroll, 1)

        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._body_lay.setContentsMargins(0, 2, 10, 8)
        self._body_lay.setSpacing(6)

        self.heading = QLabel("Recent")
        self.heading.setProperty("secHdr", True)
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

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self.search_bar.apply_theme(pal)
        self.tone_bar.apply_theme(pal)
        self._body.setObjectName("pickerBody")
        self.scroll.setStyleSheet(_picker_scroll_qss(pal))
        self._body.setStyleSheet(_picker_body_qss(pal))

    def set_category(self, cat_id: str) -> None:
        self._category = cat_id
        self.search_bar.clear_silent()
        self.rebuild(force=False)
        self.scroll.verticalScrollBar().setValue(0)

    def set_skin_tone(self, tone: int) -> None:
        self._skin_tone = max(0, min(5, tone))
        self.tone_bar.set_tone(self._skin_tone, emit=False)
        if self._built_key is not None:
            self.rebuild(force=False)

    def _on_tone_changed(self, tone: int) -> None:
        self._skin_tone = tone
        self.skinToneChanged.emit(tone)
        self.rebuild(force=True)

    def _recent_entries(self) -> list[EmojiEntry]:
        by_char = {e.char: e for e in EMOJI_CATALOG}
        stored = [val for val, _ in self._store.list_recents("emoji", limit=28)]
        ordered: list[str] = []
        for ch in stored + list(DEFAULT_RECENT_EMOJIS):
            if ch not in ordered:
                ordered.append(ch)
            if len(ordered) >= 28:
                break
        return [
            by_char.get(ch, EmojiEntry(char=ch, name=ch, keywords=ch, category="recent", toneable=False))
            for ch in ordered
        ]

    def rebuild(self, force: bool = False) -> None:
        query = self.search_bar.edit.text().strip()
        rgen = self._store.recents_gen("emoji") if (not query and self._category == "recent") else 0
        key = (self._category, query, self._skin_tone, rgen)
        if not force and self._built_key == key:
            return
        self._built_key = key

        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._tiles.clear()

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
        cols = 7
        for idx, entry in enumerate(entries):
            rendered = apply_skin_tone(entry.char, self._skin_tone, entry.toneable) if show_tones else entry.char
            tile = _make_tile(rendered, entry.name.title(), 26, False)
            tile.setFixedSize(50, 48)
            tile.clicked.connect(lambda _c=False, ch=rendered, nm=entry.name: self.insertRequested.emit(ch, nm))
            self._grid.addWidget(tile, idx // cols, idx % cols)
            self._tiles.append((tile, rendered, entry.name))

        self._focused_idx = 0 if self._tiles else -1
        self._update_focus(ensure_visible=False)

    def _update_focus(self, ensure_visible: bool = True) -> None:
        for i, (tile, _, _) in enumerate(self._tiles):
            _set_tile_focused(tile, i == self._focused_idx)
        if ensure_visible and 0 <= self._focused_idx < len(self._tiles):
            self.scroll.ensureWidgetVisible(self._tiles[self._focused_idx][0], 0, 12)

    def move_focus(self, delta: int) -> None:
        if not self._tiles:
            return
        self._focused_idx = max(0, min(len(self._tiles) - 1, self._focused_idx + delta))
        self._update_focus(ensure_visible=True)

    def activate_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._tiles):
            _, ch, nm = self._tiles[self._focused_idx]
            self.insertRequested.emit(ch, nm)
            return True
        return False


class _SectionGridTab(QWidget):
    """Lazy-built, cached offline grid view for Kaomoji (3-col) and Symbols (6-col) — only refreshes Recent."""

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
        self._built = False
        self._recent_gen = -1
        self._recent_grid: QGridLayout | None = None
        self._recent_tiles: list[tuple[QPushButton, str, str]] = []
        self._static_tiles: list[tuple[QPushButton, str, str]] = []
        self._section_headers: dict[str, QLabel] = {}
        self._focused_idx = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root.addWidget(self.scroll, 1)

        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._body_lay.setContentsMargins(0, 2, 10, 10)
        self._body_lay.setSpacing(8)
        self.scroll.setWidget(self._body)

        self.apply_theme(palette)

    @property
    def _tiles(self) -> list[tuple[QPushButton, str, str]]:
        return self._recent_tiles + self._static_tiles

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self._body.setObjectName("pickerBody")
        self.scroll.setStyleSheet(_picker_scroll_qss(pal))
        self._body.setStyleSheet(_picker_body_qss(pal))

    def _recent_values(self) -> list[str]:
        limit = 14 if self._cols >= 7 else 12
        stored = [val for val, _ in self._store.list_recents(self._kind, limit=limit)]
        merged: list[str] = []
        for v in stored + list(self._default_recents):
            if v not in merged:
                merged.append(v)
            if len(merged) >= limit:
                break
        return merged

    def ensure_built_and_sync(self) -> None:
        if not self._built:
            self._build_once()
        else:
            self._refresh_recents_if_dirty()

    def _build_once(self) -> None:
        self._built = True
        for cat_id, title, items in self._categories:
            lbl = QLabel(title)
            lbl.setProperty("secHdr", True)
            self._body_lay.addWidget(lbl)
            self._section_headers[cat_id] = lbl

            grid_host = QWidget()
            grid = QGridLayout(grid_host)
            grid.setContentsMargins(0, 0, 0, 4)
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(6)

            if cat_id == "recent":
                self._recent_grid = grid
                self._populate_recent_grid()
            else:
                for idx, val in enumerate(items):
                    tip = symbol_tooltip(val) if self._kind == "symbol" else val
                    tile = _make_tile(val, tip, self._font_px, True, max_w=self._tile_w)
                    tile.setFixedSize(self._tile_w, self._tile_h)
                    tile.clicked.connect(lambda _c=False, v=val, t=tip: self.insertRequested.emit(v, t))
                    grid.addWidget(tile, idx // self._cols, idx % self._cols)
                    self._static_tiles.append((tile, val, tip))
            self._body_lay.addWidget(grid_host)

        self._body_lay.addStretch(1)
        self._focused_idx = 0 if self._tiles else -1
        self._update_focus(ensure_visible=False)

    def _refresh_recents_if_dirty(self) -> None:
        gen = self._store.recents_gen(self._kind)
        if gen == self._recent_gen:
            return
        self._populate_recent_grid()
        self._update_focus(ensure_visible=False)

    def _populate_recent_grid(self) -> None:
        if self._recent_grid is None:
            return
        self._recent_gen = self._store.recents_gen(self._kind)
        while self._recent_grid.count():
            item = self._recent_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._recent_tiles.clear()
        for idx, val in enumerate(self._recent_values()):
            tip = symbol_tooltip(val) if self._kind == "symbol" else val
            tile = _make_tile(val, tip, self._font_px, True, max_w=self._tile_w)
            tile.setFixedSize(self._tile_w, self._tile_h)
            tile.clicked.connect(lambda _c=False, v=val, t=tip: self.insertRequested.emit(v, t))
            self._recent_grid.addWidget(tile, idx // self._cols, idx % self._cols)
            self._recent_tiles.append((tile, val, tip))

    def scroll_to_category(self, cat_id: str) -> None:
        self.ensure_built_and_sync()
        lbl = self._section_headers.get(cat_id)
        if lbl is not None:
            self.scroll.verticalScrollBar().setValue(max(0, lbl.y() - 4))

    def _update_focus(self, ensure_visible: bool = True) -> None:
        tiles = self._tiles
        for i, (tile, _, _) in enumerate(tiles):
            _set_tile_focused(tile, i == self._focused_idx)
        if ensure_visible and 0 <= self._focused_idx < len(tiles):
            self.scroll.ensureWidgetVisible(tiles[self._focused_idx][0], 0, 12)

    def move_focus(self, delta: int) -> None:
        tiles = self._tiles
        if not tiles:
            return
        self._focused_idx = max(0, min(len(tiles) - 1, self._focused_idx + delta))
        self._update_focus(ensure_visible=True)

    def activate_focused(self) -> bool:
        tiles = self._tiles
        if 0 <= self._focused_idx < len(tiles):
            _, v, t = tiles[self._focused_idx]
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
            tile_w=120,
            tile_h=38,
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
            cols=7,
            tile_w=48,
            tile_h=46,
            font_px=16,
            store=store,
            palette=palette,
            parent=parent,
        )


class HomeTab(QWidget):
    """Offline Recently Used hub (Win + . default: Emoji, Kaomoji, Symbols)."""

    insertRequested = pyqtSignal(str, str, str)
    openTabRequested = pyqtSignal(str)
    skinToneChanged = pyqtSignal(int)

    def __init__(self, store: ClipboardStore, skin_tone: int, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._skin_tone = skin_tone
        self._palette = palette
        self._tiles: list[tuple[QPushButton, str, str, str]] = []
        self._chevrons: list[QPushButton] = []
        self._focused_idx = 0
        self._built_key: tuple[str, int, int, int, int] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        self.search_bar = _FluentSearchBar("Search emojis", palette, cols=7, parent=self)
        self.search_bar.textChanged.connect(lambda _: self.rebuild(force=True))
        self.search_bar.enterPressed.connect(self.activate_focused)
        self.search_bar.navDelta.connect(self.move_focus)
        root.addWidget(self.search_bar)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        root.addWidget(self.scroll, 1)

        self._body = QWidget()
        self._body_lay = QVBoxLayout(self._body)
        self._body_lay.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self._body_lay.setContentsMargins(0, 2, 12, 10)
        self._body_lay.setSpacing(10)
        self.scroll.setWidget(self._body)

        self.apply_theme(palette)

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self.search_bar.apply_theme(pal)
        self._body.setObjectName("pickerBody")
        self.scroll.setStyleSheet(_picker_scroll_qss(pal))
        self._body.setStyleSheet(_picker_body_qss(pal))
        for btn in self._chevrons:
            btn.setIcon(make_icon("chevron_right", pal.text_muted, 13))
            btn.setIconSize(QSize(13, 13))

    def set_skin_tone(self, tone: int) -> None:
        self._skin_tone = max(0, min(5, tone))
        if self.search_bar.edit.text().strip():
            self.rebuild(force=True)

    def _section_header(self, title: str, target_tab: str) -> QWidget:
        pal = self._palette
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)
        lbl = QLabel(title)
        lbl.setProperty("secHdr", True)
        lay.addWidget(lbl)
        lay.addStretch(1)
        btn = QPushButton()
        btn.setProperty("secChev", True)
        btn.setFixedSize(26, 26)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setIcon(make_icon("chevron_right", pal.text_muted, 13))
        btn.setIconSize(QSize(13, 13))
        btn.setToolTip(f"Open {title}")
        btn.clicked.connect(lambda _c=False, t=target_tab: self.openTabRequested.emit(t))
        lay.addWidget(btn)
        self._chevrons.append(btn)
        return row

    def rebuild(self, force: bool = False) -> None:
        query = self.search_bar.edit.text().strip()
        key = (
            query,
            self._skin_tone,
            self._store.recents_gen("emoji"),
            self._store.recents_gen("kaomoji"),
            self._store.recents_gen("symbol"),
        )
        if not force and self._built_key == key:
            return
        self._built_key = key

        while self._body_lay.count():
            item = self._body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._tiles.clear()
        self._chevrons.clear()

        pal = self._palette
        if query:
            matches = search_emojis(query)
            hdr = QLabel(f"Emoji results ({len(matches)})" if matches else "No matches")
            hdr.setProperty("secHdr", True)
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
                tile = _make_tile(ch, entry.name.title(), 26, False)
                tile.setFixedSize(50, 48)
                tile.clicked.connect(
                    lambda _c=False, v=ch, nm=entry.name: self.insertRequested.emit("emoji", v, nm)
                )
                grid.addWidget(tile, idx // 7, idx % 7)
                self._tiles.append((tile, "emoji", ch, entry.name))
            self._body_lay.addWidget(grid_host)
            self._body_lay.addStretch(1)
            self._focused_idx = 0 if self._tiles else -1
            self._update_focus(ensure_visible=False)
            return

        # 1. Emoji section (2x7)
        self._body_lay.addWidget(self._section_header("Emoji", "emoji"))
        emoji_host = QWidget()
        eg = QGridLayout(emoji_host)
        eg.setContentsMargins(0, 0, 0, 0)
        eg.setHorizontalSpacing(4)
        eg.setVerticalSpacing(4)
        recent_e = [v for v, _ in self._store.list_recents("emoji", limit=14)]
        merged_e: list[str] = []
        for ch in recent_e + list(DEFAULT_RECENT_EMOJIS):
            if ch not in merged_e:
                merged_e.append(ch)
            if len(merged_e) >= 14:
                break
        for idx, ch in enumerate(merged_e):
            tile = _make_tile(ch, ch, 26, False)
            tile.setFixedSize(50, 48)
            tile.clicked.connect(lambda _c=False, v=ch: self.insertRequested.emit("emoji", v, v))
            eg.addWidget(tile, idx // 7, idx % 7)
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
            tile = _make_tile(val, val, 12, True, max_w=120)
            tile.setFixedSize(120, 38)
            tile.clicked.connect(lambda _c=False, v=val: self.insertRequested.emit("kaomoji", v, v))
            kg.addWidget(tile, idx // 3, idx % 3)
            self._tiles.append((tile, "kaomoji", val, val))
        self._body_lay.addWidget(kao_host)

        # 3. Symbols section (2x7)
        self._body_lay.addWidget(self._section_header("Symbols", "symbols"))
        sym_host = QWidget()
        sg = QGridLayout(sym_host)
        sg.setContentsMargins(0, 0, 0, 0)
        sg.setHorizontalSpacing(6)
        sg.setVerticalSpacing(6)
        recent_s = [v for v, _ in self._store.list_recents("symbol", limit=14)]
        merged_s: list[str] = []
        for v in recent_s + list(DEFAULT_RECENT_SYMBOLS):
            if v not in merged_s:
                merged_s.append(v)
            if len(merged_s) >= 14:
                break
        for idx, val in enumerate(merged_s):
            tip = symbol_tooltip(val)
            tile = _make_tile(val, tip, 16, True)
            tile.setFixedSize(48, 46)
            tile.clicked.connect(lambda _c=False, v=val, t=tip: self.insertRequested.emit("symbol", v, t))
            sg.addWidget(tile, idx // 7, idx % 7)
            self._tiles.append((tile, "symbol", val, tip))
        self._body_lay.addWidget(sym_host)

        self._body_lay.addStretch(1)
        self._focused_idx = 0 if self._tiles else -1
        self._update_focus(ensure_visible=False)

    def _on_tone_from_search(self, tone: int) -> None:
        self._skin_tone = tone
        self.skinToneChanged.emit(tone)
        self.rebuild(force=True)

    def _update_focus(self, ensure_visible: bool = True) -> None:
        for i, (tile, _, _, _) in enumerate(self._tiles):
            _set_tile_focused(tile, i == self._focused_idx)
        if ensure_visible and 0 <= self._focused_idx < len(self._tiles):
            self.scroll.ensureWidgetVisible(self._tiles[self._focused_idx][0], 0, 12)

    def move_focus(self, delta: int) -> None:
        if not self._tiles:
            return
        self._focused_idx = max(0, min(len(self._tiles) - 1, self._focused_idx + delta))
        self._update_focus(ensure_visible=True)

    def activate_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._tiles):
            _, kind, val, lbl = self._tiles[self._focused_idx]
            self.insertRequested.emit(kind, val, lbl)
            return True
        return False
