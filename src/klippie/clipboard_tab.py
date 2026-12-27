"""Clipboard tab with golden-ratio embedded action tiles, vertical dots drawer, inline QR & editor, and Ctrl+F filter."""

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
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .icons import make_icon
from .qrcode_util import make_qr_pixmap
from .store import ClipItem, ClipboardStore, extract_action_target
from .theme import ThemePalette

CARD_HEIGHT = 82
CARD_RADIUS = 10.0

# Concentric golden-ratio right-side tiles embedded inside the card (70 / 43 = 1.628 ≈ φ)
TILE_INSET = 6
TILE_H = CARD_HEIGHT - 2 * TILE_INSET  # 70 px
TILE_W = 43
DOTS_W = 22
TILE_GAP = 5
TILE_RADIUS = 5.0

DRAWER_TILE_W = 58
DRAWER_GAP = 5

_THUMB_CACHE: dict[str, QPixmap] = {}


def _load_thumb_cached(path_str: str | None) -> QPixmap | None:
    if not path_str:
        return None
    cached = _THUMB_CACHE.get(path_str)
    if cached is not None:
        return cached
    if Path(path_str).is_file():
        px = QPixmap(path_str)
        if not px.isNull():
            if len(_THUMB_CACHE) > 64:
                _THUMB_CACHE.clear()
            _THUMB_CACHE[path_str] = px
            return px
    return None


def evict_thumb_cache(path_str: str | None = None) -> None:
    if path_str is None:
        _THUMB_CACHE.clear()
    else:
        _THUMB_CACHE.pop(path_str, None)


def _repolish(w: QWidget) -> None:
    st = w.style()
    if st is not None:
        st.unpolish(w)
        st.polish(w)
    w.update()


