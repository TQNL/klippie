"""Warm background daemon, KGlobalAccel hotkeys (Meta+V / Meta+.), IPC socket, and paste coordinator."""

from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import socket
import sys
import threading

from PyQt6.QtCore import QObject, QSocketNotifier, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection
from PyQt6.QtGui import QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication

from .config import APP_NAME, load_config, socket_path
from .panel import KlippiePanel
from .placement import LAYER_SHELL
from .store import ClipboardStore
from .wayland_clip import WaylandClipboardClient, inject_ctrl_v

COMP_ID = "klippie"
FRIENDLY_COMP = "Klippie"

MOD_META = 0x10000000
MOD_SHIFT = 0x02000000
KEY_V = 0x56
KEY_PERIOD = 0x2E
KEY_SEMICOLON = 0x3B

META_V = MOD_META | KEY_V
META_SHIFT_V = MOD_META | MOD_SHIFT | KEY_V
META_PERIOD = MOD_META | KEY_PERIOD
META_SEMICOLON = MOD_META | KEY_SEMICOLON


def send_daemon_command(payload: dict, timeout_s: float = 1.5) -> bool:
    sp = socket_path()
    if not sp.exists():
        return False
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout_s)
        sock.connect(str(sp))
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        sock.shutdown(socket.SHUT_WR)
        resp = sock.recv(256)
        sock.close()
        return resp.strip() == b"OK"
    except Exception:
        return False


