"""Refined architectural Light & Dark theme palette for Klippie (auto-follows KDE Plasma kdeglobals)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess

from .config import load_config


@dataclass(frozen=True)
class ThemePalette:
    is_dark: bool
    window_bg: str
    window_border: str
    divider: str
    card_bg: str
    card_hover: str
    card_pressed: str
    card_border: str
    button_bg: str
    button_hover: str
    button_pressed: str
    button_border: str
    input_bg: str
    input_border: str
    focus_ring: str
    accent: str
    accent_hover: str
    text: str
    text_muted: str
    pin_filled: str
    scrollbar: str
    scrollbar_hover: str
    thumb_backing: str
    tooltip_bg: str
    tooltip_border: str
    shadow_alpha: int


# Refined crisp Light & Dark slate palettes (auto-following KDE Plasma)
LIGHT_PALETTE = ThemePalette(
    is_dark=False,
    window_bg="#F7F8FA",
    window_border="#C5CBD4",
    divider="#E2E6ED",
    card_bg="#FFFFFF",
    card_hover="#F2F4F8",
    card_pressed="#E8ECF3",
    card_border="#DCE1E8",
    button_bg="#FFFFFF",
    button_hover="#EEF1F6",
    button_pressed="#E2E7F0",
    button_border="#CFD5DF",
    input_bg="#FFFFFF",
    input_border="#C9D0DB",
    focus_ring="#2563EB",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    text="#111827",
    text_muted="#5B6472",
    pin_filled="#2563EB",
    scrollbar="#B0B8C5",
    scrollbar_hover="#8690A2",
    thumb_backing="#E2E5EA",
    tooltip_bg="#FFFFFF",
    tooltip_border="#CFD5DF",
    shadow_alpha=52,
)

DARK_PALETTE = ThemePalette(
    is_dark=True,
    window_bg="#181A1F",
    window_border="#343944",
    divider="#272B34",
    card_bg="#21242C",
    card_hover="#282C36",
    card_pressed="#303542",
    card_border="#303542",
    button_bg="#232731",
    button_hover="#2D323F",
    button_pressed="#363C4B",
    button_border="#373D4C",
    input_bg="#14161B",
    input_border="#363C4A",
    focus_ring="#60A5FA",
    accent="#60A5FA",
    accent_hover="#93C5FD",
    text="#F3F4F6",
    text_muted="#9CA3AF",
    pin_filled="#60A5FA",
    scrollbar="#4C5364",
    scrollbar_hover="#6E778B",
    thumb_backing="#D3D3D3",  # Neutral light backing so dark transparent captures remain readable
    tooltip_bg="#21242C",
    tooltip_border="#3A404F",
    shadow_alpha=145,
)


_KDEGLOBALS_PATH = Path.home() / ".config" / "kdeglobals"
_THEME_CACHE: tuple[int, bool] | None = None


def _detect_kde_is_dark() -> bool:
    global _THEME_CACHE
    try:
        mtime = _KDEGLOBALS_PATH.stat().st_mtime_ns
    except OSError:
        mtime = -1
    if _THEME_CACHE is not None and _THEME_CACHE[0] == mtime:
        return _THEME_CACHE[1]

    scheme_name = ""
    bg_luma: float | None = None
    if mtime >= 0:
        try:
            section = ""
            for raw in _KDEGLOBALS_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if line.startswith("["):
                    section = line.lower()
                elif section == "[general]" and line.lower().startswith("colorscheme="):
                    scheme_name = line.split("=", 1)[1].strip().lower()
                elif section == "[colors:window]" and line.lower().startswith("backgroundnormal="):
                    parts = [int(x.strip()) for x in line.split("=", 1)[1].split(",")[:3]]
                    if len(parts) == 3:
                        bg_luma = 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
        except Exception:
            pass

    result = False
    if bg_luma is not None:
        result = bg_luma < 128.0
    elif "light" in scheme_name:
        result = False
    elif any(k in scheme_name for k in ("dark", "noir", "black")):
        result = True
    else:
        try:
            out = subprocess.run(
                ["kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "ColorScheme"],
                capture_output=True,
                text=True,
                timeout=1.0,
            ).stdout.strip().lower()
            if "dark" in out:
                result = True
        except Exception:
            pass

    _THEME_CACHE = (mtime, result)
    return result


def current_palette(theme_override: str | None = None) -> ThemePalette:
    pref = (theme_override or load_config().get("theme", "auto") or "auto").lower()
    if pref == "light":
        return LIGHT_PALETTE
    if pref == "dark":
        return DARK_PALETTE
    return DARK_PALETTE if _detect_kde_is_dark() else LIGHT_PALETTE
