"""Windows 11 26H2 Fluent Light & Dark theme palette (auto-follows KDE Plasma kdeglobals)."""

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
    keycap_bg: str
    keycap_border: str
    keycap_fg: str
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


# Sampled directly from native Windows 11 26H2 Light/Dark captures
LIGHT_PALETTE = ThemePalette(
    is_dark=False,
    window_bg="#F1F1F1",
    window_border="#B6B6B6",
    card_bg="#FBFBFB",
    card_hover="#F5F5F5",
    card_pressed="#EDEDED",
    card_border="#DEDEDE",
    button_bg="#FBFBFB",
    button_hover="#F3F3F3",
    button_pressed="#EAEAEA",
    button_border="#DEDEDE",
    input_bg="#FFFFFF",
    input_border="#D6D6D6",
    keycap_bg="#EFEFEF",
    keycap_border="#CCCCCC",
    keycap_fg="#4A4A4A",
    focus_ring="#000000",
    accent="#0067C0",
    accent_hover="#1975C5",
    text="#191919",
    text_muted="#5C5C5C",
    pin_filled="#191919",
    scrollbar="#898989",
    scrollbar_hover="#6E6E6E",
    thumb_backing="#D3D3D3",
    tooltip_bg="#FFFFFF",
    tooltip_border="#D4D4D4",
    shadow_alpha=56,
)

DARK_PALETTE = ThemePalette(
    is_dark=True,
    window_bg="#222222",
    window_border="#414141",
    card_bg="#2E2E2E",
    card_hover="#353535",
    card_pressed="#3D3D3D",
    card_border="#3A3A3A",
    button_bg="#2F2F2F",
    button_hover="#383838",
    button_pressed="#404040",
    button_border="#3D3D3D",
    input_bg="#2B2B2B",
    input_border="#444444",
    keycap_bg="#2F2F2F",
    keycap_border="#4A4A4A",
    keycap_fg="#D0D0D0",
    focus_ring="#FFFFFF",
    accent="#4CC2FF",
    accent_hover="#6CD0FF",
    text="#FFFFFF",
    text_muted="#CFCFCF",
    pin_filled="#FFFFFF",
    scrollbar="#979797",
    scrollbar_hover="#B5B5B5",
    thumb_backing="#D3D3D3",  # Neutral light gray in BOTH modes per Win11
    tooltip_bg="#2C2C2C",
    tooltip_border="#464646",
    shadow_alpha=135,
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