class _CardFaceWidget(QWidget):
    """Paints the 82px rounded clipboard card with embedded golden-ratio Trash (red), Pin (blue), and vertical ⋮ (grey) tiles."""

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
            self._pixmap = _load_thumb_cached(item.thumb_path or item.blob_path)
            fmt = (item.mime_type.split("/")[-1] or "PNG").upper()
            self.setToolTip(f"{item.width} × {item.height} {fmt} · {item.human_size()}")
        elif item.is_html:
            self.setToolTip("Formatted text · Click to paste, or ⋮ → Plain")

        self.trash_btn = QPushButton(self)
        self.trash_btn.setProperty("actionTile", "trash")
        self.trash_btn.setFixedSize(TILE_W, TILE_H)
        self.trash_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trash_btn.setToolTip("Delete (Del)")
        self.trash_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.pin_btn = QPushButton(self)
        self.pin_btn.setProperty("actionTile", "pin")
        self.pin_btn.setFixedSize(TILE_W, TILE_H)
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.more_btn = QPushButton(self)
        self.more_btn.setProperty("actionTile", "dots")
        self.more_btn.setFixedSize(DOTS_W, TILE_H)
        self.more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_btn.setToolTip("More actions (→)")
        self.more_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.apply_theme(palette)

    def set_focused(self, focused: bool) -> None:
        if self._focused != focused:
            self._focused = focused
            self.update()

    def set_pinned(self, pinned: bool) -> None:
        self.item.pinned = pinned
        self._refresh_pin_state()

    def _refresh_pin_state(self) -> None:
        pal = self._palette
        self.pin_btn.setProperty("pinned", bool(self.item.pinned))
        if self.item.pinned:
            self.pin_btn.setIcon(make_icon("pin_filled", pal.pin_tile_fg, 17))
            self.pin_btn.setToolTip("Unpin item (Ctrl+P)")
        else:
            self.pin_btn.setIcon(make_icon("pin_outline", pal.pin_tile_fg, 17))
            self.pin_btn.setToolTip("Pin item (Ctrl+P)")
        self.pin_btn.setIconSize(QSize(17, 17))
        _repolish(self.pin_btn)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.trash_btn.setIcon(make_icon("trash", palette.trash_tile_fg, 17))
        self.trash_btn.setIconSize(QSize(17, 17))
        self.more_btn.setIcon(make_icon("more_vert", palette.dots_tile_fg, 16))
        self.more_btn.setIconSize(QSize(16, 16))
        self._refresh_pin_state()
        self.update()

    def _right_tiles_left_edge(self) -> int:
        return self.width() - TILE_INSET - DOTS_W - TILE_GAP - TILE_W - TILE_GAP - TILE_W

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        x_dots = self.width() - TILE_INSET - DOTS_W
        x_pin = x_dots - TILE_GAP - TILE_W
        x_trash = x_pin - TILE_GAP - TILE_W
        self.trash_btn.move(x_trash, TILE_INSET)
        self.pin_btn.move(x_pin, TILE_INSET)
        self.more_btn.move(x_dots, TILE_INSET)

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

        if self._pressed:
            bg = pal.card_pressed
        elif self._hovered:
            bg = pal.card_hover
        else:
            bg = pal.card_bg
        p.setBrush(QColor(bg))
        if self._focused:
            p.setPen(QPen(QColor(pal.focus_ring), 2.0))
            p.drawRoundedRect(
                QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0),
                CARD_RADIUS,
                CARD_RADIUS,
            )
        else:
            p.setPen(QPen(QColor(pal.card_border), 1.0))
            p.drawRoundedRect(
                QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0),
                CARD_RADIUS,
                CARD_RADIUS,
            )

        content_right = self._right_tiles_left_edge() - 10
        if self.item.is_image and self._pixmap is not None:
            pad = TILE_INSET
            max_h = TILE_H
            max_w = max(24, content_right - pad)
            pw, ph = self._pixmap.width(), self._pixmap.height()
            if pw > 0 and ph > 0:
                scale = min(max_h / ph, max_w / pw)
                dw = max(12, int(round(pw * scale)))
                dh = max(12, int(round(ph * scale)))
                dy = (CARD_HEIGHT - dh) // 2
                target = QRectF(pad, dy, dw, dh)
                clip = QPainterPath()
                clip.addRoundedRect(target, TILE_RADIUS, TILE_RADIUS)
                p.save()
                p.setClipPath(clip)
                p.fillRect(target, QColor(pal.thumb_backing))
                p.drawPixmap(target, self._pixmap, QRectF(0, 0, pw, ph))
                p.restore()
        else:
            font = QFont("Noto Sans", 10)
            font.setPixelSize(13)
            p.setFont(font)
            p.setPen(QColor(pal.text))
            fm = QFontMetrics(font)
            line_h = max(20, fm.lineSpacing())
            avail_w = max(20, content_right - 12)
            lines = _wrap_three_lines_elided(self.item.preview_text, fm, avail_w)
            y = 11
            p.save()
            p.setClipRect(QRect(12, 9, avail_w + 2, CARD_HEIGHT - 18))
            for line in lines[:3]:
                p.drawText(
                    QRect(12, y, avail_w, line_h),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    line,
                )
                y += line_h
            p.restore()

        p.end()


def _elide_with_dots(text: str, fm: QFontMetrics, max_w: int) -> str:
    """Truncate text cleanly so `prefix + '...'` fits strictly within max_w."""
    dots = "..."
    s = text.rstrip()
    if fm.horizontalAdvance(s + dots) <= max_w:
        return s + dots
    lo, hi = 0, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fm.horizontalAdvance(s[:mid].rstrip() + dots) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    prefix = s[:lo].rstrip()
    # Avoid awkward 1-2 character orphaned word fragments before '...'
    last_sp = prefix.rfind(" ")
    if last_sp > 0 and len(prefix) - last_sp - 1 <= 2:
        prefix = prefix[:last_sp].rstrip()
    return prefix + dots


def _wrap_three_lines_elided(text: str, fm: QFontMetrics, max_w: int) -> list[str]:
    """Word/char wrap up to 3 lines with clean '...' ellipsis whenever text overflows."""
    out: list[str] = []
    raw_lines = text.split("\n")
    overflowed = False

    for idx, raw_line in enumerate(raw_lines):
        if len(out) >= 3:
            if any(ln.strip() for ln in raw_lines[idx:]):
                overflowed = True
            break
        if not raw_line.strip():
            # Skip blank lines on slot 3 if real content follows so we don't render an orphan '...'
            if len(out) == 2 and any(ln.strip() for ln in raw_lines[idx + 1 :]):
                continue
            out.append("")
            continue
        rem = raw_line
        while rem and len(out) < 3:
            if fm.horizontalAdvance(rem) <= max_w:
                out.append(rem)
                rem = ""
                break
            if len(out) == 2:
                out.append(_elide_with_dots(rem, fm, max_w))
                rem = ""
                overflowed = False
                break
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
        if rem and len(out) >= 3:
            overflowed = True
            break

    if overflowed and len(out) == 3 and not out[2].endswith("..."):
        out[2] = _elide_with_dots(out[2], fm, max_w)
    return out


