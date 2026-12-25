"""Klippie floating 420x480 crisp architectural panel (centered spawn, smooth Wayland drag, fast cached tabs)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
import subprocess

from PyQt6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QColor, QDesktopServices, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QWheelEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .catalogs import EMOJI_CATEGORIES, KAOMOJI_CATEGORIES, SYMBOL_CATEGORIES
from .clipboard_tab import ClipboardTab, evict_thumb_cache
from .config import load_config, save_config
from .icons import make_badge_pixmap, make_icon
from .picker_tabs import EmojiTab, HomeTab, KaomojiTab, SymbolsTab
from .placement import LAYER_SHELL, _clamp_point, compute_spawn_position
from .store import ClipboardStore
from .theme import ThemePalette, current_palette

PANEL_W = 420
PANEL_H = 480
SHADOW_PAD = 12

_TAB_SUBTITLES: dict[str, str] = {
    "clipboard": "Clipboard",
    "home": "Recent",
    "emoji": "Emoji",
    "kaomoji": "Kaomoji",
    "symbols": "Symbols",
}


class _TabButton(QPushButton):
    """Sharp top/category tab button with crisp 2px rectangular accent underline when active."""

    def __init__(self, tooltip: str, palette: ThemePalette, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._palette = palette
        self._active = False
        self._hovered = False
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pal = self._palette
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*pal.tab_active_wash))
            p.drawRoundedRect(QRectF(2, 3, self.width() - 4, self.height() - 3), 2.0, 2.0)
        elif self._hovered:
            bg = QColor(255, 255, 255, 16) if pal.is_dark else QColor(0, 0, 0, 10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(2, 3, self.width() - 4, self.height() - 3), 2.0, 2.0)
        p.end()
        super().paintEvent(event)
        if self._active:
            p2 = QPainter(self)
            p2.setPen(Qt.PenStyle.NoPen)
            p2.setBrush(QColor(pal.accent))
            bar_w = min(28.0, max(18.0, self.width() * 0.42))
            bar_h = 2.5
            px = (self.width() - bar_w) / 2.0
            py = self.height() - bar_h
            p2.drawRect(QRectF(px, py, bar_w, bar_h))
            p2.end()


class _HorizScrollArea(QScrollArea):
    """Horizontal category strip that translates vertical mouse-wheel ticks into smooth left/right scroll."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y() or event.angleDelta().x()
        bar = self.horizontalScrollBar()
        if bar is not None and delta:
            bar.setValue(bar.value() - int(delta * 0.5))
            event.accept()
            return
        super().wheelEvent(event)


