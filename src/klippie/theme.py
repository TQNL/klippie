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


# Snippie-matched Light & Dark palettes (auto-following KDE Plasma kdeglobals)
LIGHT_PALETTE = ThemePalette(
    is_dark=False,
    window_bg="#F3F3F3",
    window_border="#C8C8C8",
    divider="#E2E2E2",
    card_bg="#FFFFFF",
    card_hover="#F5F5F5",
    card_pressed="#ECECEC",
    card_border="#DFDFDF",
    button_bg="#FFFFFF",
    button_hover="#F0F0F0",
    button_pressed="#E6E6E6",
    button_border="#D4D4D4",
    input_bg="#FFFFFF",
    input_border="#D0D0D0",
    focus_ring="#0067C0",
    accent="#0067C0",
    accent_hover="#1975C5",
    text="#1A1A1A",
    text_muted="#5C5C5C",
    pin_filled="#0067C0",
    scrollbar="#A8A8A8",
    scrollbar_hover="#808080",
    thumb_backing="#E0E0E0",
    tooltip_bg="#FFFFFF",
    tooltip_border="#D4D4D4",
    shadow_alpha=58,
)

DARK_PALETTE = ThemePalette(
    is_dark=True,
    window_bg="#191919",
    window_border="#383838",
    divider="#2A2A2A",
    card_bg="#242424",
    card_hover="#2B2B2B",
    card_pressed="#333333",
    card_border="#343434",
    button_bg="#262626",
    button_hover="#303030",
    button_pressed="#393939",
    button_border="#3A3A3A",
    input_bg="#1E1E1E",
    input_border="#3A3A3A",
    focus_ring="#60CDFF",
    accent="#60CDFF",
    accent_hover="#7AD6FF",
    text="#F3F3F3",
    text_muted="#A6A6A6",
    pin_filled="#60CDFF",
    scrollbar="#5A5A5A",
    scrollbar_hover="#7C7C7C",
    thumb_backing="#D3D3D3",  # Neutral light backing so dark transparent captures remain readable
    tooltip_bg="#242424",
    tooltip_border="#3E3E3E",
    shadow_alpha=150,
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