class ClipCard(QWidget):
    """Clipboard row with direct Trash/Pin/⋮ tiles and animated slide-out drawer for extra actions."""

    pasteRequested = pyqtSignal(int, bool)  # (item_id, plain_only)
    pinToggled = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)
    qrRequested = pyqtSignal(int)
    editRequested = pyqtSignal(int)
    openTargetRequested = pyqtSignal(str)
    saveImageRequested = pyqtSignal(int)
    drawerOpened = pyqtSignal(object)

    def __init__(self, item: ClipItem, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self._palette = palette
        self._drawer_open = False
        self._slide_offset = 0.0
        self.setFixedHeight(CARD_HEIGHT)

        self._drawer_buttons: list[tuple[QToolButton, str]] = []
        if item.is_image:
            self._add_drawer_action(
                "Save", "save", "Save Image…",
                lambda: self._run_drawer_action(lambda: self.saveImageRequested.emit(self.item.id)),
            )
            if item.blob_path:
                bp = item.blob_path
                self._add_drawer_action(
                    "Open", "open_image", "Open Image",
                    lambda p=bp: self._run_drawer_action(lambda: self.openTargetRequested.emit(p)),
                )
        else:
            self._add_drawer_action(
                "QR", "qr_code", "Show QR Code",
                lambda: self._run_drawer_action(lambda: self.qrRequested.emit(self.item.id)),
            )
            self._add_drawer_action(
                "Edit", "edit", "Edit Contents",
                lambda: self._run_drawer_action(lambda: self.editRequested.emit(self.item.id)),
            )
            target = extract_action_target(item.plain_text or item.preview_text)
            if target is not None:
                t_kind, t_val = target
                tip = f"Open URL: {t_val[:80]}" if t_kind == "url" else f"Open Path: {t_val[:80]}"
                self._add_drawer_action(
                    "Open", "open_url", tip,
                    lambda v=t_val: self._run_drawer_action(lambda: self.openTargetRequested.emit(v)),
                )
            if item.is_html:
                self._add_drawer_action(
                    "Plain", "paste_as_text", "Paste as Text",
                    lambda: self._run_drawer_action(lambda: self.pasteRequested.emit(self.item.id, True)),
                )

        self.face = _CardFaceWidget(item, palette, self)
        self.face.clicked.connect(self._on_face_clicked)
        self.face.trash_btn.clicked.connect(lambda: self.deleteRequested.emit(self.item.id))
        self.face.pin_btn.clicked.connect(lambda: self.pinToggled.emit(self.item.id))
        self.face.more_btn.clicked.connect(self.toggle_drawer)

        self._anim = QPropertyAnimation(self, b"slideOffset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.apply_theme(palette)

    def _add_drawer_action(self, label: str, icon_name: str, tooltip: str, handler) -> None:
        btn = QToolButton(self)
        btn.setText(label)
        btn.setToolTip(tooltip)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        btn.setProperty("drawerTile", True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.clicked.connect(lambda _checked=False, fn=handler: fn())
        btn.setVisible(False)
        self._drawer_buttons.append((btn, icon_name))

    def _run_drawer_action(self, fn) -> None:
        self.set_drawer_open(False, animate=False)
        fn()

    @property
    def is_drawer_open(self) -> bool:
        return self._drawer_open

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
        start_x = w - off + DRAWER_GAP
        for idx, (btn, _icon_name) in enumerate(self._drawer_buttons):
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
        for btn, icon_name in self._drawer_buttons:
            btn.setIcon(make_icon(icon_name, palette.text, 18))
            btn.setIconSize(QSize(18, 18))


class _QrOverlayView(QWidget):
    """Inline scannable QR code view inside the Clipboard tab (zero external popups)."""

    backRequested = pyqtSignal()
    saveQrRequested = pyqtSignal(object)  # QPixmap

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._pixmap: QPixmap | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 14)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self._back_btn = QPushButton()
        self._back_btn.setFixedSize(28, 28)
        self._back_btn.setToolTip("Back to Clipboard (Esc)")
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._back_btn.clicked.connect(self.backRequested.emit)
        hdr.addWidget(self._back_btn)

        self._title = QLabel("QR Code")
        hdr.addWidget(self._title)
        hdr.addStretch(1)

        self._save_btn = QPushButton("Save PNG")
        self._save_btn.setFixedHeight(28)
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._save_btn.clicked.connect(self._on_save)
        hdr.addWidget(self._save_btn)
        lay.addLayout(hdr)

        lay.addStretch(1)

        self._frame = QWidget()
        self._frame.setObjectName("qrFrame")
        self._frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        fl = QVBoxLayout(self._frame)
        fl.setContentsMargins(10, 10, 10, 10)
        self._qr_lbl = QLabel()
        self._qr_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fl.addWidget(self._qr_lbl)
        lay.addWidget(self._frame, 0, Qt.AlignmentFlag.AlignHCenter)

        self._preview_lbl = QLabel()
        self._preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_lbl.setWordWrap(True)
        self._preview_lbl.setMaximumHeight(44)
        lay.addWidget(self._preview_lbl)

        lay.addStretch(1)
        self.apply_theme(palette)

    def _on_save(self) -> None:
        if self._pixmap is not None and not self._pixmap.isNull():
            self.saveQrRequested.emit(self._pixmap)

    def set_text(self, text: str) -> None:
        px = make_qr_pixmap(text, target_px=216)
        self._pixmap = px
        if px is not None and not px.isNull():
            self._qr_lbl.setPixmap(px)
            self._qr_lbl.setText("")
            self._save_btn.setVisible(True)
        else:
            self._qr_lbl.setPixmap(QPixmap())
            self._qr_lbl.setText("Text is too long to encode as a QR code\n(max ~2,950 UTF-8 bytes).")
            self._save_btn.setVisible(False)
        compact = " ".join(text.split())
        if len(compact) > 96:
            compact = compact[:95] + "…"
        self._preview_lbl.setText(compact)

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self._back_btn.setIcon(make_icon("back", pal.text_muted, 15))
        self._back_btn.setIconSize(QSize(15, 15))
        self._back_btn.setStyleSheet(
            f"QPushButton {{ background: {pal.button_bg}; border: 1px solid {pal.button_border}; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {pal.button_hover}; }}"
        )
        self._title.setStyleSheet(
            f"color: {pal.text}; font-size: 14.5px; font-weight: 600; background: transparent;"
        )
        self._save_btn.setStyleSheet(
            f"QPushButton {{ background: {pal.button_bg}; color: {pal.text}; border: 1px solid {pal.button_border};"
            f" border-radius: 4px; padding: 0px 10px; font-size: 12px; font-weight: 500; }}"
            f"QPushButton:hover {{ background: {pal.button_hover}; }}"
        )
        self._frame.setStyleSheet(
            f"#qrFrame {{ background: #FFFFFF; border: 1px solid {pal.card_border}; border-radius: 8px; }}"
        )
        self._qr_lbl.setStyleSheet("color: #333333; font-size: 12.5px; background: transparent;")
        self._preview_lbl.setStyleSheet(
            f"color: {pal.text_muted}; font-size: 12px; background: transparent;"
        )


class _EditOverlayView(QWidget):
    """Inline text editor view inside the Clipboard tab (Ctrl+Enter to save, Esc to cancel)."""

    backRequested = pyqtSignal()
    saved = pyqtSignal(int, str)

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._item_id = -1

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 14)
        lay.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        self._back_btn = QPushButton()
        self._back_btn.setFixedSize(28, 28)
        self._back_btn.setToolTip("Cancel (Esc)")
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._back_btn.clicked.connect(self.backRequested.emit)
        hdr.addWidget(self._back_btn)

        self._title = QLabel("Edit Contents")
        hdr.addWidget(self._title)
        hdr.addStretch(1)

        self._save_btn = QPushButton("Save")
        self._save_btn.setFixedHeight(28)
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._save_btn.clicked.connect(self._commit)
        hdr.addWidget(self._save_btn)
        lay.addLayout(hdr)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Edit clipboard text…")
        self.editor.installEventFilter(self)
        lay.addWidget(self.editor, 1)

        self._hint = QLabel("Ctrl+Enter to save · Esc to cancel")
        lay.addWidget(self._hint)

        self.apply_theme(palette)

    def load_item(self, item: ClipItem) -> None:
        self._item_id = item.id
        self.editor.setPlainText(item.plain_text if item.plain_text is not None else item.preview_text)
        self.editor.setFocus()
        cur = self.editor.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        self.editor.setTextCursor(cur)

    def _commit(self) -> None:
        txt = self.editor.toPlainText()
        if self._item_id >= 0 and txt.strip():
            self.saved.emit(self._item_id, txt)
        else:
            self.backRequested.emit()

    def eventFilter(self, obj, event: QEvent) -> bool:
        if obj is self.editor and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key == Qt.Key.Key_Escape:
                self.backRequested.emit()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (mods & Qt.KeyboardModifier.ControlModifier):
                self._commit()
                return True
        return super().eventFilter(obj, event)

    def apply_theme(self, pal: ThemePalette) -> None:
        self._palette = pal
        self._back_btn.setIcon(make_icon("back", pal.text_muted, 15))
        self._back_btn.setIconSize(QSize(15, 15))
        self._back_btn.setStyleSheet(
            f"QPushButton {{ background: {pal.button_bg}; border: 1px solid {pal.button_border}; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {pal.button_hover}; }}"
        )
        self._title.setStyleSheet(
            f"color: {pal.text}; font-size: 14.5px; font-weight: 600; background: transparent;"
        )
        self._save_btn.setStyleSheet(
            f"QPushButton {{ background: {pal.accent}; color: {pal.badge_fg}; border: none;"
            f" border-radius: 4px; padding: 0px 14px; font-size: 12px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {pal.accent_hover}; }}"
        )
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background: {pal.input_bg}; color: {pal.text};"
            f" border: 1px solid {pal.input_border}; border-bottom: 2px solid {pal.accent};"
            f" border-radius: 6px; padding: 8px; font-size: 13px; }}"
        )
        self._hint.setStyleSheet(
            f"color: {pal.text_muted}; font-size: 11.5px; background: transparent;"
        )


