"""Native Wayland ext-data-control-v1 clipboard watcher (auto-reconnecting, burst-debounced) & multi-MIME server."""

from __future__ import annotations

import array
from collections.abc import Callable
import hashlib
import os
import select
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

from .config import load_config

INTERNAL_MARKER_MIME = "application/x-klippie-internal"
SECRET_MIMES = frozenset(
    {
        "x-kde-passwordManagerHint",
        "x-kde-passwordmanagerhint",
    }
)
SKIP_MIMES = frozenset(
    {
        INTERNAL_MARKER_MIME,
        "application/x-kde-onlyReplaceEmpty",
    }
)

_IMAGE_MIME_PRIORITY = ("image/png", "image/jpeg", "image/webp", "image/bmp")
_TEXT_MIME_PRIORITY = ("text/plain;charset=utf-8", "UTF8_STRING", "text/plain")
_HTML_MIMES = ("text/html", "text/html;charset=utf-8")

# Suppress double-emit bursts from Chromium/Electron/LibreOffice on a single Ctrl+C
_BURST_DEBOUNCE_S = 0.28


def _wl_str(s: str) -> bytes:
    raw = s.encode("utf-8") + b"\x00"
    pad = (4 - (len(raw) % 4)) % 4
    return struct.pack("<I", len(raw)) + raw + (b"\x00" * pad)


def _wl_msg(oid: int, op: int, payload: bytes = b"") -> bytes:
    return struct.pack("<II", oid, ((8 + len(payload)) << 16) | op) + payload


def _read_fd_bounded(r_fd: int, max_bytes: int, timeout_s: float = 2.0) -> bytes:
    chunks: list[bytes] = []
    total = 0
    deadline = time.monotonic() + timeout_s
    try:
        os.set_blocking(r_fd, False)
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            ready, _, _ = select.select([r_fd], [], [], min(0.2, rem))
            if not ready:
                continue
            try:
                data = os.read(r_fd, 65536)
            except BlockingIOError:
                continue
            except OSError:
                break
            if not data:
                break
            total += len(data)
            if total > max_bytes:
                return b""
            chunks.append(data)
    finally:
        try:
            os.close(r_fd)
        except OSError:
            pass
    return b"".join(chunks)


def _write_fd_async(w_fd: int, data: bytes) -> None:
    def _worker() -> None:
        try:
            os.set_blocking(w_fd, False)
            view = memoryview(data)
            sent = 0
            deadline = time.monotonic() + 15.0
            while sent < len(view):
                try:
                    n = os.write(w_fd, view[sent:])
                    if n <= 0:
                        break
                    sent += n
                except BlockingIOError:
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        break
                    _, ready, _ = select.select([], [w_fd], [], min(0.25, rem))
                    if not ready:
                        continue
        except OSError:
            pass
        finally:
            try:
                os.close(w_fd)
            except OSError:
                pass

    threading.Thread(target=_worker, daemon=True, name="klippie-wl-send").start()


