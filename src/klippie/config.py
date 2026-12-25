"""Configuration and runtime paths for Klippie (mtime-cached)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_ID = "klippie"
APP_NAME = "Klippie"

DEFAULT_CONFIG: dict[str, Any] = {
    "theme": "auto",  # "auto" (follows KDE Light/Dark), "light", "dark"
    "placement_mode": "center",  # "center" (active monitor optical center), "cursor"
    "max_unpinned_items": 25,
    "max_item_bytes": 12 * 1024 * 1024,  # 12 MiB cap for high-res screenshots
    "skin_tone": 0,  # 0=default yellow, 1..5=Fitzpatrick tones
    "paste_delay_ms": 80,
    "emoji_reopen_after_insert": True,
    "use_atspi_caret": False,
}

_cfg_cache: tuple[int, dict[str, Any]] | None = None


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    p = Path(base) / APP_ID
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    return config_dir() / "config.json"


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    p = Path(base) / APP_ID
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def db_path() -> Path:
    return data_dir() / "history.sqlite"


def blobs_dir() -> Path:
    p = data_dir() / "blobs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def thumbs_dir() -> Path:
    p = data_dir() / "thumbs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def runtime_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/{APP_ID}-{os.getuid()}"
    p = Path(base) / APP_ID
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def socket_path() -> Path:
    return runtime_dir() / "daemon.sock"


def load_config() -> dict[str, Any]:
    global _cfg_cache
    p = config_path()
    try:
        mtime = p.stat().st_mtime_ns
    except OSError:
        return dict(DEFAULT_CONFIG)
    if _cfg_cache is not None and _cfg_cache[0] == mtime:
        return dict(_cfg_cache[1])
    cfg = dict(DEFAULT_CONFIG)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            cfg.update(data)
    except Exception:
        pass
    _cfg_cache = (mtime, cfg)
    return dict(cfg)


def save_config(cfg: dict[str, Any]) -> None:
    global _cfg_cache
    p = config_path()
    merged = dict(DEFAULT_CONFIG)
    merged.update(cfg)
    p.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    try:
        _cfg_cache = (p.stat().st_mtime_ns, merged)
    except OSError:
        _cfg_cache = None