class ClipboardTab(QWidget):
    """Generation-cached Clipboard history view with embedded Trash/Pin/⋮ tiles, dots drawer, QR & Edit views."""

    pasteRequested = pyqtSignal(int, bool)  # (item_id, plain_only)
    pinToggled = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)
    clearAllRequested = pyqtSignal()
    editSaved = pyqtSignal(int, str)
    openTargetRequested = pyqtSignal(str)
    saveImageRequested = pyqtSignal(int)
    saveQrRequested = pyqtSignal(object)  # QPixmap

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._all_items: list[ClipItem] = []
        self._cards: list[ClipCard] = []
        self._focused_idx = 0
        self._open_drawer_card: ClipCard | None = None
        self._rendered_gen = -1
        self._filter_active = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._view_stack = QStackedWidget(self)
        root.addWidget(self._view_stack, 1)

        # Page 0: Main Clipboard list
        self._list_page = QWidget()
        outer = QVBoxLayout(self._list_page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Optional Ctrl+F filter bar
        self._filter_wrap = QWidget(self._list_page)
        self._filter_wrap.setVisible(False)
        fw = QHBoxLayout(self._filter_wrap)
        fw.setContentsMargins(14, 6, 14, 4)
        self._filter_box = QWidget(self._filter_wrap)
        self._filter_box.setObjectName("clipFilterBox")
        self._filter_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._filter_box.setFixedHeight(32)
        fbl = QHBoxLayout(self._filter_box)
        fbl.setContentsMargins(9, 0, 4, 1)
        fbl.setSpacing(6)
        self._filter_ico = QLabel()
        self._filter_ico.setFixedSize(14, 14)
        fbl.addWidget(self._filter_ico)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter clipboard (Esc to close)")
        self.filter_edit.setFrame(False)
        self.filter_edit.textChanged.connect(self._on_filter_text_changed)
        self.filter_edit.installEventFilter(self)
        fbl.addWidget(self.filter_edit, 1)
        self._filter_close = QPushButton()
        self._filter_close.setFixedSize(22, 22)
        self._filter_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self._filter_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._filter_close.clicked.connect(lambda: self.set_filter_visible(False))
        fbl.addWidget(self._filter_close)
        fw.addWidget(self._filter_box)
        outer.addWidget(self._filter_wrap)

        self.scroll = QScrollArea(self._list_page)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        outer.addWidget(self.scroll, 1)

        self._container = QWidget()
        self._container.setObjectName("clipContainer")
        self._vbox = QVBoxLayout(self._container)
        self._vbox.setContentsMargins(14, 10, 14, 14)
        self._vbox.setSpacing(8)

        # Sub-header: "Clipboard" + search button + dynamic "Clear all"
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 2)
        hdr.setSpacing(6)
        self.title_lbl = QLabel("Clipboard")
        hdr.addWidget(self.title_lbl)
        hdr.addStretch(1)

        self.search_toggle_btn = QPushButton()
        self.search_toggle_btn.setFixedSize(28, 28)
        self.search_toggle_btn.setToolTip("Filter clipboard (Ctrl+F)")
        self.search_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_toggle_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.search_toggle_btn.clicked.connect(lambda: self.set_filter_visible(not self._filter_active))
        hdr.addWidget(self.search_toggle_btn)

        self.clear_btn = QPushButton("Clear all")
        self.clear_btn.setFixedHeight(28)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_btn.clicked.connect(self.clearAllRequested.emit)
        hdr.addWidget(self.clear_btn)
        self._vbox.addLayout(hdr)

        self._cards_host = QWidget()
        self._cards_layout = QVBoxLayout(self._cards_host)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(8)
        self._vbox.addWidget(self._cards_host)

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
        self._view_stack.addWidget(self._list_page)

        # Page 1: Inline QR Code overlay
        self._qr_view = _QrOverlayView(palette, self)
        self._qr_view.backRequested.connect(self.close_overlay)
        self._qr_view.saveQrRequested.connect(self.saveQrRequested.emit)
        self._view_stack.addWidget(self._qr_view)

        # Page 2: Inline Edit Contents overlay
        self._edit_view = _EditOverlayView(palette, self)
        self._edit_view.backRequested.connect(self.close_overlay)
        self._edit_view.saved.connect(self._on_edit_saved)
        self._view_stack.addWidget(self._edit_view)

        self.apply_theme(palette)

    @property
    def is_filter_visible(self) -> bool:
        return self._filter_active

    @property
    def is_overlay_open(self) -> bool:
        return self._view_stack.currentIndex() != 0

    def close_overlay(self) -> bool:
        if self._view_stack.currentIndex() != 0:
            self._view_stack.setCurrentIndex(0)
            return True
        return False

    def show_qr_for_item(self, item_id: int) -> None:
        item = next((it for it in self._all_items if it.id == item_id), None)
        if item is None or item.is_image:
            return
        self._qr_view.set_text(item.plain_text if item.plain_text is not None else item.preview_text)
        self._view_stack.setCurrentWidget(self._qr_view)

    def show_edit_for_item(self, item_id: int) -> None:
        item = next((it for it in self._all_items if it.id == item_id), None)
        if item is None or item.is_image:
            return
        self._edit_view.load_item(item)
        self._view_stack.setCurrentWidget(self._edit_view)

    def _on_edit_saved(self, item_id: int, new_text: str) -> None:
        self._view_stack.setCurrentIndex(0)
        self.editSaved.emit(item_id, new_text)

    def set_filter_visible(self, visible: bool) -> None:
        self._filter_active = visible
        self._filter_wrap.setVisible(visible)
        if visible:
            self.filter_edit.setFocus()
            self.filter_edit.selectAll()
        else:
            had_text = bool(self.filter_edit.text())
            self.filter_edit.blockSignals(True)
            self.filter_edit.clear()
            self.filter_edit.blockSignals(False)
            if had_text:
                self._rebuild_cards(reset_focus=True)

    def _on_filter_text_changed(self, _text: str) -> None:
        self._rebuild_cards(reset_focus=True)

    def eventFilter(self, obj, event: QEvent) -> bool:
        if obj is self.filter_edit and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                self.move_focus(1)
                return True
            if key == Qt.Key.Key_Up:
                self.move_focus(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                plain = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                self.activate_focused(plain_only=plain)
                return True
            if key == Qt.Key.Key_Escape:
                self.set_filter_visible(False)
                return True
        return super().eventFilter(obj, event)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        btn_hover = "rgba(255,255,255,20)" if palette.is_dark else "rgba(0,0,0,12)"
        btn_press = "rgba(255,255,255,30)" if palette.is_dark else "rgba(0,0,0,20)"
        r_in = int(TILE_RADIUS)
        r_out = int(CARD_RADIUS)

        # Single parent stylesheet covers embedded Trash/Pin/⋮ tiles + slide-out drawer buttons
        self.setStyleSheet(
            f"#clipFilterBox {{"
            f"  background: {palette.input_bg};"
            f"  border: 1px solid {palette.input_border};"
            f"  border-bottom: 2px solid {palette.accent};"
            f"  border-radius: 4px;"
            f"}}"
            f"QPushButton[actionTile='trash'] {{"
            f"  background: {palette.trash_tile_bg};"
            f"  border: 1px solid {palette.trash_tile_border};"
            f"  border-radius: {r_in}px;"
            f"}}"
            f"QPushButton[actionTile='trash']:hover {{ background: {palette.trash_tile_hover}; }}"
            f"QPushButton[actionTile='trash']:pressed {{ background: {palette.trash_tile_pressed}; }}"
            f"QPushButton[actionTile='pin'] {{"
            f"  background: {palette.pin_tile_bg};"
            f"  border: 1px solid {palette.pin_tile_border};"
            f"  border-radius: {r_in}px;"
            f"}}"
            f"QPushButton[actionTile='pin']:hover {{ background: {palette.pin_tile_hover}; }}"
            f"QPushButton[actionTile='pin']:pressed {{ background: {palette.pin_tile_pressed}; }}"
            f"QPushButton[actionTile='pin'][pinned='true'] {{"
            f"  background: {palette.pin_tile_active_bg};"
            f"  border: 1.5px solid {palette.pin_tile_fg};"
            f"}}"
            f"QPushButton[actionTile='dots'] {{"
            f"  background: {palette.dots_tile_bg};"
            f"  border: 1px solid {palette.dots_tile_border};"
            f"  border-radius: {r_in}px;"
            f"}}"
            f"QPushButton[actionTile='dots']:hover {{ background: {palette.dots_tile_hover}; }}"
            f"QPushButton[actionTile='dots']:pressed {{ background: {palette.dots_tile_pressed}; }}"
            f"QToolButton[drawerTile='true'] {{"
            f"  background: {palette.card_bg};"
            f"  color: {palette.text};"
            f"  border: 1px solid {palette.card_border};"
            f"  border-radius: {r_out}px;"
            f"  font-size: 10.5px;"
            f"  font-weight: 500;"
            f"  padding-top: 16px;"
            f"  padding-bottom: 12px;"
            f"}}"
            f"QToolButton[drawerTile='true']:hover {{ background: {palette.card_hover}; border-color: {palette.accent}; }}"
            f"QToolButton[drawerTile='true']:pressed {{ background: {palette.card_pressed}; }}"
        )
        self._filter_ico.setPixmap(make_icon("search", palette.text_muted, 14).pixmap(14, 14))
        self.filter_edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {palette.text}; font-size: 13px; border: none; }}"
        )
        self._filter_close.setIcon(make_icon("close", palette.text_muted, 10))
        self._filter_close.setIconSize(QSize(10, 10))
        self._filter_close.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; border-radius: 2px; }}"
            f"QPushButton:hover {{ background: {btn_hover}; }}"
        )

        self.scroll.setStyleSheet(
            f"QScrollArea {{ background: transparent; border: none; }}"
            f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 1px 2px 1px; }}"
            f"QScrollBar::handle:vertical {{ background: {palette.scrollbar}; border-radius: 1px; min-height: 28px; }}"
            f"QScrollBar::handle:vertical:hover {{ background: {palette.scrollbar_hover}; }}"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}"
            f"QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )
        self._container.setStyleSheet("#clipContainer { background: transparent; }")
        self.title_lbl.setStyleSheet(
            f"color: {palette.text}; font-size: 14.5px; font-weight: 600; background: transparent;"
        )
        self.search_toggle_btn.setIcon(make_icon("search", palette.text_muted, 14))
        self.search_toggle_btn.setIconSize(QSize(14, 14))
        self.search_toggle_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid transparent; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {btn_hover}; border-color: {palette.button_border}; }}"
            f"QPushButton:pressed {{ background: {btn_press}; }}"
        )
        self.clear_btn.setStyleSheet(
            f"QPushButton {{"
            f"  background: {palette.button_bg};"
            f"  color: {palette.text};"
            f"  border: 1px solid {palette.button_border};"
            f"  border-radius: 4px;"
            f"  padding: 0px 11px;"
            f"  font-size: 12px;"
            f"  font-weight: 500;"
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
        self._qr_view.apply_theme(palette)
        self._edit_view.apply_theme(palette)
        for card in self._cards:
            card.apply_theme(palette)

    def sync_from_store(self, store: ClipboardStore, reset_focus: bool = True, force: bool = False) -> bool:
        """Fast generation-checked refresh: <0.1ms no-op when history has not changed."""
        gen = store.history_gen
        if not force and gen == self._rendered_gen:
            if reset_focus:
                self.close_overlay()
                self.close_open_drawer()
                self.reset_scroll()
            return False
        self._rendered_gen = gen
        self.set_items(store.list_items(), reset_focus=reset_focus)
        return True

    def set_items(self, items: list[ClipItem], reset_focus: bool = True) -> None:
        self._all_items = list(items)
        self._rebuild_cards(reset_focus=reset_focus)

    def _rebuild_cards(self, reset_focus: bool = True) -> None:
        self._open_drawer_card = None
        while self._cards_layout.count():
            child = self._cards_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._cards.clear()

        unpinned = sum(1 for it in self._all_items if not it.pinned)
        self.clear_btn.setVisible(unpinned > 0)
        self.search_toggle_btn.setVisible(len(self._all_items) > 0)

        q = self.filter_edit.text().strip().lower() if self._filter_active else ""
        visible_items = [it for it in self._all_items if it.matches_filter(q)] if q else self._all_items

        if not visible_items:
            self._cards_host.setVisible(False)
            self._empty_box.setVisible(True)
            if q and self._all_items:
                self._empty_title.setText("No matches")
                self._empty_sub.setText("No clipboard items match your filter.")
            else:
                self._empty_title.setText("Nothing here")
                self._empty_sub.setText("You'll see your clipboard history here once\nyou've copied something.")
            self._focused_idx = -1
            self.scroll.verticalScrollBar().setValue(0)
            return

        self._empty_box.setVisible(False)
        self._cards_host.setVisible(True)

        for it in visible_items:
            card = ClipCard(it, self._palette, self._cards_host)
            card.pasteRequested.connect(self.pasteRequested.emit)
            card.pinToggled.connect(self.pinToggled.emit)
            card.deleteRequested.connect(self.deleteRequested.emit)
            card.qrRequested.connect(self.show_qr_for_item)
            card.editRequested.connect(self.show_edit_for_item)
            card.openTargetRequested.connect(self.openTargetRequested.emit)
            card.saveImageRequested.connect(self.saveImageRequested.emit)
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

    def close_open_drawer(self) -> bool:
        if self._open_drawer_card is not None and self._open_drawer_card.is_drawer_open:
            try:
                self._open_drawer_card.set_drawer_open(False)
            except RuntimeError:
                pass
            self._open_drawer_card = None
            return True
        return False

    def open_focused_drawer(self) -> bool:
        if 0 <= self._focused_idx < len(self._cards):
            self._cards[self._focused_idx].set_drawer_open(True)
            return True
        return False

    def _update_focus_rings(self, ensure_visible: bool = True) -> None:
        for i, card in enumerate(self._cards):
            card.set_focused(i == self._focused_idx)
        if ensure_visible and 0 <= self._focused_idx < len(self._cards):
            self.scroll.ensureWidgetVisible(self._cards[self._focused_idx], 0, 16)

    def update_card_pin(self, item_id: int, pinned: bool, unpinned_remaining: int, new_gen: int) -> None:
        self._rendered_gen = new_gen
        for it in self._all_items:
            if it.id == item_id:
                it.pinned = pinned
                break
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
        self.close_open_drawer()
        self._focused_idx = max(0, min(len(self._cards) - 1, self._focused_idx + delta))
        self._update_focus_rings(ensure_visible=True)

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
            self._update_focus_rings(ensure_visible=False)