class KlippieDaemon(QObject):
    """Persistent warm daemon owning the Wayland clipboard watcher, SQLite store, hotkeys, and panel."""

    _historyChanged = pyqtSignal()
    _kgaOwnerChanged = pyqtSignal()

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self._app = app
        self._store = ClipboardStore()
        self._panel = KlippiePanel(self._store)
        self._panel.pasteClipRequested.connect(self._on_paste_clip)
        self._panel.insertTextRequested.connect(self._on_insert_text)

        self._historyChanged.connect(self._on_history_changed_ui)
        self._kgaOwnerChanged.connect(self._schedule_kga_reregister)

        self._reregister_timer = QTimer(self)
        self._reregister_timer.setSingleShot(True)
        self._reregister_timer.setInterval(300)
        self._reregister_timer.timeout.connect(self._register_global_shortcuts)

        # Native Wayland ext-data-control-v1 watcher & multi-MIME server
        self._clip = WaylandClipboardClient(
            on_text_copied=self._on_external_text_copied,
            on_image_copied=self._on_external_image_copied,
            should_seed_initial=lambda: self._store.item_count() == 0,
        )
        ok = self._clip.start()
        print(f"[klippie] Wayland ext-data-control-v1 active={ok} layer_shell={LAYER_SHELL.enabled}", flush=True)

        # Local UNIX IPC socket for CLI commands
        sp = str(socket_path())
        QLocalServer.removeServer(sp)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)
        if not self._server.listen(sp):
            raise RuntimeError(f"Failed to listen on {sp}: {self._server.errorString()}")
        os.chmod(sp, 0o600)

        self._watch_kglobalaccel_owner()
        self._register_global_shortcuts()

    def shutdown(self) -> None:
        self._clip.stop()
        self._store.close()

    # --- External clipboard captures (called from watcher worker thread) ---

    def _on_external_text_copied(self, plain_text: str, html_text: str | None) -> None:
        item = self._store.add_text(plain_text, html_text)
        if item is not None:
            self._historyChanged.emit()

    def _on_external_image_copied(self, image_bytes: bytes, mime_type: str) -> None:
        item = self._store.add_image(image_bytes, mime_type)
        if item is not None:
            self._historyChanged.emit()

    @pyqtSlot()
    def _on_history_changed_ui(self) -> None:
        if self._panel.isVisible() and self._panel.active_tab == "clipboard":
            self._panel.reload_clipboard(reset_focus=False)

    # --- Deterministic Click-to-Paste & Emoji/Kaomoji/Symbol Insert ---

    def _on_paste_clip(self, item_id: int, plain_only: bool) -> None:
        item = self._store.get_item(item_id)
        self._panel.dismiss()
        if item is None:
            return

        # Float the clicked past entry to the top of the UI
        self._store.bump_to_top(item_id)

        # 1. Push exact content silently via ext-data-control-v1 (zero focus grab, zero re-encode!)
        if item.is_image and item.blob_path:
            p = Path(item.blob_path)
            if not p.is_file():
                return
            self._clip.set_image(p.read_bytes(), item.mime_type or "image/png")
        elif item.is_html and not plain_only and item.html_text:
            self._clip.set_html_and_text(item.html_text, item.plain_text or item.preview_text)
        else:
            text = item.plain_text if item.plain_text is not None else item.preview_text
            self._clip.set_plain_text(text)

        # 2. Wait briefly for KWin focus return + XWayland bridge sync, then inject Ctrl+V
        delay_ms = max(40, int(load_config().get("paste_delay_ms", 80)))
        if item.is_image:
            delay_ms = max(delay_ms, 120)
        QTimer.singleShot(delay_ms, self._inject_paste_async)

    def _on_insert_text(self, kind: str, value: str, label: str) -> None:
        self._store.record_recent(kind, value, label)
        prev_clip = self._clip.current_clipboard_snapshot()
        reopen = bool(load_config().get("emoji_reopen_after_insert", True))

        # Briefly hide panel so KWin restores focus to the target text box
        self._panel.hide_temporarily_for_insert()
        self._clip.set_plain_text(value)

        delay_ms = max(55, int(load_config().get("paste_delay_ms", 80)))

        def _do_paste() -> None:
            inject_ctrl_v()
            # Restore user's previous clipboard after target app reads the inserted glyph
            if prev_clip:
                QTimer.singleShot(140, lambda snap=prev_clip: self._clip.set_selection(snap, internal=True))
            if reopen:
                QTimer.singleShot(120, self._panel.reopen_at_last_position)

        QTimer.singleShot(delay_ms, _do_paste)

    @staticmethod
    def _inject_paste_async() -> None:
        threading.Thread(target=inject_ctrl_v, daemon=True, name="klippie-paste").start()

    # --- KGlobalAccel Self-Healing Registration ---

    def _watch_kglobalaccel_owner(self) -> None:
        try:
            QDBusConnection.sessionBus().connect(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "NameOwnerChanged",
                self._on_dbus_name_owner_changed,
            )
        except Exception as exc:
            print(f"[klippie] NameOwnerChanged watch note: {exc}", file=sys.stderr, flush=True)

    @pyqtSlot(str, str, str)
    def _on_dbus_name_owner_changed(self, name: str, old_owner: str, new_owner: str) -> None:
        if name == "org.kde.kglobalaccel" and new_owner:
            print(
                f"[klippie] kglobalaccel owner changed ({old_owner or 'none'} -> {new_owner}); re-registering",
                flush=True,
            )
            self._kgaOwnerChanged.emit()

    @pyqtSlot()
    def _schedule_kga_reregister(self) -> None:
        self._reregister_timer.start()

    def _register_global_shortcuts(self) -> None:
        """Register Meta+V (Clipboard) and Meta+. / Meta+; (Emoji & more) directly with KGlobalAccel."""
        try:
            from gi.repository import Gio, GLib

            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

            def kga(method: str, sig: str, args: tuple):
                return bus.call_sync(
                    "org.kde.kglobalaccel",
                    "/kglobalaccel",
                    "org.kde.KGlobalAccel",
                    method,
                    GLib.Variant(sig, args),
                    None,
                    Gio.DBusCallFlags.NONE,
                    3000,
                    None,
                )

            # Free Meta+V from plasmashell / legacy daemon, and Meta+. from KDE Emoji Selector
            foreign_releases = [
                (["plasmashell", "show-on-mouse-pos", "plasmashell", "Show Clipboard Items at Mouse Position"], [META_SHIFT_V]),
                (["bto-klipper-autopaste", "open-and-autopaste", "Klipper Auto-Paste", "Show Clipboard Menu with Auto-Paste"], []),
                (["org.kde.plasma.emojier.desktop", "_launch", "Emoji Selector", "Emoji Selector"], []),
            ]
            for fid, new_keys in foreign_releases:
                try:
                    kga("setForeignShortcut", "(asai)", (fid, new_keys))
                except Exception:
                    pass

            specs = [
                ("open_clipboard", "Open Clipboard History (Win+V)", [META_V]),
                ("open_emoji", "Open Emoji and More (Win+.)", [META_PERIOD, META_SEMICOLON]),
            ]
            for uid, label, default_keys in specs:
                aid = [COMP_ID, uid, FRIENDLY_COMP, label]
                kga("doRegister", "(as)", (aid,))
                res = kga("setShortcut", "(asaiu)", (aid, default_keys, 6))
                print(f"[klippie] Registered {uid}: {res.unpack()}", flush=True)

            QDBusConnection.sessionBus().disconnect(
                "org.kde.kglobalaccel",
                f"/component/{COMP_ID}",
                "org.kde.kglobalaccel.Component",
                "globalShortcutPressed",
                self._on_global_shortcut,
            )
            QDBusConnection.sessionBus().connect(
                "org.kde.kglobalaccel",
                f"/component/{COMP_ID}",
                "org.kde.kglobalaccel.Component",
                "globalShortcutPressed",
                self._on_global_shortcut,
            )
        except Exception as exc:
            print(f"[klippie] KGlobalAccel registration deferred: {exc}", file=sys.stderr, flush=True)
            QTimer.singleShot(1000, self._register_global_shortcuts)

    @pyqtSlot(str, str, "qlonglong")
    def _on_global_shortcut(self, component: str, action: str, _ts: int) -> None:
        if component != COMP_ID:
            return
        if action == "open_clipboard":
            QTimer.singleShot(0, lambda: self.dispatch({"action": "toggle", "tab": "clipboard"}))
        elif action == "open_emoji":
            QTimer.singleShot(0, lambda: self.dispatch({"action": "toggle", "tab": "home"}))

    # --- IPC Server ---

    def _on_connection(self) -> None:
        while self._server.hasPendingConnections():
            conn: QLocalSocket = self._server.nextPendingConnection()
            conn.disconnected.connect(conn.deleteLater)
            conn.readyRead.connect(lambda c=conn: self._handle_client(c))

    def _handle_client(self, conn: QLocalSocket) -> None:
        raw = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip()
        conn.write(b"OK\n")
        conn.flush()
        conn.disconnectFromServer()
        if not raw:
            return
        try:
            payload = json.loads(raw)
        except Exception:
            return
        QTimer.singleShot(0, lambda p=payload: self.dispatch(p))

    def dispatch(self, payload: dict) -> None:
        action = str(payload.get("action", "toggle"))
        tab = str(payload.get("tab", "clipboard"))

        if action == "close":
            self._panel.dismiss()
            return
        if action == "clear":
            self._store.clear_unpinned()
            if self._panel.isVisible():
                self._panel.reload_clipboard(reset_focus=True)
            return
        if action == "open":
            self._panel.open_at_smart_position(tab)
            return
        if action == "toggle":
            if self._panel.isVisible():
                # Win11 rule: pressing Win+V while already on Clipboard toggles closed;
                # pressing Win+. while on Home/Emoji toggles closed; switching tabs otherwise.
                if (tab == "clipboard" and self._panel.active_tab == "clipboard") or (
                    tab == "home" and self._panel.active_tab in ("home", "emoji", "kaomoji", "symbols")
                ):
                    self._panel.dismiss()
                    return
                self._panel.switch_tab(tab)
                return
            self._panel.open_at_smart_position(tab)


