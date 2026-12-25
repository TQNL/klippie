"""Centered active-monitor placement, optional pointer/AT-SPI modes, & KDE LayerShellQt bridge."""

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

            lib._ZN12LayerShellQt6Window19setCloseOnDismissedEb.argtypes = [ctypes.c_void_p, ctypes.c_bool]
            lib._ZN12LayerShellQt6Window19setCloseOnDismissedEb.restype = None

            self._lib = lib
        except Exception:
            self._lib = None

    def use_layer_shell(self) -> bool:
        """Enable per-window LayerShellQt mode without polluting QToolTip/popup shell integration."""
        if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "xcb", "minimal"):
            return False
        if not os.environ.get("WAYLAND_DISPLAY"):
            return False
        if self._lib is None:
            return False
        # Do NOT call LayerShellQt::Shell::useLayerShell() globally: setting
        # QT_WAYLAND_SHELL_INTEGRATION=layer-shell forces Qt tooltips (qtooltip_labelWindow)
        # onto layer-shell instead of xdg_popup, breaking attachPopup and dropping panel focus.
        # LayerShellQt::Window::get(QWindow*) attaches layer-shell strictly to our panel window.
        self.enabled = True
        return True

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
            self._lib._ZN12LayerShellQt6Window19setCloseOnDismissedEb(lwin, False)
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

_X11_LIB: ctypes.CDLL | None = None
_X11_TRIED = False


def _query_x11_pointer_logical() -> QPoint | None:
    """Query live XWayland pointer via libX11 XQueryPointer (~0.5 ms), converted to Qt logical coords."""
    global _X11_LIB, _X11_TRIED
    if not os.environ.get("DISPLAY"):
        return None
    if not _X11_TRIED:
        _X11_TRIED = True
        try:
            lib = ctypes.CDLL("libX11.so.6")
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            lib.XOpenDisplay.restype = ctypes.c_void_p
            lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
            lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            lib.XDefaultRootWindow.restype = ctypes.c_ulong
            lib.XDisplayWidth.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.XDisplayWidth.restype = ctypes.c_int
            lib.XDisplayHeight.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.XDisplayHeight.restype = ctypes.c_int
            lib.XQueryPointer.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint),
            ]
            lib.XQueryPointer.restype = ctypes.c_int
            _X11_LIB = lib
        except Exception:
            _X11_LIB = None

    if _X11_LIB is None:
        return None

    dpy = _X11_LIB.XOpenDisplay(None)
    if not dpy:
        return None
    try:
        root = _X11_LIB.XDefaultRootWindow(dpy)
        rw, cw = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        mask = ctypes.c_uint()
        ok = _X11_LIB.XQueryPointer(
            dpy, root, ctypes.byref(rw), ctypes.byref(cw),
            ctypes.byref(rx), ctypes.byref(ry), ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(mask),
        )
        if not ok:
            return None
        x_w = _X11_LIB.XDisplayWidth(dpy, 0)
        x_h = _X11_LIB.XDisplayHeight(dpy, 0)
        px, py = rx.value, ry.value
    finally:
        _X11_LIB.XCloseDisplay(dpy)

    # Convert XWayland physical pixels to Qt logical pixels using screen bounding ratio
    screens = QGuiApplication.screens()
    if screens and x_w > 0 and x_h > 0:
        union = QRect()
        for sc in screens:
            union = union.united(sc.geometry())
        if union.width() > 0 and union.height() > 0:
            scale_x = x_w / union.width()
            scale_y = x_h / union.height()
            if scale_x > 1.05:
                px = int(round(px / scale_x))
            if scale_y > 1.05:
                py = int(round(py / scale_y))
    return QPoint(px, py)