class KlippiePanel(QWidget):
    """Crisp 420x480 offline Clipboard & Input Panel (Clipboard, Home, Emoji, Kaomoji, Symbols)."""

    pasteClipRequested = pyqtSignal(int, bool)  # (item_id, plain_only)
    insertTextRequested = pyqtSignal(str, str, str)  # (kind, value, label)
    panelDismissed = pyqtSignal()

    def __init__(self, store: ClipboardStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._palette = current_palette()
        self._skin_tone = int(load_config().get("skin_tone", 0))
        self._active_tab = "clipboard"
        self._last_pos = QPoint(100, 100)
        self._avail_rect = QRect(0, 0, 1920, 1080)
        self._drag_press_local: QPoint | None = None
        self._dismiss_armed = False
        self._suppress_auto_dismiss = False

        self.setWindowTitle("Klippie")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(PANEL_W + 2 * SHADOW_PAD, PANEL_H + 2 * SHADOW_PAD)

        self._deactivate_timer = QTimer(self)
        self._deactivate_timer.setSingleShot(True)
        self._deactivate_timer.setInterval(150)
        self._deactivate_timer.timeout.connect(self._on_deactivate_timeout)

        self._arm_timer = QTimer(self)
        self._arm_timer.setSingleShot(True)
        self._arm_timer.setInterval(220)
        self._arm_timer.timeout.connect(self._arm_auto_dismiss)

        root_lay = QVBoxLayout(self)
        root_lay.setContentsMargins(SHADOW_PAD, SHADOW_PAD, SHADOW_PAD, SHADOW_PAD)
        root_lay.setSpacing(0)

        self._surface = QWidget(self)
        self._surface.setFixedSize(PANEL_W, PANEL_H)
        self._surface.setStyleSheet("background: transparent;")
        root_lay.addWidget(self._surface)

        sv = QVBoxLayout(self._surface)
        sv.setContentsMargins(1, 1, 1, 1)
        sv.setSpacing(0)

        # 1. Top Header Bar (38 px): Klippie mark + "Klippie" + active view subtitle + × (full drag surface)
        self._header = QWidget(self._surface)
        self._header.setFixedHeight(38)
        self._header.setCursor(Qt.CursorShape.SizeAllCursor)
        self._header.installEventFilter(self)
        hl = QHBoxLayout(self._header)
        hl.setContentsMargins(14, 4, 8, 0)
        hl.setSpacing(7)

        self._brand_ico = QLabel(self._header)
        self._brand_ico.setFixedSize(18, 18)
        hl.addWidget(self._brand_ico)

        self._header_title = QLabel("Klippie")
        hl.addWidget(self._header_title)

        self._header_sep = QLabel("·")
        hl.addWidget(self._header_sep)

        self._header_sub = QLabel("Clipboard")
        hl.addWidget(self._header_sub)

        hl.addStretch(1)

        self._close_btn = QPushButton(self._header)
        self._close_btn.setFixedSize(28, 28)
        self._close_btn.setToolTip("Close (Esc)")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_btn.clicked.connect(self.dismiss)
        hl.addWidget(self._close_btn)
        sv.addWidget(self._header)

        # 2. Persistent 5-tab Top Nav Bar (40 px) + crisp 1 px hairline divider (always visible in all views)
        self._top_tabs_bar = QWidget(self._surface)
        self._top_tabs_bar.setFixedHeight(40)
        tl = QHBoxLayout(self._top_tabs_bar)
        tl.setContentsMargins(10, 0, 10, 0)
        tl.setSpacing(4)
        self._top_tab_btns: dict[str, _TabButton] = {}
        tab_specs = (
            ("clipboard", "Clipboard history (Win+V)", "tab_clipboard"),
            ("home", "Recently used (Win+.)", "tab_home"),
            ("emoji", "Emoji", "tab_emoji"),
            ("kaomoji", "Kaomoji", "tab_kaomoji"),
            ("symbols", "Symbols", "tab_symbols"),
        )
        for tid, tip, icon_name in tab_specs:
            btn = _TabButton(tip, self._palette, parent=self._top_tabs_bar)
            btn.setFixedHeight(38)
            btn.setProperty("icon_name", icon_name)
            btn.clicked.connect(lambda _c=False, t=tid: self.switch_tab(t))
            tl.addWidget(btn, 1)
            self._top_tab_btns[tid] = btn
        sv.addWidget(self._top_tabs_bar)

        self._nav_divider = QWidget(self._surface)
        self._nav_divider.setFixedHeight(1)
        sv.addWidget(self._nav_divider)

        # 2b. Contextual Category Sub-Nav Strip (34 px + 1 px divider; shown on Emoji / Kaomoji / Symbols only)
        self._subnav_wrap = QWidget(self._surface)
        snv = QVBoxLayout(self._subnav_wrap)
        snv.setContentsMargins(0, 0, 0, 0)
        snv.setSpacing(0)

        self._subnav_stack = QStackedWidget(self._subnav_wrap)
        self._subnav_stack.setFixedHeight(34)
        snv.addWidget(self._subnav_stack)

        self._subnav_divider = QWidget(self._subnav_wrap)
        self._subnav_divider.setFixedHeight(1)
        snv.addWidget(self._subnav_divider)

        # Emoji category icons (7 equal slots matching the 7-column emoji grid)
        self._emoji_nav = QWidget()
        el = QHBoxLayout(self._emoji_nav)
        el.setContentsMargins(10, 0, 10, 0)
        el.setSpacing(2)
        self._emoji_cat_btns: dict[str, _TabButton] = {}
        for cid, label, icon_name in EMOJI_CATEGORIES:
            btn = _TabButton(label, self._palette, parent=self._emoji_nav)
            btn.setFixedHeight(32)
            btn.setProperty("icon_name", icon_name)
            btn.clicked.connect(lambda _c=False, c=cid: self._select_emoji_cat(c))
            el.addWidget(btn, 1)
            self._emoji_cat_btns[cid] = btn
        self._subnav_stack.addWidget(self._emoji_nav)

        # Scrollable text sub-navs (Kaomoji & Symbols) with bidirectional < > buttons
        self._kaomoji_nav, self._kaomoji_cat_btns, self._kaomoji_scroll = (
            self._build_text_subnav(
                [(cid, title) for cid, title, _ in KAOMOJI_CATEGORIES],
                self._select_kaomoji_cat,
            )
        )
        self._subnav_stack.addWidget(self._kaomoji_nav)

        self._symbols_nav, self._symbols_cat_btns, self._symbols_scroll = (
            self._build_text_subnav(
                [(cid, title) for cid, title, _ in SYMBOL_CATEGORIES],
                self._select_symbol_cat,
            )
        )
        self._subnav_stack.addWidget(self._symbols_nav)

        self._subnav_wrap.setVisible(False)
        sv.addWidget(self._subnav_wrap)

        # 3. Main Content Stack (Home, Emoji, Kaomoji, Symbols are lazy-populated on first visit!)
        self._content_stack = QStackedWidget(self._surface)
        sv.addWidget(self._content_stack, 1)

        self.home_tab = HomeTab(store, self._skin_tone, self._palette, self._content_stack)
        self.home_tab.insertRequested.connect(self.insertTextRequested.emit)
        self.home_tab.openTabRequested.connect(self.switch_tab)
        self.home_tab.skinToneChanged.connect(self._on_skin_tone_changed)

        self.emoji_tab = EmojiTab(store, self._skin_tone, self._palette, self._content_stack)
        self.emoji_tab.insertRequested.connect(
            lambda ch, nm: self.insertTextRequested.emit("emoji", ch, nm)
        )
        self.emoji_tab.skinToneChanged.connect(self._on_skin_tone_changed)

        self.kaomoji_tab = KaomojiTab(store, self._palette, self._content_stack)
        self.kaomoji_tab.insertRequested.connect(
            lambda val, tip: self.insertTextRequested.emit("kaomoji", val, tip)
        )

        self.symbols_tab = SymbolsTab(store, self._palette, self._content_stack)
        self.symbols_tab.insertRequested.connect(
            lambda val, tip: self.insertTextRequested.emit("symbol", val, tip)
        )

        self.clipboard_tab = ClipboardTab(self._palette, self._content_stack)
        self.clipboard_tab.pasteRequested.connect(self.pasteClipRequested.emit)
        self.clipboard_tab.pinToggled.connect(self._on_pin_toggled)
        self.clipboard_tab.deleteRequested.connect(self._on_delete_item)
        self.clipboard_tab.clearAllRequested.connect(self._on_clear_all)
        self.clipboard_tab.editSaved.connect(self._on_edit_saved)
        self.clipboard_tab.openTargetRequested.connect(self._on_open_target)
        self.clipboard_tab.saveImageRequested.connect(self._on_save_image)
        self.clipboard_tab.saveQrRequested.connect(self._on_save_qr)

        self._tab_widgets = {
            "home": self.home_tab,
            "emoji": self.emoji_tab,
            "kaomoji": self.kaomoji_tab,
            "symbols": self.symbols_tab,
            "clipboard": self.clipboard_tab,
        }
        self._tab_themed: dict[str, bool] = {
            tid: self._palette.is_dark for tid in self._tab_widgets
        }
        for w in self._tab_widgets.values():
            self._content_stack.addWidget(w)

        self._apply_theme()
        self.switch_tab("clipboard")

    def _build_text_subnav(
        self, cats: list[tuple[str, str]], on_select
    ) -> tuple[QWidget, dict[str, _TabButton], QScrollArea]:
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 1, 8, 1)
        lay.setSpacing(2)

        prev_btn = QPushButton(bar)
        prev_btn.setFixedSize(20, 26)
        prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        prev_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        prev_btn.setToolTip("Scroll left")
        prev_btn.setProperty("scroll_chevron", "left")
        prev_btn.setVisible(False)
        lay.addWidget(prev_btn)

        scroll = _HorizScrollArea(bar)
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        il = QHBoxLayout(inner)
        il.setContentsMargins(2, 0, 2, 0)
        il.setSpacing(6)
        btns: dict[str, _TabButton] = {}
        for cid, title in cats:
            if cid == "recent":
                btn = _TabButton("Recent", self._palette, parent=inner)
                btn.setFixedSize(32, 30)
                btn.setProperty("icon_name", "cat_recent")
            else:
                btn = _TabButton(title, self._palette, text=title, parent=inner)
                btn.setFixedHeight(30)
                btn.setProperty("text_cat", True)
            btn.clicked.connect(lambda _c=False, c=cid: on_select(c))
            il.addWidget(btn)
            btns[cid] = btn
        il.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        next_btn = QPushButton(bar)
        next_btn.setFixedSize(20, 26)
        next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        next_btn.setToolTip("Scroll right")
        next_btn.setProperty("scroll_chevron", "right")
        lay.addWidget(next_btn)

        hbar = scroll.horizontalScrollBar()

        def _sync_chevrons(_v: int = 0) -> None:
            prev_btn.setVisible(hbar.value() > 0)
            next_btn.setVisible(hbar.value() < hbar.maximum() or hbar.maximum() == 0)

        hbar.valueChanged.connect(_sync_chevrons)
        hbar.rangeChanged.connect(lambda _a, _b: _sync_chevrons())
        prev_btn.clicked.connect(lambda: hbar.setValue(max(0, hbar.value() - 120)))
        next_btn.clicked.connect(lambda: hbar.setValue(hbar.value() + 120))
        return bar, btns, scroll

    @property
    def active_tab(self) -> str:
        return self._active_tab

    def refresh_theme(self) -> None:
        pal = current_palette()
        if pal != self._palette:
            self._palette = pal
            self._apply_theme()

    def _sync_top_tab_icons(self) -> None:
        pal = self._palette
        for tid, btn in self._top_tab_btns.items():
            is_active = tid == self._active_tab
            btn.set_active(is_active)
            iname = btn.property("icon_name")
            ico_size = 20 if iname == "tab_kaomoji" else 18
            color = pal.accent if is_active else pal.text_muted
            btn.setIcon(make_icon(iname, color, ico_size))
            btn.setIconSize(QSize(ico_size, ico_size))

    def _sync_subnav_icons(self, btn_map: dict[str, _TabButton], active_cid: str | None = None) -> None:
        pal = self._palette
        for cid, btn in btn_map.items():
            if active_cid is not None:
                btn.set_active(cid == active_cid)
            is_active = btn._active
            iname = btn.property("icon_name")
            if iname:
                ico_size = 17 if btn_map is self._emoji_cat_btns else 16
                btn.setIcon(make_icon(iname, pal.accent if is_active else pal.text_muted, ico_size))
                btn.setIconSize(QSize(ico_size, ico_size))
            else:
                color = pal.accent if is_active else pal.text
                weight = "600" if is_active else "400"
                btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; border: none; color: {color};"
                    f" font-size: 12.5px; font-weight: {weight}; padding: 0px 6px; }}"
                )

    def _apply_theme(self) -> None:
        pal = self._palette
        self._brand_ico.setPixmap(make_badge_pixmap(pal.accent, pal.badge_fg, 18))
        self._header_title.setStyleSheet(
            f"color: {pal.text}; font-size: 13px; font-weight: 600; background: transparent;"
        )
        self._header_sep.setStyleSheet(
            f"color: {pal.text_muted}; font-size: 13px; background: transparent;"
        )
        self._header_sub.setStyleSheet(
            f"color: {pal.text_muted}; font-size: 12.5px; font-weight: 400; background: transparent;"
        )
        self._nav_divider.setStyleSheet(f"background: {pal.divider};")
        self._subnav_divider.setStyleSheet(f"background: {pal.divider};")

        hover_bg = "rgba(255,255,255,18)" if pal.is_dark else "rgba(0,0,0,10)"
        press_bg = "rgba(255,255,255,28)" if pal.is_dark else "rgba(0,0,0,18)"
        self._close_btn.setIcon(make_icon("close", pal.text_muted, 12))
        self._close_btn.setIconSize(QSize(12, 12))
        self._close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 2px; }}"
            f"QPushButton:hover {{ background: {hover_bg}; }}"
            f"QPushButton:pressed {{ background: {press_bg}; }}"
        )

        for _tid, btn in self._top_tab_btns.items():
            btn.set_palette(pal)
        self._sync_top_tab_icons()

        for _cid, btn in self._emoji_cat_btns.items():
            btn.set_palette(pal)
        self._sync_subnav_icons(self._emoji_cat_btns)

        for bar, btn_map in (
            (self._kaomoji_nav, self._kaomoji_cat_btns),
            (self._symbols_nav, self._symbols_cat_btns),
        ):
            for _cid, btn in btn_map.items():
                btn.set_palette(pal)
            self._sync_subnav_icons(btn_map)
            for child in bar.findChildren(QPushButton):
                side = child.property("scroll_chevron")
                if side:
                    ico = "chevron_left" if side == "left" else "chevron_right"
                    child.setIcon(make_icon(ico, pal.text_muted, 11))
                    child.setIconSize(QSize(11, 11))
                    child.setStyleSheet(
                        f"QPushButton {{ background: {pal.button_bg}; border: 1px solid {pal.button_border}; border-radius: 2px; }}"
                        f"QPushButton:hover {{ background: {pal.button_hover}; }}"
                    )

        # Only re-theme the currently visible tab now; hidden tabs update lazily on switch_tab()
        active_w = self._tab_widgets.get(self._active_tab)
        if active_w is not None and self._tab_themed.get(self._active_tab) != pal.is_dark:
            active_w.apply_theme(pal)
            self._tab_themed[self._active_tab] = pal.is_dark
        self.update()

    def switch_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_widgets:
            tab_id = "clipboard"
        self._active_tab = tab_id
        self._header_sub.setText(_TAB_SUBTITLES.get(tab_id, "Clipboard"))
        tab_w = self._tab_widgets[tab_id]
        if self._tab_themed.get(tab_id) != self._palette.is_dark:
            tab_w.apply_theme(self._palette)
            self._tab_themed[tab_id] = self._palette.is_dark
        self._content_stack.setCurrentWidget(tab_w)
        self._sync_top_tab_icons()

        if tab_id in ("home", "clipboard"):
            self._subnav_wrap.setVisible(False)
        elif tab_id == "emoji":
            self._subnav_wrap.setVisible(True)
            self._subnav_stack.setCurrentIndex(0)
            self._select_emoji_cat("recent")
        elif tab_id == "kaomoji":
            self._subnav_wrap.setVisible(True)
            self._subnav_stack.setCurrentIndex(1)
            self._select_kaomoji_cat("recent")
        elif tab_id == "symbols":
            self._subnav_wrap.setVisible(True)
            self._subnav_stack.setCurrentIndex(2)
            self._select_symbol_cat("recent")

        if tab_id == "clipboard":
            self.clipboard_tab.close_overlay()
            self.clipboard_tab.set_filter_visible(False)
            self.clipboard_tab.sync_from_store(self._store, reset_focus=True)
            self.setFocus()
        elif tab_id == "home":
            self.home_tab.search_bar.clear_silent()
            self.home_tab.rebuild(force=False)
            self.home_tab.search_bar.edit.setFocus()
        elif tab_id == "emoji":
            self.emoji_tab.search_bar.clear_silent()
            self.emoji_tab.rebuild(force=False)
            self.emoji_tab.search_bar.edit.setFocus()
        elif tab_id == "kaomoji":
            self.kaomoji_tab.ensure_built_and_sync()
            self.setFocus()
        elif tab_id == "symbols":
            self.symbols_tab.ensure_built_and_sync()
            self.setFocus()

    def _select_emoji_cat(self, cid: str) -> None:
        self._sync_subnav_icons(self._emoji_cat_btns, cid)
        self.emoji_tab.set_category(cid)
        self.emoji_tab.search_bar.edit.setFocus()

    def _select_kaomoji_cat(self, cid: str) -> None:
        self._sync_subnav_icons(self._kaomoji_cat_btns, cid)
        self.kaomoji_tab.scroll_to_category(cid)

    def _select_symbol_cat(self, cid: str) -> None:
        self._sync_subnav_icons(self._symbols_cat_btns, cid)
        self.symbols_tab.scroll_to_category(cid)

    def _on_skin_tone_changed(self, tone: int) -> None:
        self._skin_tone = tone
        cfg = load_config()
        cfg["skin_tone"] = tone
        save_config(cfg)
        self.home_tab.set_skin_tone(tone)
        self.emoji_tab.set_skin_tone(tone)

    # --- Clipboard Store Actions ---

    def reload_clipboard(self, reset_focus: bool = False, force: bool = False) -> None:
        self.clipboard_tab.sync_from_store(self._store, reset_focus=reset_focus, force=force)

    def _on_pin_toggled(self, item_id: int) -> None:
        new_pinned = self._store.toggle_pin(item_id)
        if new_pinned is not None:
            self.clipboard_tab.update_card_pin(
                item_id, new_pinned, self._store.unpinned_count(), self._store.history_gen
            )

    def _on_delete_item(self, item_id: int) -> None:
        it = self._store.get_item(item_id)
        if self._store.delete_item(item_id):
            if it and it.thumb_path:
                evict_thumb_cache(it.thumb_path)
            self.reload_clipboard(reset_focus=False)

    def _on_clear_all(self) -> None:
        if self._store.clear_unpinned() > 0:
            evict_thumb_cache(None)
            self.reload_clipboard(reset_focus=True)

    def _on_edit_saved(self, item_id: int, new_text: str) -> None:
        if self._store.update_text(item_id, new_text) is not None:
            self.reload_clipboard(reset_focus=False)
        self.setFocus()

    def _on_open_target(self, target: str) -> None:
        self.dismiss()
        if not target:
            return
        if shutil.which("systemd-run") and shutil.which("xdg-open"):
            try:
                subprocess.Popen(
                    ["systemd-run", "--user", "--no-block", "--", "xdg-open", target],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except OSError:
                pass
        url = QUrl.fromLocalFile(target) if target.startswith("/") else QUrl(target)
        QDesktopServices.openUrl(url)

    def _on_save_image(self, item_id: int) -> None:
        item = self._store.get_item(item_id)
        if item is None or not item.is_image or not item.blob_path:
            return
        src = Path(item.blob_path)
        if not src.is_file():
            return
        ext = src.suffix or ".png"
        pictures = Path.home() / "Pictures"
        base_dir = pictures if pictures.is_dir() else Path.home()
        default_name = str(base_dir / f"klippie-{datetime.now().strftime('%Y%m%d-%H%M%S')}{ext}")
        self.dismiss()
        QTimer.singleShot(30, lambda: self._run_save_bytes_dialog(src, default_name))

    def _run_save_bytes_dialog(self, src: Path, default_name: str) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            None,
            "Save Clipboard Image",
            default_name,
            "Images (*.png *.jpg *.jpeg *.webp *.bmp);;All Files (*)",
        )
        if dest:
            try:
                out = Path(dest)
                tmp = out.with_suffix(out.suffix + ".tmp")
                tmp.write_bytes(src.read_bytes())
                tmp.replace(out)
            except OSError:
                pass

    def _on_save_qr(self, pixmap: QPixmap) -> None:
        if pixmap is None or pixmap.isNull():
            return
        pictures = Path.home() / "Pictures"
        base_dir = pictures if pictures.is_dir() else Path.home()
        default_name = str(base_dir / f"klippie-qr-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        self.dismiss()
        QTimer.singleShot(30, lambda px=pixmap, dn=default_name: self._run_save_pixmap_dialog(px, dn))

    def _run_save_pixmap_dialog(self, pixmap: QPixmap, default_name: str) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            None,
            "Save QR Code",
            default_name,
            "PNG Image (*.png);;All Files (*)",
        )
        if dest:
            pixmap.save(dest, "PNG")

    # --- Positioning, Show, Re-show, Smooth Wayland Drag & Auto-Dismiss ---

    def open_at_smart_position(self, tab_id: str) -> None:
        self.refresh_theme()
        self.switch_tab(tab_id)
        pos, avail = compute_spawn_position(PANEL_W, PANEL_H)
        self._avail_rect = avail
        self._last_pos = pos
        self._show_at(pos)

    def reopen_at_last_position(self) -> None:
        self.refresh_theme()
        if self._active_tab == "home":
            self.home_tab.rebuild(force=False)
        elif self._active_tab == "emoji":
            self.emoji_tab.rebuild(force=False)
        elif self._active_tab == "kaomoji":
            self.kaomoji_tab.ensure_built_and_sync()
        elif self._active_tab == "symbols":
            self.symbols_tab.ensure_built_and_sync()
        self._show_at(self._last_pos)

    def _show_at(self, pos: QPoint) -> None:
        self._deactivate_timer.stop()
        self._arm_timer.stop()
        self._dismiss_armed = False
        self._suppress_auto_dismiss = False

        self.winId()
        mx = max(0, pos.x() - SHADOW_PAD)
        my = max(0, pos.y() - SHADOW_PAD)
        if LAYER_SHELL.enabled:
            LAYER_SHELL.configure(self, mx, my)
        else:
            self.move(mx, my)

        self.show()
        self.raise_()
        self.activateWindow()
        if self._active_tab == "home":
            self.home_tab.search_bar.edit.setFocus()
        elif self._active_tab == "emoji":
            self.emoji_tab.search_bar.edit.setFocus()
        else:
            self.setFocus()

        self._arm_timer.start()

    def _arm_auto_dismiss(self) -> None:
        if self.isVisible() and not self._suppress_auto_dismiss:
            self._dismiss_armed = True

    def hide_temporarily_for_insert(self) -> None:
        self._suppress_auto_dismiss = True
        self._deactivate_timer.stop()
        self._arm_timer.stop()
        self._dismiss_armed = False
        self.hide()

    def dismiss(self) -> None:
        self._deactivate_timer.stop()
        self._arm_timer.stop()
        self._dismiss_armed = False
        self._drag_press_local = None
        self.clipboard_tab.close_overlay()
        self.clipboard_tab.close_open_drawer()
        if self.isVisible():
            self.hide()
            self.panelDismissed.emit()

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.dismiss()

    def _on_deactivate_timeout(self) -> None:
        if (
            self._suppress_auto_dismiss
            or not self._dismiss_armed
            or not self.isVisible()
            or self._drag_press_local is not None
        ):
            return
        if self.isActiveWindow():
            return
        app = QApplication.instance()
        if app is not None:
            if app.activePopupWidget() is not None:
                return
            if app.applicationState() == Qt.ApplicationState.ApplicationActive and app.activeWindow() is not None:
                return
        self.dismiss()

    def changeEvent(self, event: QEvent) -> None:
        et = event.type()
        if et == QEvent.Type.WindowActivate:
            self._deactivate_timer.stop()
            if self.isVisible() and not self._suppress_auto_dismiss:
                self._dismiss_armed = True
        elif et in (QEvent.Type.ActivationChange, QEvent.Type.WindowDeactivate):
            if self.isActiveWindow():
                self._deactivate_timer.stop()
            elif (
                self._dismiss_armed
                and not self._suppress_auto_dismiss
                and self._drag_press_local is None
            ):
                self._deactivate_timer.start()
        super().changeEvent(event)

    def eventFilter(self, obj, event: QEvent) -> bool:
        if obj is self._header:
            if event.type() == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    self._drag_press_local = event.position().toPoint()
                    return True
            elif event.type() == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
                if self._drag_press_local is not None:
                    # Surface-local incremental delta avoids Wayland globalPosition feedback jitter
                    delta = event.position().toPoint() - self._drag_press_local
                    if delta.x() != 0 or delta.y() != 0:
                        new_pos = _clamp_point(
                            self._last_pos.x() + delta.x(),
                            self._last_pos.y() + delta.y(),
                            PANEL_W,
                            PANEL_H,
                            self._avail_rect,
                            margin=4,
                        )
                        self._last_pos = new_pos
                        mx = max(0, new_pos.x() - SHADOW_PAD)
                        my = max(0, new_pos.y() - SHADOW_PAD)
                        if LAYER_SHELL.enabled:
                            LAYER_SHELL.set_margins(self, mx, my)
                        else:
                            self.move(mx, my)
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                self._drag_press_local = None
        return super().eventFilter(obj, event)

    # --- Keyboard Navigation ---

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key.Key_Escape:
            if self._active_tab == "clipboard":
                if self.clipboard_tab.close_overlay():
                    self.setFocus()
                    event.accept()
                    return
                if self.clipboard_tab.close_open_drawer():
                    event.accept()
                    return
                if self.clipboard_tab.is_filter_visible:
                    self.clipboard_tab.set_filter_visible(False)
                    self.setFocus()
                    event.accept()
                    return
            self.dismiss()
            event.accept()
            return

        if self._active_tab == "clipboard":
            if self.clipboard_tab.is_overlay_open:
                super().keyPressEvent(event)
                return
            if key == Qt.Key.Key_F and (mods & Qt.KeyboardModifier.ControlModifier):
                self.clipboard_tab.set_filter_visible(not self.clipboard_tab.is_filter_visible)
                event.accept()
                return
            if key == Qt.Key.Key_Down:
                self.clipboard_tab.move_focus(1)
                event.accept()
                return
            if key == Qt.Key.Key_Up:
                self.clipboard_tab.move_focus(-1)
                event.accept()
                return
            if key == Qt.Key.Key_Right:
                self.clipboard_tab.open_focused_drawer()
                event.accept()
                return
            if key == Qt.Key.Key_Left:
                self.clipboard_tab.close_open_drawer()
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                plain_only = bool(mods & Qt.KeyboardModifier.ShiftModifier)
                self.clipboard_tab.activate_focused(plain_only=plain_only)
                event.accept()
                return
            if key == Qt.Key.Key_Delete:
                self.clipboard_tab.delete_focused()
                event.accept()
                return
            if key == Qt.Key.Key_P and (mods & Qt.KeyboardModifier.ControlModifier):
                self.clipboard_tab.toggle_pin_focused()
                event.accept()
                return

        elif self._active_tab == "home":
            if key == Qt.Key.Key_Right:
                self.home_tab.move_focus(1)
                event.accept()
                return
            if key == Qt.Key.Key_Left:
                self.home_tab.move_focus(-1)
                event.accept()
                return
            if key == Qt.Key.Key_Down:
                self.home_tab.move_focus(7)
                event.accept()
                return
            if key == Qt.Key.Key_Up:
                self.home_tab.move_focus(-7)
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.home_tab.activate_focused()
                event.accept()
                return

        elif self._active_tab == "emoji":
            if key == Qt.Key.Key_Right:
                self.emoji_tab.move_focus(1)
                event.accept()
                return
            if key == Qt.Key.Key_Left:
                self.emoji_tab.move_focus(-1)
                event.accept()
                return
            if key == Qt.Key.Key_Down:
                self.emoji_tab.move_focus(7)
                event.accept()
                return
            if key == Qt.Key.Key_Up:
                self.emoji_tab.move_focus(-7)
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.emoji_tab.activate_focused()
                event.accept()
                return

        elif self._active_tab == "kaomoji":
            if key == Qt.Key.Key_Right:
                self.kaomoji_tab.move_focus(1)
                event.accept()
                return
            if key == Qt.Key.Key_Left:
                self.kaomoji_tab.move_focus(-1)
                event.accept()
                return
            if key == Qt.Key.Key_Down:
                self.kaomoji_tab.move_focus(3)
                event.accept()
                return
            if key == Qt.Key.Key_Up:
                self.kaomoji_tab.move_focus(-3)
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.kaomoji_tab.activate_focused()
                event.accept()
                return

        elif self._active_tab == "symbols":
            if key == Qt.Key.Key_Right:
                self.symbols_tab.move_focus(1)
                event.accept()
                return
            if key == Qt.Key.Key_Left:
                self.symbols_tab.move_focus(-1)
                event.accept()
                return
            if key == Qt.Key.Key_Down:
                self.symbols_tab.move_focus(7)
                event.accept()
                return
            if key == Qt.Key.Key_Up:
                self.symbols_tab.move_focus(-7)
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.symbols_tab.activate_focused()
                event.accept()
                return

        super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pal = self._palette

        base_rect = QRectF(SHADOW_PAD, SHADOW_PAD, PANEL_W, PANEL_H)
        for i in range(5, 0, -1):
            alpha = int(pal.shadow_alpha * (1.0 - i / 6.5) * 0.25)
            shadow_r = base_rect.adjusted(-i * 1.2, -i * 0.6 + 2.0, i * 1.2, i * 1.6 + 2.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, max(2, alpha)))
            p.drawRoundedRect(shadow_r, 4.0 + i * 0.5, 4.0 + i * 0.5)

        p.setBrush(QColor(pal.window_bg))
        p.setPen(QPen(QColor(pal.window_border), 1.0))
        p.drawRoundedRect(base_rect.adjusted(0.5, 0.5, -0.5, -0.5), 4.0, 4.0)
        p.end()