def inject_ctrl_v() -> bool:
    """Inject a real hardware Ctrl+V keystroke via ydotoold (/dev/uinput)."""
    ydotool = shutil.which("ydotool") or "/usr/bin/ydotool"
    sock = os.environ.get("YDOTOOL_SOCKET") or f"/run/user/{os.getuid()}/.ydotool_socket"
    env = os.environ.copy()
    env["YDOTOOL_SOCKET"] = sock
    try:
        res = subprocess.run(
            [ydotool, "key", "29:1", "47:1", "47:0", "29:0"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
            timeout=3.0,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def _wl_copy_fallback(mime: str, data: bytes) -> bool:
    wl_copy = shutil.which("wl-copy")
    if not wl_copy:
        return False
    try:
        proc = subprocess.Popen(
            [wl_copy, "--type", mime],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
        assert proc.stdin is not None
        proc.stdin.write(data)
        proc.stdin.close()
        return True
    except Exception:
        return False


class WaylandClipboardClient:
    """Auto-reconnecting native ext-data-control-v1 Wayland clipboard watcher & multi-MIME server."""

    def __init__(
        self,
        on_text_copied: Callable[[str, str | None], None],
        on_image_copied: Callable[[bytes, str], None],
        should_seed_initial: Callable[[], bool] | None = None,
    ) -> None:
        self._on_text = on_text_copied
        self._on_image = on_image_copied
        self._should_seed_initial = should_seed_initial
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._sock: socket.socket | None = None
        self._send_lock = threading.Lock()
        self._burst_lock = threading.Lock()
        self._last_capture: tuple[str, float] = ("", 0.0)
        self._next_id = 7
        self._free_ids: list[int] = []
        self._device_id = 0
        self._manager_id = 0
        self._sources: dict[int, dict[str, bytes]] = {}
        self._known_source_ids: set[int] = set()
        self._last_external_mimes: dict[str, bytes] | None = None
        self._active = False
        self._wake_r, self._wake_w = os.pipe()

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> bool:
        if self._thread is not None and self._thread.is_alive():
            return self._active
        self._stop.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._supervisor_loop, daemon=True, name="klippie-wl-clip")
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._active

    def stop(self) -> None:
        self._stop.set()
        try:
            os.write(self._wake_w, b"x")
        except OSError:
            pass
        if self._thread is not None:
            self._thread.join(timeout=1.5)
        for fd in (self._wake_r, self._wake_w):
            try:
                os.close(fd)
            except OSError:
                pass

    def _alloc_id(self) -> int:
        # Caller MUST hold self._send_lock; libwayland-server requires strictly contiguous new_id allocation
        if self._free_ids:
            return self._free_ids.pop()
        oid = self._next_id
        self._next_id += 1
        return oid

    def _send(self, payload: bytes, fd: int | None = None) -> bool:
        with self._send_lock:
            sock = self._sock
            if sock is None:
                return False
            try:
                if fd is not None:
                    anc = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))]
                    sock.sendmsg([payload], anc)
                else:
                    sock.sendall(payload)
                return True
            except OSError:
                return False

    def _is_burst_duplicate(self, payload: bytes) -> bool:
        digest = hashlib.blake2b(payload, digest_size=16).hexdigest()
        now = time.monotonic()
        with self._burst_lock:
            prev_digest, prev_t = self._last_capture
            if digest == prev_digest and (now - prev_t) < _BURST_DEBOUNCE_S:
                return True
            self._last_capture = (digest, now)
            return False

    def set_selection(self, mime_map: dict[str, bytes], *, internal: bool = True) -> bool:
        """Publish multi-MIME clipboard selection silently with zero focus grab."""
        if not mime_map:
            return False
        full_map = dict(mime_map)
        if internal:
            full_map[INTERNAL_MARKER_MIME] = b"1"

        if self._active and self._manager_id and self._device_id:
            with self._send_lock:
                # Safety cap (KWin normally cancels superseded sources automatically via source.cancelled)
                while len(self._sources) >= 8:
                    old_id = min(self._sources)
                    self._sources.pop(old_id, None)
                    try:
                        assert self._sock is not None
                        self._sock.sendall(_wl_msg(old_id, 1))  # source.destroy()
                    except OSError:
                        break

                src_id = self._alloc_id()
                self._sources[src_id] = full_map
                self._known_source_ids.add(src_id)
                buf = bytearray(_wl_msg(self._manager_id, 0, struct.pack("<I", src_id)))
                for mime in full_map:
                    buf.extend(_wl_msg(src_id, 0, _wl_str(mime)))
                buf.extend(_wl_msg(self._device_id, 0, struct.pack("<I", src_id)))
                try:
                    assert self._sock is not None
                    self._sock.sendall(bytes(buf))
                    return True
                except OSError:
                    self._sources.pop(src_id, None)

        for pref in ("image/png", "text/plain;charset=utf-8", "text/plain"):
            if pref in mime_map:
                return _wl_copy_fallback(pref, mime_map[pref])
        first_mime, first_bytes = next(iter(mime_map.items()))
        return _wl_copy_fallback(first_mime, first_bytes)

    def set_plain_text(self, text: str) -> bool:
        raw = text.encode("utf-8")
        return self.set_selection(
            {
                "text/plain;charset=utf-8": raw,
                "text/plain": raw,
                "UTF8_STRING": raw,
            },
            internal=True,
        )

    def set_html_and_text(self, html_text: str, plain_text: str) -> bool:
        html_raw = html_text.encode("utf-8")
        plain_raw = plain_text.encode("utf-8")
        return self.set_selection(
            {
                "text/html": html_raw,
                "text/html;charset=utf-8": html_raw,
                "text/plain;charset=utf-8": plain_raw,
                "text/plain": plain_raw,
                "UTF8_STRING": plain_raw,
            },
            internal=True,
        )

    def set_image(self, image_bytes: bytes, mime_type: str = "image/png") -> bool:
        return self.set_selection({mime_type: image_bytes}, internal=True)

    def current_clipboard_snapshot(self) -> dict[str, bytes] | None:
        with self._send_lock:
            if self._sources:
                latest_id = max(self._sources)
                snap = {k: v for k, v in self._sources[latest_id].items() if k != INTERNAL_MARKER_MIME}
                if snap:
                    return snap
        return dict(self._last_external_mimes) if self._last_external_mimes else None

    def _connect_and_bind(self) -> tuple[socket.socket, int, int] | None:
        runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        display = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        sock_path = os.path.join(runtime, display)
        if not os.path.exists(sock_path):
            return None
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(sock_path)
        s.settimeout(2.0)

        s.sendall(_wl_msg(1, 1, struct.pack("<I", 2)) + _wl_msg(1, 0, struct.pack("<I", 3)))
        globals_map: dict[str, tuple[int, int]] = {}
        buf = b""
        done = False
        while not done:
            chunk = s.recv(65536)
            if not chunk:
                s.close()
                return None
            buf += chunk
            off = 0
            while off + 8 <= len(buf):
                oid, sz_op = struct.unpack_from("<II", buf, off)
                sz, op = sz_op >> 16, sz_op & 0xFFFF
                if off + sz > len(buf):
                    break
                p = buf[off + 8 : off + sz]
                if oid == 2 and op == 0:
                    name, slen = struct.unpack_from("<II", p, 0)
                    iface = p[8 : 8 + slen - 1].decode("utf-8", "ignore")
                    ver = struct.unpack_from("<I", p, 8 + ((slen + 3) & ~3))[0]
                    globals_map[iface] = (name, ver)
                elif oid == 3 and op == 0:
                    done = True
                off += sz
            buf = buf[off:]

        if "wl_seat" not in globals_map or "ext_data_control_manager_v1" not in globals_map:
            s.close()
            return None

        seat_name, seat_ver = globals_map["wl_seat"]
        dc_name, dc_ver = globals_map["ext_data_control_manager_v1"]
        seat_id = 4
        mgr_id = 5
        dev_id = 6
        s.sendall(
            _wl_msg(2, 0, struct.pack("<I", seat_name) + _wl_str("wl_seat") + struct.pack("<II", min(seat_ver, 7), seat_id))
            + _wl_msg(
                2,
                0,
                struct.pack("<I", dc_name)
                + _wl_str("ext_data_control_manager_v1")
                + struct.pack("<II", dc_ver, mgr_id),
            )
            + _wl_msg(mgr_id, 1, struct.pack("<II", dev_id, seat_id))
        )
        s.settimeout(None)
        return s, mgr_id, dev_id

    def _receive_offer_mime(self, offer_id: int, mime: str, max_bytes: int) -> bytes:
        r_fd, w_fd = os.pipe()
        sent = self._send(_wl_msg(offer_id, 0, _wl_str(mime)), fd=w_fd)
        try:
            os.close(w_fd)
        except OSError:
            pass
        if not sent:
            try:
                os.close(r_fd)
            except OSError:
                pass
            return b""
        return _read_fd_bounded(r_fd, max_bytes=max_bytes, timeout_s=2.0)

    def _destroy_offer(self, offer_id: int) -> None:
        self._send(_wl_msg(offer_id, 1))

    def _handle_selection_offer(self, offer_id: int, mimes: list[str], initial: bool) -> None:
        try:
            mime_set = set(mimes)
            if not mime_set:
                return
            if mime_set & SKIP_MIMES or mime_set & SECRET_MIMES:
                return

            max_bytes = int(load_config().get("max_item_bytes", 12 * 1024 * 1024))
            allow_record = (not initial) or bool(self._should_seed_initial and self._should_seed_initial())

            # Image first (fall through to text if image stream was empty)
            img_mime = next((m for m in _IMAGE_MIME_PRIORITY if m in mime_set), None)
            if img_mime is not None:
                data = self._receive_offer_mime(offer_id, img_mime, max_bytes)
                if data:
                    self._last_external_mimes = {img_mime: data}
                    if allow_record and not self._is_burst_duplicate(data):
                        self._on_image(data, img_mime)
                    return

            html_mime = next((m for m in _HTML_MIMES if m in mime_set), None)
            text_mime = next((m for m in _TEXT_MIME_PRIORITY if m in mime_set), None)
            if html_mime is None and text_mime is None:
                return

            plain_bytes = self._receive_offer_mime(offer_id, text_mime, max_bytes) if text_mime else b""
            html_bytes = self._receive_offer_mime(offer_id, html_mime, max_bytes) if html_mime else b""
            plain_str = plain_bytes.decode("utf-8", errors="replace") if plain_bytes else ""
            html_str = html_bytes.decode("utf-8", errors="replace") if html_bytes else None

            if not plain_str and not html_str:
                return

            snap: dict[str, bytes] = {}
            if html_bytes:
                snap["text/html"] = html_bytes
                snap["text/html;charset=utf-8"] = html_bytes
            if plain_bytes:
                snap["text/plain;charset=utf-8"] = plain_bytes
                snap["text/plain"] = plain_bytes
                snap["UTF8_STRING"] = plain_bytes
            if snap:
                self._last_external_mimes = snap

            digest_input = plain_bytes if plain_bytes else html_bytes
            if allow_record and not self._is_burst_duplicate(digest_input):
                self._on_text(plain_str, html_str)
        except Exception as exc:
            print(f"[klippie] selection capture error: {exc}", file=sys.stderr, flush=True)
        finally:
            self._destroy_offer(offer_id)

    def _supervisor_loop(self) -> None:
        """Keep ext-data-control-v1 connected with automatic backoff reconnect on compositor restarts."""
        backoff = 0.5
        first_attempt = True
        while not self._stop.is_set():
            connected = self._run_session()
            if first_attempt:
                first_attempt = False
                self._ready.set()
            if self._stop.is_set():
                break
            if connected:
                backoff = 0.5
                print("[klippie] Wayland ext-data-control-v1 disconnected; reconnecting...", flush=True)
            self._stop.wait(timeout=backoff)
            backoff = min(backoff * 2.0, 5.0)

    def _run_session(self) -> bool:
        conn = None
        try:
            conn = self._connect_and_bind()
        except Exception as exc:
            print(f"[klippie] ext-data-control-v1 connect note: {exc}", file=sys.stderr, flush=True)
        if conn is None:
            self._active = False
            self._ready.set()
            return False

        sock, mgr_id, dev_id = conn
        with self._send_lock:
            self._sock = sock
            self._manager_id = mgr_id
            self._device_id = dev_id
            self._next_id = 7
            self._free_ids.clear()
            self._sources.clear()
            self._known_source_ids.clear()
        self._active = True
        self._ready.set()

        offers: dict[int, list[str]] = {}
        buf = b""
        fds_queue: list[int] = []
        startup_deadline = time.monotonic() + 0.35

        try:
            while not self._stop.is_set():
                rlist, _, _ = select.select([sock, self._wake_r], [], [], 1.0)
                if self._wake_r in rlist:
                    break
                if sock not in rlist:
                    continue
                try:
                    msg, ancdata, _flags, _addr = sock.recvmsg(65536, socket.CMSG_SPACE(64 * 4))
                except OSError:
                    break
                if not msg:
                    break
                for cmsg_level, cmsg_type, cmsg_data in ancdata:
                    if cmsg_level == socket.SOL_SOCKET and cmsg_type == socket.SCM_RIGHTS:
                        arr = array.array("i")
                        arr.frombytes(cmsg_data[: len(cmsg_data) - (len(cmsg_data) % arr.itemsize)])
                        fds_queue.extend(arr)
                buf += msg
                off = 0
                while off + 8 <= len(buf):
                    oid, sz_op = struct.unpack_from("<II", buf, off)
                    sz, op = sz_op >> 16, sz_op & 0xFFFF
                    if sz < 8 or off + sz > len(buf):
                        break
                    p = buf[off + 8 : off + sz]
                    off += sz

                    if oid == 1:  # wl_display events
                        if op == 0 and len(p) >= 12:  # wl_display::error(obj_id, code, message)
                            err_oid, err_code, slen = struct.unpack_from("<III", p, 0)
                            err_msg = p[12 : 12 + max(0, slen - 1)].decode("utf-8", "replace") if 12 + slen <= len(p) else ""
                            print(
                                f"[klippie] Wayland protocol error on obj={err_oid} code={err_code}: {err_msg}",
                                file=sys.stderr,
                                flush=True,
                            )
                        elif op == 1 and len(p) >= 4:  # wl_display::delete_id(id)
                            del_id = struct.unpack_from("<I", p, 0)[0]
                            if del_id >= 7:
                                with self._send_lock:
                                    self._known_source_ids.discard(del_id)
                                    if del_id not in self._sources and del_id not in self._free_ids:
                                        self._free_ids.append(del_id)
                    elif oid == dev_id:
                        if op == 0 and len(p) >= 4:  # data_offer(new_id)
                            offer_id = struct.unpack_from("<I", p, 0)[0]
                            offers[offer_id] = []
                        elif op == 1 and len(p) >= 4:  # selection(offer_id)
                            offer_id = struct.unpack_from("<I", p, 0)[0]
                            mimes = offers.pop(offer_id, None) if offer_id != 0 else None
                            if offer_id != 0 and mimes is not None:
                                is_initial = time.monotonic() < startup_deadline
                                threading.Thread(
                                    target=self._handle_selection_offer,
                                    args=(offer_id, mimes, is_initial),
                                    daemon=True,
                                    name="klippie-wl-read",
                                ).start()
                            elif offer_id != 0:
                                self._destroy_offer(offer_id)
                        elif op == 3 and len(p) >= 4:  # primary_selection(offer_id)
                            prim_id = struct.unpack_from("<I", p, 0)[0]
                            if prim_id != 0:
                                offers.pop(prim_id, None)
                                self._destroy_offer(prim_id)
                        elif op == 2:  # finished
                            return True
                    elif oid in offers:
                        if op == 0 and len(p) >= 4:
                            slen = struct.unpack_from("<I", p, 0)[0]
                            if slen > 0 and 4 + slen <= len(p):
                                mime = p[4 : 4 + slen - 1].decode("utf-8", "ignore")
                                offers[oid].append(mime)
                    elif oid in self._sources or oid in self._known_source_ids:
                        if op == 0 and len(p) >= 4:  # source.send(mime_type, fd)
                            slen = struct.unpack_from("<I", p, 0)[0]
                            mime = p[4 : 4 + slen - 1].decode("utf-8", "ignore") if slen > 0 else ""
                            send_fd = fds_queue.pop(0) if fds_queue else -1
                            if send_fd >= 0:
                                data = self._sources.get(oid, {}).get(mime, b"")
                                _write_fd_async(send_fd, data)
                        elif op == 1:  # source.cancelled()
                            with self._send_lock:
                                popped = self._sources.pop(oid, None)
                                if popped is not None and self._sock is not None:
                                    try:
                                        self._sock.sendall(_wl_msg(oid, 1))  # source.destroy()
                                    except OSError:
                                        pass
                buf = buf[off:]
        finally:
            self._active = False
            for fd in fds_queue:
                try:
                    os.close(fd)
                except OSError:
                    pass
            with self._send_lock:
                self._sock = None
                self._sources.clear()
                self._known_source_ids.clear()
            try:
                sock.close()
            except OSError:
                pass
        return True
