"""Smart Windows 11 placement (AT-SPI caret -> cursor -> bottom-right) & KDE LayerShellQt positioning."""

from __future__ import annotations

import ctypes
import os
import threading
from typing import Any

from PyQt6 import sip
from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtGui import QCursor, QGuiApplication
from PyQt6.QtWidgets import QWidget

from .config import load_config

# LayerShellQt::Window enum values (verified against libLayerShellQtInterface.so.6)
ANCHOR_TOP = 1
ANCHOR_BOTTOM = 2
ANCHOR_LEFT = 4
ANCHOR_RIGHT = 8
LAYER_TOP = 2
LAYER_OVERLAY = 3
KB_NONE = 0
KB_EXCLUSIVE = 1
KB_ON_DEMAND = 2


class _QMargins(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int),
        ("top", ctypes.c_int),
        ("right", ctypes.c_int),
        ("bottom", ctypes.c_int),
    ]


class _LayerShellBridge:
    def __init__(self) -> None:
        self._lib: ctypes.CDLL | None = None
        self.enabled = False
        try:
            lib = ctypes.CDLL("libLayerShellQtInterface.so.6")
            lib._ZN12LayerShellQt5Shell13useLayerShellEv.argtypes = []
            lib._ZN12LayerShellQt5Shell13useLayerShellEv.restype = None

            lib._ZN12LayerShellQt6Window3getEP7QWindow.argtypes = [ctypes.c_void_p]
            lib._ZN12LayerShellQt6Window3getEP7QWindow.restype = ctypes.c_void_p

            lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE.restype = None

            lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE.restype = None

            lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_QMargins),
            ]
            lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins.restype = None

            lib._ZN12LayerShellQt6Window16setExclusiveZoneEi.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib._ZN12LayerShellQt6Window16setExclusiveZoneEi.restype = None

            lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
            ]
            lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE.restype = None

            lib._ZN12LayerShellQt6Window17setActivateOnShowEb.argtypes = [ctypes.c_void_p, ctypes.c_bool]
            lib._ZN12LayerShellQt6Window17setActivateOnShowEb.restype = None

            self._lib = lib
        except Exception:
            self._lib = None

    def use_layer_shell(self) -> bool:
        if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "xcb", "minimal"):
            return False
        if not os.environ.get("WAYLAND_DISPLAY"):
            return False
        if self._lib is None:
            return False
        try:
            self._lib._ZN12LayerShellQt5Shell13useLayerShellEv()
            self.enabled = True
            return True
        except Exception:
            return False

    def configure(self, widget: QWidget, x: int, y: int) -> bool:
        if not self.enabled or self._lib is None:
            return False
        wh = widget.windowHandle()
        if wh is None:
            return False
        try:
            qwin_ptr = sip.unwrapinstance(wh)
            lwin = self._lib._ZN12LayerShellQt6Window3getEP7QWindow(qwin_ptr)
            if not lwin:
                return False
            self._lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE(lwin, LAYER_OVERLAY)
            self._lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE(
                lwin, ANCHOR_TOP | ANCHOR_LEFT
            )
            self._lib._ZN12LayerShellQt6Window16setExclusiveZoneEi(lwin, 0)
            self._lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE(
                lwin, KB_ON_DEMAND
            )
            self._lib._ZN12LayerShellQt6Window17setActivateOnShowEb(lwin, True)
            margins = _QMargins(int(x), int(y), 0, 0)
            self._lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins(lwin, ctypes.byref(margins))
            return True
        except Exception:
            return False

    def set_margins(self, widget: QWidget, x: int, y: int) -> bool:
        if not self.enabled or self._lib is None:
            return False
        wh = widget.windowHandle()
        if wh is None:
            return False
        try:
            qwin_ptr = sip.unwrapinstance(wh)
            lwin = self._lib._ZN12LayerShellQt6Window3getEP7QWindow(qwin_ptr)
            if not lwin:
                return False
            margins = _QMargins(int(x), int(y), 0, 0)
            self._lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins(lwin, ctypes.byref(margins))
            return True
        except Exception:
            return False


LAYER_SHELL = _LayerShellBridge()