def _query_atspi_caret_rect(timeout_s: float = 0.03) -> tuple[int, int, int, int] | None:
    """Optional fast AT-SPI lookup for focused editable caret bounds (x, y, w, h)."""
    if not load_config().get("use_atspi_caret", False):
        return None
    result: list[tuple[int, int, int, int] | None] = [None]

    def _worker() -> None:
        try:
            import gi

            gi.require_version("Atspi", "2.0")
            from gi.repository import Atspi

            desktop = Atspi.get_desktop(0)
            for i in range(desktop.get_child_count()):
                app = desktop.get_child_at_index(i)
                if app is None:
                    continue
                for j in range(min(app.get_child_count(), 6)):
                    w = app.get_child_at_index(j)
                    if w and w.get_state_set().contains(Atspi.StateType.ACTIVE):
                        focused = _find_focused_text(w, Atspi, depth=0)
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
    if node is None or depth > 8:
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
        for i in range(min(node.get_child_count(), 25)):
            found = _find_focused_text(node.get_child_at_index(i), Atspi, depth + 1)
            if found is not None:
                return found
    except Exception:
        return None
    return None


def _active_output_screen():
    """Return the active monitor QScreen (via KWin activeOutputName on Wayland, else primaryScreen)."""
    screens = QGuiApplication.screens()
    if len(screens) > 1:
        try:
            from gi.repository import Gio

            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            res = bus.call_sync(
                "org.kde.KWin",
                "/KWin",
                "org.kde.KWin",
                "activeOutputName",
                None,
                None,
                Gio.DBusCallFlags.NONE,
                150,
                None,
            )
            out_name = res.unpack()[0] if res else ""
            if out_name:
                for sc in screens:
                    if sc.name() == out_name:
                        return sc
        except Exception:
            pass
    return QGuiApplication.primaryScreen() or (screens[0] if screens else None)


def compute_spawn_position(panel_w: int, panel_h: int) -> tuple[QPoint, QRect]:
    """Compute clamped logical (x, y) on active monitor: centered by default (opt-in cursor/AT-SPI)."""
    cfg = load_config()
    mode = str(cfg.get("placement_mode", "center") or "center").lower()
    margin = 10

    if mode != "center":
        cursor = _query_x11_pointer_logical()
        if cursor is None or (cursor.x() == 0 and cursor.y() == 0):
            cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or _active_output_screen()
        avail = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)

        caret = _query_atspi_caret_rect(timeout_s=0.03)
        if caret is not None:
            cx, cy, _cw, ch = caret
            x = cx
            y = cy + ch + 4
            if y + panel_h > avail.bottom() - margin:
                y = cy - panel_h - 4
            return _clamp_point(x, y, panel_w, panel_h, avail, margin), avail

        if (cursor.x() > avail.left() + 4 or cursor.y() > avail.top() + 4) and avail.contains(cursor):
            x = cursor.x() + 12
            y = cursor.y() + 12
            if x + panel_w > avail.right() - margin:
                x = cursor.x() - panel_w - 12
            if y + panel_h > avail.bottom() - margin:
                y = cursor.y() - panel_h - 12
            return _clamp_point(x, y, panel_w, panel_h, avail, margin), avail

    # Default: clean optical center on the active monitor (slightly above geometric center, clear of taskbar)
    screen = _active_output_screen()
    avail = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
    work_h = avail.height()
    # On Wayland, availableGeometry() may include a bottom panel (~46 px); keep bottom drag/clamp margin safe
    if screen is not None and avail == screen.geometry() and work_h >= 600:
        avail = QRect(avail.left(), avail.top(), avail.width(), work_h - 48)
    x = avail.left() + (avail.width() - panel_w) // 2
    y = avail.top() + int((avail.height() - panel_h) * 0.44)
    return _clamp_point(x, y, panel_w, panel_h, avail, margin), avail


def _clamp_point(x: int, y: int, w: int, h: int, avail: QRect, margin: int = 6) -> QPoint:
    min_x = avail.left() + margin
    min_y = avail.top() + margin
    max_x = max(min_x, avail.right() - w - margin)
    max_y = max(min_y, avail.bottom() - h - margin)
    return QPoint(max(min_x, min(x, max_x)), max(min_y, min(y, max_y)))