def run_daemon() -> int:
    # Enable LayerShellQt BEFORE QApplication construction for exact Wayland (x, y) positioning
    LAYER_SHELL.use_layer_shell()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("klippie")
    app.setQuitOnLastWindowClosed(False)
    app.setQuitLockEnabled(False)
    icon_file = Path(__file__).resolve().parents[2] / "assets" / "klippie.svg"
    if icon_file.exists():
        app.setWindowIcon(QIcon(str(icon_file)))

    # Zero-wakeup UNIX signal handling via socketpair + QSocketNotifier
    sig_r, sig_w = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    sig_r.setblocking(False)
    sig_w.setblocking(False)
    signal.set_wakeup_fd(sig_w.fileno(), warn_on_full_buffer=False)
    signal.signal(signal.SIGTERM, lambda *_: None)
    signal.signal(signal.SIGINT, lambda *_: None)

    sig_notifier = QSocketNotifier(sig_r.fileno(), QSocketNotifier.Type.Read, app)

    def _on_unix_signal() -> None:
        try:
            sig_r.recv(64)
        except OSError:
            pass
        app.quit()

    sig_notifier.activated.connect(_on_unix_signal)

    daemon = KlippieDaemon(app)
    try:
        return app.exec()
    finally:
        daemon.shutdown()
        signal.set_wakeup_fd(-1)
        sig_r.close()
        sig_w.close()
