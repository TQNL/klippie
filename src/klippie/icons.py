"""Crisp HiDPI geometric vector icons for Klippie (exact-DPR rendering + LRU cache)."""

from __future__ import annotations

from functools import lru_cache

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def _render_dpr() -> float:
    screen = QGuiApplication.primaryScreen()
    dpr = screen.devicePixelRatio() if screen is not None else 1.25
    return max(2.5, round(dpr * 2.0, 2))


def _make_pixmap(size: int, dpr: float) -> tuple[QPixmap, QPainter]:
    px = QPixmap(int(round(size * dpr)), int(round(size * dpr)))
    px.setDevicePixelRatio(dpr)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    return px, painter


def _pen(color: str, width: float = 1.45) -> QPen:
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


@lru_cache(maxsize=256)
def _cached_icon(name: str, color: str, size: int, dpr: float) -> QIcon:
    px, p = _make_pixmap(size, dpr)
    s = float(size)
    c = QColor(color)

    if name == "close":
        p.setPen(_pen(color, 1.35))
        d = s * 0.24
        p.drawLine(QPointF(d, d), QPointF(s - d, s - d))
        p.drawLine(QPointF(s - d, d), QPointF(d, s - d))

    elif name == "back":
        p.setPen(_pen(color, 1.5))
        cy = s * 0.50
        p.drawLine(QPointF(s * 0.22, cy), QPointF(s * 0.80, cy))
        p.drawLine(QPointF(s * 0.44, s * 0.26), QPointF(s * 0.20, cy))
        p.drawLine(QPointF(s * 0.44, s * 0.74), QPointF(s * 0.20, cy))

    elif name == "klippie_mark":
        # Crisp architectural layered-clipboard mark (distinct Klippie emblem)
        p.setPen(_pen(color, 1.55))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Sharp outer board
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.66), 1.5, 1.5)
        # Top clip bar (filled accent block)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(s * 0.34, s * 0.10, s * 0.32, s * 0.18), 1.0, 1.0)
        # Two crisp stacked history bars inside
        p.drawRect(QRectF(s * 0.30, s * 0.44, s * 0.40, s * 0.11))
        p.setOpacity(0.55)
        p.drawRect(QRectF(s * 0.30, s * 0.64, s * 0.28, s * 0.10))
        p.setOpacity(1.0)

    elif name == "tab_home":
        # Heart overlapping rounded square (Win11 Recently Used / Home)
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(s * 0.44, s * 0.24)
        path.lineTo(s * 0.24, s * 0.24)
        path.quadTo(s * 0.16, s * 0.24, s * 0.16, s * 0.32)
        path.lineTo(s * 0.16, s * 0.76)
        path.quadTo(s * 0.16, s * 0.84, s * 0.24, s * 0.84)
        path.lineTo(s * 0.68, s * 0.84)
        path.quadTo(s * 0.76, s * 0.84, s * 0.76, s * 0.76)
        path.lineTo(s * 0.76, s * 0.56)
        p.drawPath(path)
        # Filled small heart top-right
        hp = QPainterPath()
        hx, hy = s * 0.66, s * 0.44
        hw, hh = s * 0.20, s * 0.18
        hp.moveTo(hx, hy + hh * 0.55)
        hp.cubicTo(hx - hw * 1.15, hy - hh * 0.10, hx - hw * 0.90, hy - hh * 1.15, hx, hy - hh * 0.45)
        hp.cubicTo(hx + hw * 0.90, hy - hh * 1.15, hx + hw * 1.15, hy - hh * 0.10, hx, hy + hh * 0.55)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPath(hp)

    elif name in ("tab_emoji", "cat_smileys"):
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(s * 0.37, s * 0.42), s * 0.055, s * 0.055)
        p.drawEllipse(QPointF(s * 0.63, s * 0.42), s * 0.055, s * 0.055)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_pen(color, 1.4))
        smile = QPainterPath()
        smile.moveTo(s * 0.34, s * 0.58)
        smile.quadTo(s * 0.50, s * 0.74, s * 0.66, s * 0.58)
        p.drawPath(smile)

    elif name == "tab_kaomoji":
        f = QFont("Noto Sans", max(8, int(round(s * 0.52))))
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(c)
        p.drawText(QRectF(0, 0, s, s), Qt.AlignmentFlag.AlignCenter, ";-)")

    elif name == "tab_symbols":
        # 2x2 grid: % Ω / Δ +
        f = QFont("Noto Sans", max(6, int(round(s * 0.34))))
        f.setWeight(QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(c)
        half = s * 0.44
        ox, oy = s * 0.06, s * 0.06
        p.drawText(QRectF(ox, oy, half, half), Qt.AlignmentFlag.AlignCenter, "%")
        p.drawText(QRectF(ox + half, oy, half, half), Qt.AlignmentFlag.AlignCenter, "Ω")
        p.drawText(QRectF(ox, oy + half, half, half), Qt.AlignmentFlag.AlignCenter, "Δ")
        p.drawText(QRectF(ox + half, oy + half, half, half), Qt.AlignmentFlag.AlignCenter, "+")

    elif name == "tab_clipboard":
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Board
        p.drawRoundedRect(QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.68), 2.5, 2.5)
        # Clip top
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.12, s * 0.28, s * 0.14), 2.0, 2.0)
        # Checklist lines
        for row_y in (0.42, 0.56, 0.70):
            p.drawLine(QPointF(s * 0.33, s * row_y), QPointF(s * 0.36, s * row_y))
            p.drawLine(QPointF(s * 0.44, s * row_y), QPointF(s * 0.67, s * row_y))

    elif name == "search":
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.48, s * 0.48))
        p.drawLine(QPointF(s * 0.58, s * 0.58), QPointF(s * 0.84, s * 0.84))

    elif name == "more":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        cy = s * 0.50
        for cx in (0.22, 0.50, 0.78):
            p.drawEllipse(QPointF(s * cx, cy), s * 0.065, s * 0.065)

    elif name == "more_vert":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        cx = s * 0.50
        for cy in (0.23, 0.50, 0.77):
            p.drawEllipse(QPointF(cx, s * cy), s * 0.075, s * 0.075)

    elif name == "qr_code":
        # Crisp 3-finder QR code glyph
        p.setPen(_pen(color, 1.35))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.14, s * 0.28, s * 0.28), 1.0, 1.0)
        p.drawRoundedRect(QRectF(s * 0.58, s * 0.14, s * 0.28, s * 0.28), 1.0, 1.0)
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.58, s * 0.28, s * 0.28), 1.0, 1.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        for rx, ry in ((0.24, 0.24), (0.68, 0.24), (0.24, 0.68)):
            p.drawRect(QRectF(s * rx, s * ry, s * 0.08, s * 0.08))
        # Data modules in bottom-right quadrant
        for rx, ry, rw, rh in (
            (0.56, 0.56, 0.10, 0.10),
            (0.74, 0.56, 0.12, 0.10),
            (0.56, 0.74, 0.14, 0.12),
            (0.76, 0.74, 0.10, 0.12),
        ):
            p.drawRect(QRectF(s * rx, s * ry, s * rw, s * rh))

    elif name == "edit":
        # Crisp diagonal pencil glyph
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen_path = QPainterPath()
        pen_path.moveTo(s * 0.16, s * 0.84)
        pen_path.lineTo(s * 0.22, s * 0.62)
        pen_path.lineTo(s * 0.68, s * 0.16)
        pen_path.lineTo(s * 0.84, s * 0.32)
        pen_path.lineTo(s * 0.38, s * 0.78)
        pen_path.closeSubpath()
        p.drawPath(pen_path)
        p.drawLine(QPointF(s * 0.58, s * 0.26), QPointF(s * 0.74, s * 0.42))

    elif name == "open_url":
        # Box with outward top-right arrow
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        box = QPainterPath()
        box.moveTo(s * 0.48, s * 0.22)
        box.lineTo(s * 0.22, s * 0.22)
        box.quadTo(s * 0.16, s * 0.22, s * 0.16, s * 0.28)
        box.lineTo(s * 0.16, s * 0.78)
        box.quadTo(s * 0.16, s * 0.84, s * 0.22, s * 0.84)
        box.lineTo(s * 0.72, s * 0.84)
        box.quadTo(s * 0.78, s * 0.84, s * 0.78, s * 0.78)
        box.lineTo(s * 0.78, s * 0.52)
        p.drawPath(box)
        p.drawLine(QPointF(s * 0.48, s * 0.52), QPointF(s * 0.84, s * 0.16))
        p.drawLine(QPointF(s * 0.60, s * 0.16), QPointF(s * 0.84, s * 0.16))
        p.drawLine(QPointF(s * 0.84, s * 0.16), QPointF(s * 0.84, s * 0.40))

    elif name == "save":
        # Download/save arrow into tray
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(s * 0.50, s * 0.16), QPointF(s * 0.50, s * 0.64))
        p.drawLine(QPointF(s * 0.30, s * 0.46), QPointF(s * 0.50, s * 0.66))
        p.drawLine(QPointF(s * 0.70, s * 0.46), QPointF(s * 0.50, s * 0.66))
        tray = QPainterPath()
        tray.moveTo(s * 0.18, s * 0.66)
        tray.lineTo(s * 0.18, s * 0.80)
        tray.quadTo(s * 0.18, s * 0.84, s * 0.24, s * 0.84)
        tray.lineTo(s * 0.76, s * 0.84)
        tray.quadTo(s * 0.82, s * 0.84, s * 0.82, s * 0.80)
        tray.lineTo(s * 0.82, s * 0.66)
        p.drawPath(tray)

    elif name == "open_image":
        # Framed mountain/sun image icon
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.18, s * 0.72, s * 0.64), 2.0, 2.0)
        p.drawEllipse(QPointF(s * 0.34, s * 0.38), s * 0.07, s * 0.07)
        mtn = QPainterPath()
        mtn.moveTo(s * 0.18, s * 0.76)
        mtn.lineTo(s * 0.44, s * 0.50)
        mtn.lineTo(s * 0.58, s * 0.64)
        mtn.lineTo(s * 0.68, s * 0.54)
        mtn.lineTo(s * 0.82, s * 0.76)
        p.drawPath(mtn)

    elif name in ("pin_outline", "pin_filled"):
        # Diagonal pushpin matching Win11 (pointing bottom-left)
        p.save()
        p.translate(s * 0.50, s * 0.50)
        p.rotate(45)
        head = QPainterPath()
        head.moveTo(-s * 0.16, -s * 0.32)
        head.lineTo(s * 0.16, -s * 0.32)
        head.lineTo(s * 0.12, -s * 0.04)
        head.lineTo(s * 0.24, s * 0.10)
        head.lineTo(-s * 0.24, s * 0.10)
        head.lineTo(-s * 0.12, -s * 0.04)
        head.closeSubpath()
        if name == "pin_filled":
            p.setPen(_pen(color, 1.2))
            p.setBrush(c)
        else:
            p.setPen(_pen(color, 1.3))
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(head)
        p.setPen(_pen(color, 1.45))
        p.drawLine(QPointF(0, s * 0.10), QPointF(0, s * 0.36))
        p.restore()

    elif name == "paste_as_text":
        # Clipboard outline with letter 'A' bottom-right (Win11 Paste as Text)
        p.setPen(_pen(color, 1.35))
        p.setBrush(Qt.BrushStyle.NoBrush)
        board = QPainterPath()
        board.moveTo(s * 0.44, s * 0.84)
        board.lineTo(s * 0.20, s * 0.84)
        board.quadTo(s * 0.14, s * 0.84, s * 0.14, s * 0.78)
        board.lineTo(s * 0.14, s * 0.24)
        board.quadTo(s * 0.14, s * 0.18, s * 0.20, s * 0.18)
        board.lineTo(s * 0.32, s * 0.18)
        board.moveTo(s * 0.58, s * 0.18)
        board.lineTo(s * 0.68, s * 0.18)
        board.quadTo(s * 0.74, s * 0.18, s * 0.74, s * 0.24)
        board.lineTo(s * 0.74, s * 0.44)
        p.drawPath(board)
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.11, s * 0.26, s * 0.12), 2.0, 2.0)
        # Crisp 'A' bottom-right
        p.setPen(_pen(color, 1.45))
        p.drawLine(QPointF(s * 0.54, s * 0.86), QPointF(s * 0.69, s * 0.48))
        p.drawLine(QPointF(s * 0.69, s * 0.48), QPointF(s * 0.84, s * 0.86))
        p.drawLine(QPointF(s * 0.59, s * 0.74), QPointF(s * 0.79, s * 0.74))

    elif name == "trash":
        p.setPen(_pen(color, 1.35))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(s * 0.18, s * 0.26), QPointF(s * 0.82, s * 0.26))
        p.drawRoundedRect(QRectF(s * 0.38, s * 0.14, s * 0.24, s * 0.12), 1.5, 1.5)
        body = QPainterPath()
        body.moveTo(s * 0.26, s * 0.26)
        body.lineTo(s * 0.30, s * 0.82)
        body.quadTo(s * 0.31, s * 0.86, s * 0.36, s * 0.86)
        body.lineTo(s * 0.64, s * 0.86)
        body.quadTo(s * 0.69, s * 0.86, s * 0.70, s * 0.82)
        body.lineTo(s * 0.74, s * 0.26)
        p.drawPath(body)
        p.drawLine(QPointF(s * 0.42, s * 0.40), QPointF(s * 0.42, s * 0.72))
        p.drawLine(QPointF(s * 0.58, s * 0.40), QPointF(s * 0.58, s * 0.72))

    elif name == "chevron_right":
        p.setPen(_pen(color, 1.5))
        p.drawLine(QPointF(s * 0.38, s * 0.24), QPointF(s * 0.64, s * 0.50))
        p.drawLine(QPointF(s * 0.64, s * 0.50), QPointF(s * 0.38, s * 0.76))

    elif name == "chevron_left":
        p.setPen(_pen(color, 1.5))
        p.drawLine(QPointF(s * 0.62, s * 0.24), QPointF(s * 0.36, s * 0.50))
        p.drawLine(QPointF(s * 0.36, s * 0.50), QPointF(s * 0.62, s * 0.76))

    elif name == "cat_recent":
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.50, s * 0.30), QPointF(s * 0.50, s * 0.52))
        p.drawLine(QPointF(s * 0.50, s * 0.52), QPointF(s * 0.66, s * 0.62))

    elif name == "cat_people":
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(s * 0.30, s * 0.16, s * 0.40, s * 0.40))
        arc = QPainterPath()
        arc.moveTo(s * 0.18, s * 0.84)
        arc.cubicTo(s * 0.18, s * 0.58, s * 0.82, s * 0.58, s * 0.82, s * 0.84)
        p.drawPath(arc)

    elif name == "cat_objects":
        # Balloon icon
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(s * 0.24, s * 0.12, s * 0.52, s * 0.52))
        string = QPainterPath()
        string.moveTo(s * 0.50, s * 0.64)
        string.quadTo(s * 0.38, s * 0.76, s * 0.52, s * 0.88)
        p.drawPath(string)

    elif name == "cat_food":
        # Pizza slice
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        tri = QPainterPath()
        tri.moveTo(s * 0.18, s * 0.54)
        tri.lineTo(s * 0.76, s * 0.18)
        tri.quadTo(s * 0.88, s * 0.50, s * 0.74, s * 0.82)
        tri.closeSubpath()
        p.drawPath(tri)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(s * 0.54, s * 0.48), s * 0.055, s * 0.055)
        p.drawEllipse(QPointF(s * 0.64, s * 0.62), s * 0.05, s * 0.05)

    elif name == "cat_travel":
        # Car icon
        p.setPen(_pen(color, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        car = QPainterPath()
        car.moveTo(s * 0.14, s * 0.68)
        car.lineTo(s * 0.14, s * 0.50)
        car.lineTo(s * 0.26, s * 0.28)
        car.lineTo(s * 0.74, s * 0.28)
        car.lineTo(s * 0.86, s * 0.50)
        car.lineTo(s * 0.86, s * 0.68)
        car.closeSubpath()
        p.drawPath(car)
        p.drawEllipse(QRectF(s * 0.22, s * 0.62, s * 0.16, s * 0.16))
        p.drawEllipse(QRectF(s * 0.62, s * 0.62, s * 0.16, s * 0.16))

    elif name == "cat_symbols":
        # Heart outline
        p.setPen(_pen(color, 1.45))
        p.setBrush(Qt.BrushStyle.NoBrush)
        hp = QPainterPath()
        hp.moveTo(s * 0.50, s * 0.82)
        hp.cubicTo(s * 0.10, s * 0.56, s * 0.14, s * 0.20, s * 0.34, s * 0.20)
        hp.cubicTo(s * 0.44, s * 0.20, s * 0.50, s * 0.30, s * 0.50, s * 0.34)
        hp.cubicTo(s * 0.50, s * 0.30, s * 0.56, s * 0.20, s * 0.66, s * 0.20)
        hp.cubicTo(s * 0.86, s * 0.20, s * 0.90, s * 0.56, s * 0.50, s * 0.82)
        p.drawPath(hp)

    p.end()
    return QIcon(px)


@lru_cache(maxsize=32)
def _cached_badge_pixmap(bg: str, fg: str, size: int, dpr: float) -> QPixmap:
    """Filled 18x18 (3px radius) Klippie clipboard badge with crisp inner glyph."""
    px, p = _make_pixmap(size, dpr)
    s = float(size)
    # Filled 3px-radius badge background in unified accent blue
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bg))
    p.drawRoundedRect(QRectF(0.0, 0.0, s, s), 3.0, 3.0)

    # Crisp inner clipboard outline + top clip + two history bars in fg
    fg_col = QColor(fg)
    p.setPen(_pen(fg, 1.3))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(s * 0.24, s * 0.28, s * 0.52, s * 0.54), 1.2, 1.2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fg_col)
    p.drawRoundedRect(QRectF(s * 0.37, s * 0.17, s * 0.26, s * 0.16), 1.0, 1.0)
    p.drawRect(QRectF(s * 0.36, s * 0.47, s * 0.28, s * 0.085))
    p.drawRect(QRectF(s * 0.36, s * 0.62, s * 0.20, s * 0.085))
    p.end()
    return px


def make_icon(name: str, color: str, size: int = 18) -> QIcon:
    return _cached_icon(name, color, size, _render_dpr())


def make_badge_pixmap(bg: str, fg: str, size: int = 18) -> QPixmap:
    return _cached_badge_pixmap(bg, fg, size, _render_dpr())
