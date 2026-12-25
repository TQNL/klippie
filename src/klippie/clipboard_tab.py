"""Windows 11 26H2 Clipboard tab with fixed-height cards, inline slide-out drawer, and empty state."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .icons import make_icon
from .store import ClipItem
from .theme import ThemePalette

CARD_HEIGHT = 76
DRAWER_TILE_W = 60
DRAWER_GAP = 6


class _CardFaceWidget(QWidget):
    """Paints the fixed-height 76px Win11 clipboard card body (3-line hard-clipped text or aspect-fit thumb)."""

    clicked = pyqtSignal()

    def __init__(self, item: ClipItem, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self._palette = palette
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._pixmap: QPixmap | None = None
        self.setFixedHeight(CARD_HEIGHT)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        if item.is_image:
            thumb_p = item.thumb_path or item.blob_path
            if thumb_p and Path(thumb_p).is_file():
                px = QPixmap(thumb_p)
                if not px.isNull():
                    self._pixmap = px

        # Right-side action buttons: top ···, bottom Pin
        self.more_btn = QPushButton(self)
        self.more_btn.setFixedSize(28, 28)
        self.more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_btn.setToolTip("More options")
        self.more_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.pin_btn = QPushButton(self)
        self.pin_btn.setFixedSize(28, 28)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.apply_theme(palette)

    def set_focused(self, focused: bool) -> None:
        if self._focused != focused:
            self._focused = focused
            self.update()

    def set_pinned(self, pinned: bool) -> None:
        self.item.pinned = pinned
        self._refresh_pin_icon()

    def _refresh_pin_icon(self) -> None:
        pal = self._palette
        if self.item.pinned:
            self.pin_btn.setIcon(make_icon("pin_filled", pal.pin_filled, 15))
            self.pin_btn.setToolTip("Unpin item")
        else:
            self.pin_btn.setIcon(make_icon("pin_outline", pal.text_muted, 15))
            self.pin_btn.setToolTip("Pin item")
        self.pin_btn.setIconSize(QSize(15, 15))

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        btn_qss = (
            f"QPushButton {{ background: transparent; border: none; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {'rgba(255,255,255,20)' if palette.is_dark else 'rgba(0,0,0,12)'}; }}"
            f"QPushButton:pressed {{ background: {'rgba(255,255,255,30)' if palette.is_dark else 'rgba(0,0,0,20)'}; }}"
        )
        self.more_btn.setStyleSheet(btn_qss)
        self.more_btn.setIcon(make_icon("more", palette.text_muted, 15))
        self.more_btn.setIconSize(QSize(15, 15))
        self.pin_btn.setStyleSheet(btn_qss)
        self._refresh_pin_icon()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        rx = self.width() - 34
        self.more_btn.move(rx, 8)
        self.pin_btn.move(rx, CARD_HEIGHT - 36)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        pal = self._palette

        bg = pal.card_pressed if self._pressed else (pal.card_hover if self._hovered else pal.card_bg)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setBrush(QColor(bg))
        if self._focused:
            p.setPen(QPen(QColor(pal.focus_ring), 2.0))
            p.drawRoundedRect(QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0), 4.0, 4.0)
        else:
            p.setPen(QPen(QColor(pal.card_border), 1.0))
            p.drawRoundedRect(rect, 4.0, 4.0)

        content_right = self.width() - 40
        if self.item.is_image and self._pixmap is not None:
            # Win11: 4px padding, aspect-fit up to 68px tall, 4px rounded corners, left-aligned
            pad = 4
            max_h = CARD_HEIGHT - 2 * pad
            max_w = max(24, content_right - pad - 4)
            pw, ph = self._pixmap.width(), self._pixmap.height()
            if pw > 0 and ph > 0:
                scale = min(max_h / ph, max_w / pw)
                dw = max(12, int(round(pw * scale)))
                dh = max(12, int(round(ph * scale)))
                dy = (CARD_HEIGHT - dh) // 2
                target = QRectF(pad, dy, dw, dh)
                clip = QPainterPath()
                clip.addRoundedRect(target, 4.0, 4.0)
                p.save()
                p.setClipPath(clip)
                p.fillRect(target, QColor(pal.thumb_backing))
                p.drawPixmap(target, self._pixmap, QRectF(0, 0, pw, ph))
                p.restore()
        else:
            # Win11: max 3 lines, hard-clipped (no ellipsis), 13.5px regular, top-aligned
            font = QFont("Noto Sans", 10)
            font.setPixelSize(13)
            p.setFont(font)
            p.setPen(QColor(pal.text))
            fm = QFontMetrics(font)
            line_h = max(19, fm.lineSpacing())
            avail_w = max(20, content_right - 14)
            lines = _wrap_three_lines_hard_clip(self.item.preview_text, fm, avail_w)
            y = 10
            p.save()
            p.setClipRect(QRect(12, 8, avail_w, CARD_HEIGHT - 16))
            for line in lines[:3]:
                p.drawText(QRect(12, y, avail_w, line_h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
                y += line_h
            p.restore()

        p.end()


def _wrap_three_lines_hard_clip(text: str, fm: QFontMetrics, max_w: int) -> list[str]:
    """Word/char wrap up to 3 lines, hard-clipping overflow on line 3 without ellipsis (matches Win11)."""
    out: list[str] = []
    for raw_line in text.split("\n"):
        if len(out) >= 3:
            break
        if not raw_line:
            out.append("")
            continue
        rem = raw_line
        while rem and len(out) < 3:
            if fm.horizontalAdvance(rem) <= max_w:
                out.append(rem)
                rem = ""
                break
            if len(out) == 2:
                # Line 3: hard clip at max_w with no ellipsis
                out.append(rem)
                break
            # Find split point
            lo, hi = 1, len(rem)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if fm.horizontalAdvance(rem[:mid]) <= max_w:
                    lo = mid
                else:
                    hi = mid - 1
            split = lo
            space = rem.rfind(" ", 0, split + 1)
            if space > 0:
                out.append(rem[:space])
                rem = rem[space + 1 :]
            else:
                out.append(rem[:split])
                rem = rem[split:]
    return out


class ClipCard(QWidget):
    """Clipboard item row with animated Win11 inline horizontal slide-out action drawer (···)."""

    pasteRequested = pyqtSignal(int, bool)  # (item_id, plain_only)
    pinToggled = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)
    drawerOpened = pyqtSignal(object)  # self

    def __init__(self, item: ClipItem, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self._palette = palette
        self._drawer_open = False
        self._slide_offset = 0.0
        self.setFixedHeight(CARD_HEIGHT)

        self._drawer_buttons: list[QPushButton] = []
        if item.is_html:
            btn_plain = QPushButton(self)
            btn_plain.setToolTip("Paste as Text")
            btn_plain.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_plain.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn_plain.clicked.connect(lambda: self.pasteRequested.emit(self.item.id, True))
            self._drawer_buttons.append(btn_plain)

        btn_del = QPushButton(self)
        btn_del.setToolTip("Delete")
        btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_del.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_del.clicked.connect(lambda: self.deleteRequested.emit(self.item.id))
        self._drawer_buttons.append(btn_del)

        self.face = _CardFaceWidget(item, palette, self)
        self.face.clicked.connect(self._on_face_clicked)
        self.face.more_btn.clicked.connect(self.toggle_drawer)
        self.face.pin_btn.clicked.connect(lambda: self.pinToggled.emit(self.item.id))

        self._anim = QPropertyAnimation(self, b"slideOffset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.apply_theme(palette)

    @property
    def _drawer_total_width(self) -> int:
        n = len(self._drawer_buttons)
        return n * DRAWER_TILE_W + n * DRAWER_GAP

    def _get_slide(self) -> float:
        return self._slide_offset

    def _set_slide(self, val: float) -> None:
        self._slide_offset = float(val)
        self._layout_children()

    slideOffset = pyqtProperty(float, fget=_get_slide, fset=_set_slide)

    def _layout_children(self) -> None:
        w = self.width()
        off = int(round(self._slide_offset))
        self.face.setGeometry(-off, 0, w, CARD_HEIGHT)
        n = len(self._drawer_buttons)
        start_x = w - off + DRAWER_GAP
        for idx, btn in enumerate(self._drawer_buttons):
            bx = start_x + idx * (DRAWER_TILE_W + DRAWER_GAP)
            btn.setGeometry(bx, 0, DRAWER_TILE_W, CARD_HEIGHT)
            btn.setVisible(off > 2)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_children()

    def _on_face_clicked(self) -> None:
        if self._drawer_open:
            self.set_drawer_open(False)
            return
        self.pasteRequested.emit(self.item.id, False)

    def toggle_drawer(self) -> None:
        self.set_drawer_open(not self._drawer_open)

    def set_drawer_open(self, opened: bool, animate: bool = True) -> None:
        if self._drawer_open == opened:
            return
        self._drawer_open = opened
        if opened:
            self.drawerOpened.emit(self)
        target = float(self._drawer_total_width) if opened else 0.0
        self._anim.stop()
        if animate:
            self._anim.setStartValue(self._slide_offset)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._set_slide(target)

    def set_focused(self, focused: bool) -> None:
        self.face.set_focused(focused)

    def set_pinned(self, pinned: bool) -> None:
        self.face.set_pinned(pinned)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.face.apply_theme(palette)
        tile_qss = (
            f"QPushButton {{"
            f"  background: {palette.card_bg};"
            f"  border: 1px solid {palette.card_border};"
            f"  border-radius: 4px;"
            f"}}"
            f"QPushButton:hover {{ background: {palette.card_hover}; }}"
            f"QPushButton:pressed {{ background: {palette.card_pressed}; }}"
        )
        for btn in self._drawer_buttons:
            btn.setStyleSheet(tile_qss)
            icon_name = "paste_as_text" if btn.toolTip() == "Paste as Text" else "trash"
            btn.setIcon(make_icon(icon_name, palette.text, 18))
            btn.setIconSize(QSize(18, 18))


class ClipboardTab(QWidget):
    """Scrollable Windows 11 Clipboard history view (header + Clear all + cards / empty state)."""

    pasteRequested = pyqtSignal(int, bool)  # (item_id, plain_only)
    pinToggled = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)
    clearAllRequested = pyqtSignal()

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._cards: list[ClipCard] = []
        self._focused_idx = 0
        self._open_drawer_card: ClipCard | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll)

        self._container = QWidget()
        self._vbox = QVBoxLayout(self._container)
        self._vbox.setContentsMargins(16, 6, 16, 14)
        self._vbox.setSpacing(10)

        # Scrollable sub-header: "Clipboard" + dynamic "Clear all"
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 4)
        self.title_lbl = QLabel("Clipboard")
        hdr.addWidget(self.title_lbl)
        hdr.addStretch(1)
        self.clear_btn = QPushButton("Clear all")
        self.clear_btn.setFixedHeight(28)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_btn.clicked.connect(self.clearAllRequested.emit)
        hdr.addWidget(self.clear_btn)
        self._vbox.addLayout(hdr)

        # Cards container
        self._cards_host = QWidget()
        self._cards_layout = QVBoxLayout(self._cards_host)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(10)
        self._vbox.addWidget(self._cards_host)

        # Empty state (Win11: centered "Nothing here" + 2-line subtitle, no icon)
        self._empty_box = QWidget()
        ev = QVBoxLayout(self._empty_box)
        ev.setContentsMargins(16, 64, 16, 20)
        ev.setSpacing(6)
        self._empty_title = QLabel("Nothing here")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_sub = QLabel(
            "You'll see your clipboard history here once\nyou've copied something."
        )
        self._empty_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_sub.setWordWrap(True)
        ev.addWidget(self._empty_title)
        ev.addWidget(self._empty_sub)
        self._vbox.addWidget(self._empty_box)

        self._vbox.addStretch(1)
        self.scroll.setWidget(self._container)
        self.apply_theme(palette)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.scroll.setStyleSheet(
            f"QScrollArea {{ background: transparent; border: none; }}"
            f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 1px 2px 1px; }}"
            f"QScrollBar::handle:vertical {{ background: {palette.scrollbar}; border-radius: 2px; min-height: 28px; }}"
            f"QScrollBar::handle:vertical:hover {{ background: {palette.scrollbar_hover}; }}"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}"
            f"QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )
        self._container.setStyleSheet("background: transparent;")
        self.title_lbl.setStyleSheet(
            f"color: {palette.text}; font-size: 16px; font-weight: 400; background: transparent;"
        )
        self.clear_btn.setStyleSheet(
            f"QPushButton {{"
            f"  background: {palette.button_bg};"
            f"  color: {palette.text};"
            f"  border: 1px solid {palette.button_border};"
            f"  border-radius: 4px;"
            f"  padding: 0px 12px;"
            f"  font-size: 12.5px;"
            f"}}"
            f"QPushButton:hover {{ background: {palette.button_hover}; }}"
            f"QPushButton:pressed {{ background: {palette.button_pressed}; }}"
        )
        self._empty_title.setStyleSheet(
            f"color: {palette.text}; font-size: 14px; font-weight: 600; background: transparent;"
        )
        self._empty_sub.setStyleSheet(
            f"color: {palette.text_muted}; font-size: 13px; background: transparent;"
        )
        for card in self._cards:
            card.apply_theme(palette)

    def set_items(self, items: list[ClipItem], reset_focus: bool = True) -> None:
        self._open_drawer_card = None
        while self._cards_layout.count():
            child = self._cards_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._cards.clear()

        unpinned = sum(1 for it in items if not it.pinned)
        self.clear_btn.setVisible(unpinned > 0)

        if not items:
            self._cards_host.setVisible(False)
            self._empty_box.setVisible(True)
            self._focused_idx = -1
            self.scroll.verticalScrollBar().setValue(0)
            return

        self._empty_box.setVisible(False)
        self._cards_host.setVisible(True)

        for it in items:
            card = ClipCard(it, self._palette, self._cards_host)
            card.pasteRequested.connect(self.pasteRequested.emit)
            card.pinToggled.connect(self.pinToggled.emit)
            card.deleteRequested.connect(self.deleteRequested.emit)
            card.drawerOpened.connect(self._on_drawer_opened)
            self._cards_layout.addWidget(card)
            self._cards.append(card)

        if reset_focus or self._focused_idx < 0 or self._focused_idx >= len(self._cards):
            self._focused_idx = 0
            self._update_focus_rings(ensure_visible=False)
            self.scroll.verticalScrollBar().setValue(0)
        else:
            self._update_focus_rings(ensure_visible=True)

    def _on_drawer_opened(self, card: ClipCard) -> None:
        if self._open_drawer_card is not None and self._open_drawer_card is not card:
            try:
                self._open_drawer_card.set_drawer_open(False)
            except RuntimeError:
                pass
        self._open_drawer_card = card

    def _update_focus_rings(self, ensure_visible: bool = True) -> None:
        for i, card in enumerate(self._cards):
            card.set_focused(i == self._focused_idx)
        if ensure_visible and 0 <= self._focused_idx < len(self._cards):
            self.scroll.ensureWidgetVisible(self._cards[self._focused_idx], 0, 16)

    def update_card_pin(self, item_id: int, pinned: bool, unpinned_remaining: int) -> None:
        for card in self._cards:
            if card.item.id == item_id:
                card.set_pinned(pinned)
                break
        self.clear_btn.setVisible(unpinned_remaining > 0)

    def has_items(self) -> bool:
        return bool(self._cards)

    def move_focus(self, delta: int) -> None:
        if not self._cards:
            return
        self._focused_idx = max(0, min(len(self._cards) - 1, self._focused_idx + delta))
        self._update_focus_rings()

    def activate_focused(self, plain_only: bool = False) -> bool:
        if 0 <= self._focused_idx < len(self._cards):
            card = self._cards[self._focused_idx]
            self.pasteRequested.emit(card.item.id, plain_only and card.item.is_html)
            return True
        return False

    def delete_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._cards):
            card = self._cards[self._focused_idx]
            self.deleteRequested.emit(card.item.id)
            return True
        return False

    def toggle_pin_focused(self) -> bool:
        if 0 <= self._focused_idx < len(self._cards):
            card = self._cards[self._focused_idx]
            self.pinToggled.emit(card.item.id)
            return True
        return False

    def reset_scroll(self) -> None:
        self.scroll.verticalScrollBar().setValue(0)
        if self._cards:
            self._focused_idx = 0
            self._update_focus_rings()
