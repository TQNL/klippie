"""CLI entry point for Klippie (Windows 11-style offline Clipboard & Input Panel for KDE Wayland)."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .daemon import run_daemon, send_daemon_command


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="klippie",
        description="Offline Windows 11-style Clipboard & Input Panel (Win+V / Win+.) for KDE Plasma 6 Wayland.",
    )
    p.add_argument("--version", action="version", version=f"klippie {__version__}")
    p.add_argument("--daemon", action="store_true", help="Run the warm background daemon.")
    p.add_argument("--clipboard", action="store_true", help="Toggle the Clipboard history panel (default).")
    p.add_argument("--emoji", action="store_true", help="Toggle the Emoji & more (Home) panel.")
    p.add_argument("--tab", choices=("home", "emoji", "kaomoji", "symbols", "clipboard"), help="Open a specific tab.")
    p.add_argument("--close", action="store_true", help="Dismiss the panel if visible.")
    p.add_argument("--clear", action="store_true", help="Clear all unpinned clipboard items.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.daemon:
        return run_daemon()

    if args.close:
        return 0 if send_daemon_command({"action": "close"}) else 1
    if args.clear:
        return 0 if send_daemon_command({"action": "clear"}) else 1

    if args.tab:
        payload = {"action": "open", "tab": args.tab}
    elif args.emoji:
        payload = {"action": "toggle", "tab": "home"}
    else:
        payload = {"action": "toggle", "tab": "clipboard"}

    if send_daemon_command(payload):
        return 0

    print("Klippie daemon is not running. Start it with: klippie --daemon", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
