"""100% offline QR code renderer using system libqrencode.so.4 via ctypes."""

from __future__ import annotations

import ctypes

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPixmap

# QRencode EC levels & encode mode (qrencode.h ABI)
_QR_ECLEVEL_L = 0
_QR_ECLEVEL_M = 1
_QR_MODE_8 = 2


class _QRcode(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_int),
        ("width", ctypes.c_int),
        ("data", ctypes.POINTER(ctypes.c_ubyte)),
    ]


_LIB: ctypes.CDLL | None = None
_TRIED = False


def _load_lib() -> ctypes.CDLL | None:
    global _LIB, _TRIED
    if _TRIED:
        return _LIB
    _TRIED = True
    for name in ("libqrencode.so.4", "libqrencode.so"):
        try:
            lib = ctypes.CDLL(name)
            lib.QRcode_encodeData.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
            lib.QRcode_encodeData.restype = ctypes.POINTER(_QRcode)
            lib.QRcode_free.argtypes = [ctypes.POINTER(_QRcode)]
            lib.QRcode_free.restype = None
            _LIB = lib
            return _LIB
        except OSError:
            continue
    return None


def make_qr_pixmap(text: str, target_px: int = 216, quiet_modules: int = 4) -> QPixmap | None:
    """Encode UTF-8 text into a crisp, high-contrast QR code QPixmap with white quiet zone."""
    lib = _load_lib()
    if lib is None or not text:
        return None
    raw = text.encode("utf-8")
    if len(raw) > 2953:
        return None

    ptr = None
    for level in (_QR_ECLEVEL_M, _QR_ECLEVEL_L):
        ptr = lib.QRcode_encodeData(len(raw), raw, 0, level)
        if ptr:
            break
    if not ptr:
        return None

    try:
        qr = ptr.contents
        w = int(qr.width)
        if w <= 0:
            return None
        total = w + 2 * quiet_modules
        img = QImage(total, total, QImage.Format.Format_RGB32)
        img.fill(QColor("#FFFFFF"))
        black = QColor("#111111").rgb()
        data = qr.data
        for y in range(w):
            row_off = y * w
            for x in range(w):
                if data[row_off + x] & 1:
                    img.setPixel(x + quiet_modules, y + quiet_modules, black)
    finally:
        lib.QRcode_free(ptr)

    # Crisp nearest-neighbor integer upscale for razor-sharp scannable modules
    scale = max(2, target_px // total)
    final_px = total * scale
    scaled = img.scaled(
        final_px,
        final_px,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
    return QPixmap.fromImage(scaled)