def _query_atspi_caret_rect(timeout_s: float = 0.06) -> tuple[int, int, int, int] | None:
    """Best-effort fast AT-SPI lookup for focused editable caret bounds (x, y, w, h)."""
    if not load_config().get("use_atspi_caret", True):
        return None
    result: list[tuple[int, int, int, int] | None] = [None]

    def _worker() -> None:
        try:
            import gi

            gi.require_version("Atspi", "2.0")
            from gi.repository import Atspi

            desktop = Atspi.get_desktop(0)
            count = desktop.get_child_count()
            for i in range(count):
                app = desktop.get_child_at_index(i)
                if app is None:
                    continue
                if not app.get_state_set().contains(Atspi.StateType.ACTIVE):
                    # Walk active windows only
                    win_found = False
                    for j in range(min(app.get_child_count(), 8)):
                        w = app.get_child_at_index(j)
                        if w and w.get_state_set().contains(Atspi.StateType.ACTIVE):
                            win_found = True
                            focused = _find_focused_text(w, Atspi, depth=0)
                            if focused is not None:
                                result[0] = focused
                                return
                    if not win_found:
                        continue
                else:
                    focused = _find_focused_text(app, Atspi, depth=0)
                    if focused is not None:
                        result[0] = focused
                        return
        except Exception:
            pass

    t = threading.Thread(target=_worker, daemon=True, name="klippie-atspi")
    t.start()
    t.join(timeout=timeout_s)
    return result[0]


def _find_focused_text(node: Any, Atspi: Any, depth: int) -> tuple[int, int, int, int] | None:
    if node is None or depth > 10:
        return None
    try:
        st = node.get_state_set()
        if st.contains(Atspi.StateType.FOCUSED) and st.contains(Atspi.StateType.EDITABLE):
            ti = node.get_text_iface()
            if ti is not None:
                offset = max(0, ti.get_caret_offset())
                ext = ti.get_character_extents(offset, Atspi.CoordType.SCREEN)
                if ext.width >= 0 and ext.height > 0 and (ext.x > 0 or ext.y > 0):
                    return (int(ext.x), int(ext.y), int(ext.width), int(ext.height))
                # Fallback to widget bounding box if caret extents unavailable
                ci = node.get_component_iface()
                if ci is not None:
                    box = ci.get_extents(Atspi.CoordType.SCREEN)
                    if box.width > 0 and box.height > 0:
                        return (int(box.x), int(box.y), int(box.width), min(int(box.height), 32))
        n_children = min(node.get_child_count(), 40)
        for i in range(n_children):
            found = _find_focused_text(node.get_child_at_index(i), Atspi, depth + 1)
            if found is not None:
                return found
    except Exception:
        return None
    return None


def compute_spawn_position(panel_w: int, panel_h: int) -> tuple[QPoint, QRect]:
    """Compute clamped logical (x, y) on active screen: AT-SPI caret -> cursor -> bottom-right."""
    cursor = QCursor.pos()
    screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
    avail = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)

    margin = 6
    # Tier 1: Focused text caret via AT-SPI
    caret = _query_atspi_caret_rect(timeout_s=0.06)
    if caret is not None:
        cx, cy, _cw, ch = caret
        x = cx
        y = cy + ch + 4
        if y + panel_h > avail.bottom() - margin:
            y = cy - panel_h - 4
        return _clamp_point(x, y, panel_w, panel_h, avail, margin), avail

    # Tier 2: Near live mouse cursor when available (Wayland reports (0,0) when unknown)
    if (cursor.x() > avail.left() + 4 or cursor.y() > avail.top() + 4) and avail.contains(cursor):
        x = cursor.x() + 12
        y = cursor.y() + 12
        if x + panel_w > avail.right() - margin:
            x = cursor.x() - panel_w - 12
        if y + panel_h > avail.bottom() - margin:
            y = cursor.y() - panel_h - 12
        return _clamp_point(x, y, panel_w, panel_h, avail, margin), avail

    # Tier 3: Windows 11 default bottom-right above taskbar
    x = avail.right() - panel_w - 8
    y = avail.bottom() - panel_h - 8
    return _clamp_point(x, y, panel_w, panel_h, avail, margin), avail


def _clamp_point(x: int, y: int, w: int, h: int, avail: QRect, margin: int = 6) -> QPoint:
    min_x = avail.left() + margin
    min_y = avail.top() + margin
    max_x = max(min_x, avail.right() - w - margin)
    max_y = max(min_y, avail.bottom() - h - margin)
    return QPoint(max(min_x, min(x, max_x)), max(min_y, min(y, max_y)))
