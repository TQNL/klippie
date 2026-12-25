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
    card_focus_bg: str
    card_border: str
    # Embedded card action tiles (Trash=red, Pin=blue, Dots=grey)
    pin_tile_bg: str
    pin_tile_hover: str
    pin_tile_pressed: str
    pin_tile_border: str
    pin_tile_active_bg: str
    pin_tile_fg: str
    trash_tile_bg: str
    trash_tile_hover: str
    trash_tile_pressed: str
    trash_tile_border: str
    trash_tile_fg: str
    dots_tile_bg: str
    dots_tile_hover: str
    dots_tile_pressed: str
    dots_tile_border: str
    dots_tile_fg: str
    button_bg: str
    button_hover: str
    button_pressed: str
    button_border: str
    input_bg: str
    input_border: str
    focus_ring: str
    accent: str
    accent_hover: str
    tab_active_wash: tuple[int, int, int, int]
    badge_fg: str
    text: str
    text_muted: str
    pin_filled: str
    scrollbar: str
    scrollbar_hover: str
    thumb_backing: str
    tooltip_bg: str
    tooltip_border: str
    shadow_alpha: int


# Snippie-matched Light & Dark palettes with strictly one unified blue accent per mode
LIGHT_PALETTE = ThemePalette(
    is_dark=False,
    window_bg="#F3F3F3",
    window_border="#C8C8C8",
    divider="#E2E2E2",
    card_bg="#FFFFFF",
    card_hover="#F7F7F7",
    card_pressed="#EFEFEF",
    card_focus_bg="#FFFFFF",
    card_border="#DFDFDF",
    pin_tile_bg="#F2F8FE",
    pin_tile_hover="#E3F0FD",
    pin_tile_pressed="#D2E7FB",
    pin_tile_border="#C7E0F9",
    pin_tile_active_bg="#DCECFB",
    pin_tile_fg="#0067C0",
    trash_tile_bg="#FEF2F2",
    trash_tile_hover="#FDE1E1",
    trash_tile_pressed="#F9CECE",
    trash_tile_border="#F5C6C6",
    trash_tile_fg="#C42B1C",
    dots_tile_bg="#F3F4F6",
    dots_tile_hover="#E6E8ED",
    dots_tile_pressed="#D9DCE3",
    dots_tile_border="#DCDFE5",
    dots_tile_fg="#5C616B",
    button_bg="#FFFFFF",
    button_hover="#F0F0F0",
    button_pressed="#E6E6E6",
    button_border="#D4D4D4",
    input_bg="#FFFFFF",
    input_border="#D0D0D0",
    focus_ring="#0067C0",
    accent="#0067C0",
    accent_hover="#1975C5",
    tab_active_wash=(0, 103, 192, 18),
    badge_fg="#FFFFFF",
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
    card_focus_bg="#242424",
    card_border="#343434",
    pin_tile_bg="#212D38",
    pin_tile_hover="#283847",
    pin_tile_pressed="#1B2630",
    pin_tile_border="#304A61",
    pin_tile_active_bg="#243E54",
    pin_tile_fg="#60CDFF",
    trash_tile_bg="#382124",
    trash_tile_hover="#47282D",
    trash_tile_pressed="#2F1A1D",
    trash_tile_border="#613339",
    trash_tile_fg="#FF7B82",
    dots_tile_bg="#2C2C2E",
    dots_tile_hover="#37373B",
    dots_tile_pressed="#232325",
    dots_tile_border="#3E3E43",
    dots_tile_fg="#A6A6A6",
    button_bg="#262626",
    button_hover="#303030",
    button_pressed="#393939",
    button_border="#3A3A3A",
    input_bg="#1E1E1E",
    input_border="#3A3A3A",
    focus_ring="#60CDFF",
    accent="#60CDFF",
    accent_hover="#7AD6FF",
    tab_active_wash=(96, 205, 255, 24),
    badge_fg="#0E141A",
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
