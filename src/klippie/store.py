"""Self-contained SQLite WAL clipboard & recents store with generation counters and orphan cleanup."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import html
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import uuid

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter

from .config import blobs_dir, db_path, load_config, thumbs_dir

_TAG_RE = re.compile(r"<[^>]+>")
_STYLE_SCRIPT_RE = re.compile(r"<(style|script)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_URL_RE = re.compile(r"https?://[^\s<>\"'`]+", re.IGNORECASE)


def extract_action_target(text: str | None) -> tuple[str, str] | None:
    """Return ('url', url) or ('path', abs_path) if text contains an openable URL or existing local path."""
    if not text:
        return None
    s = text.strip()
    if not s:
        return None
    m = _URL_RE.search(s)
    if m:
        url = m.group(0).rstrip(".,;:!?)]}>\"'")
        if url:
            return ("url", url)
    # Single-line local path (e.g. /home/... or ~/...)
    if "\n" not in s and len(s) < 512:
        cand = s.strip("\"'")
        if cand.startswith(("~/", "/")):
            try:
                p = Path(cand).expanduser()
                if p.exists():
                    return ("path", str(p))
            except OSError:
                pass
    return None


@dataclass(slots=True)
class ClipItem:
    id: int
    kind: str  # "text", "html", "image"
    preview_text: str
    plain_text: str | None
    html_text: str | None
    mime_type: str
    blob_path: str | None
    thumb_path: str | None
    width: int
    height: int
    byte_size: int
    pinned: bool
    created_at: float

    @property
    def is_html(self) -> bool:
        return self.kind == "html" and bool(self.html_text)

    @property
    def is_image(self) -> bool:
        return self.kind == "image" and bool(self.blob_path)

    def matches_filter(self, query_lower: str) -> bool:
        if not query_lower:
            return True
        if self.is_image:
            meta = f"image png {self.width}x{self.height} {self.width} {self.height}"
            return query_lower in meta
        hay = (self.plain_text or self.preview_text).lower()
        return query_lower in hay

    def human_size(self) -> str:
        b = self.byte_size
        if b < 1024:
            return f"{b} B"
        if b < 1024 * 1024:
            return f"{b / 1024:.0f} KB"
        return f"{b / (1024 * 1024):.1f} MB"


def strip_html_to_plain(raw_html: str) -> str:
    """Fallback HTML->plain text conversion when text/plain was not offered alongside text/html."""
    cleaned = _STYLE_SCRIPT_RE.sub("", raw_html)
    cleaned = re.sub(r"<(br|p|div|li|tr|h[1-6])\b[^>]*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = _TAG_RE.sub("", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [ln.rstrip() for ln in cleaned.replace("\r\n", "\n").replace("\r", "\n").splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def make_preview_text(plain: str) -> str:
    """Normalize line breaks and cap stored preview length for instant card rendering."""
    normalized = plain.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    while len(lines) > 1 and not lines[0].strip():
        lines.pop(0)
    return "\n".join(lines[:6])[:600]


def _render_image_thumb(image_bytes: bytes, mime_type: str, out_path: Path) -> tuple[int, int, str | None]:
    """Decode image once on copy, composite alpha over #D3D3D3 (Win11), atomically save 2.5x PNG thumb."""
    fmt = "PNG" if "png" in mime_type.lower() else None
    img = QImage.fromData(image_bytes, fmt) if fmt else QImage.fromData(image_bytes)
    if img.isNull():
        img = QImage.fromData(image_bytes)
    if img.isNull():
        return 0, 0, None
    orig_w, orig_h = img.width(), img.height()

    max_h = 170
    max_w = 560
    if orig_h > max_h or orig_w > max_w:
        scaled = img.scaled(
            max_w,
            max_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    else:
        scaled = img

    if scaled.hasAlphaChannel():
        composed = QImage(scaled.size(), QImage.Format.Format_RGB32)
        composed.fill(QColor("#D3D3D3"))
        painter = QPainter(composed)
        painter.drawImage(0, 0, scaled)
        painter.end()
        scaled = composed

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".tmp.png")
    if scaled.save(str(tmp_path), "PNG", 85):
        try:
            tmp_path.replace(out_path)
            return orig_w, orig_h, str(out_path)
        except OSError:
            tmp_path.unlink(missing_ok=True)
    else:
        tmp_path.unlink(missing_ok=True)
    return orig_w, orig_h, None


class ClipboardStore:
    """Thread-safe SQLite WAL store with generation counters for zero-cost UI caching."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or db_path()
        self._blobs = blobs_dir() if path is None else self._path.parent / "blobs"
        self._thumbs = thumbs_dir() if path is None else self._path.parent / "thumbs"
        self._blobs.mkdir(parents=True, exist_ok=True)
        self._thumbs.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._history_gen = 1
        self._recents_gen: dict[str, int] = {"emoji": 1, "kaomoji": 1, "symbol": 1}
        self._con = sqlite3.connect(str(self._path), check_same_thread=False, timeout=5.0)
        self._con.row_factory = sqlite3.Row
        try:
            os.chmod(self._path, 0o600)
        except OSError:
            pass
        self._init_schema()
        self._sweep_orphans()

    @property
    def history_gen(self) -> int:
        with self._lock:
            return self._history_gen

    def recents_gen(self, kind: str) -> int:
        with self._lock:
            return self._recents_gen.get(kind, 1)

    def _bump_history_gen(self) -> None:
        self._history_gen += 1

    def _init_schema(self) -> None:
        with self._lock:
            self._con.execute("PRAGMA journal_mode=WAL")
            self._con.execute("PRAGMA synchronous=NORMAL")
            self._con.execute(
                """
                CREATE TABLE IF NOT EXISTS items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    preview_text TEXT NOT NULL,
                    plain_text TEXT,
                    html_text TEXT,
                    mime_type TEXT NOT NULL,
                    blob_path TEXT,
                    thumb_path TEXT,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    byte_size INTEGER NOT NULL DEFAULT 0,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                )
                """
            )
            self._con.execute(
                """
                CREATE TABLE IF NOT EXISTS recents (
                    kind TEXT NOT NULL,
                    value TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    last_used REAL NOT NULL,
                    PRIMARY KEY (kind, value)
                )
                """
            )
            self._con.execute(
                "CREATE INDEX IF NOT EXISTS idx_items_created ON items(created_at DESC, id DESC)"
            )
            self._con.commit()

    def _sweep_orphans(self) -> None:
        """Remove unreferenced blob/thumb files left behind by any interrupted write or crash."""
        with self._lock:
            rows = self._con.execute("SELECT blob_path, thumb_path FROM items").fetchall()
            live: set[str] = set()
            for r in rows:
                if r["blob_path"]:
                    live.add(str(r["blob_path"]))
                if r["thumb_path"]:
                    live.add(str(r["thumb_path"]))
        for directory in (self._blobs, self._thumbs):
            try:
                for entry in directory.iterdir():
                    if entry.is_file() and str(entry) not in live:
                        entry.unlink(missing_ok=True)
            except OSError:
                pass

    def close(self) -> None:
        with self._lock:
            self._con.close()

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> ClipItem:
        return ClipItem(
            id=int(row["id"]),
            kind=str(row["kind"]),
            preview_text=str(row["preview_text"]),
            plain_text=row["plain_text"],
            html_text=row["html_text"],
            mime_type=str(row["mime_type"]),
            blob_path=row["blob_path"],
            thumb_path=row["thumb_path"],
            width=int(row["width"]),
            height=int(row["height"]),
            byte_size=int(row["byte_size"]),
            pinned=bool(row["pinned"]),
            created_at=float(row["created_at"]),
        )

    def item_count(self) -> int:
        with self._lock:
            row = self._con.execute("SELECT COUNT(*) FROM items").fetchone()
            return int(row[0]) if row else 0

    def add_text(self, plain_text: str, html_text: str | None = None) -> ClipItem | None:
        if not plain_text and html_text:
            plain_text = strip_html_to_plain(html_text)
        if not plain_text or not plain_text.strip():
            return None

        max_bytes = int(load_config().get("max_item_bytes", 12 * 1024 * 1024))
        raw_size = len(plain_text.encode("utf-8")) + (len(html_text.encode("utf-8")) if html_text else 0)
        if raw_size > max_bytes:
            return None

        kind = "html" if (html_text and html_text.strip()) else "text"
        mime = "text/html" if kind == "html" else "text/plain"
        preview = make_preview_text(plain_text)
        now = time.time()

        with self._lock:
            cur = self._con.execute(
                """
                INSERT INTO items (kind, preview_text, plain_text, html_text, mime_type, byte_size, pinned, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (kind, preview, plain_text, html_text if kind == "html" else None, mime, raw_size, now),
            )
            item_id = int(cur.lastrowid)
            self._con.commit()
            self._prune_unpinned_locked()
            self._bump_history_gen()
            row = self._con.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            return self._row_to_item(row) if row else None

    def add_image(self, image_bytes: bytes, mime_type: str = "image/png") -> ClipItem | None:
        if not image_bytes:
            return None
        max_bytes = int(load_config().get("max_item_bytes", 12 * 1024 * 1024))
        if len(image_bytes) > max_bytes:
            return None

        ext = ".png"
        if "jpeg" in mime_type or "jpg" in mime_type:
            ext = ".jpg"
        elif "webp" in mime_type:
            ext = ".webp"
        elif "bmp" in mime_type:
            ext = ".bmp"

        token = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:10]}"
        blob_file = self._blobs / f"{token}{ext}"
        tmp_blob = blob_file.with_suffix(".tmp")
        thumb_file = self._thumbs / f"{token}.png"
        try:
            tmp_blob.write_bytes(image_bytes)
            tmp_blob.replace(blob_file)
        except OSError:
            tmp_blob.unlink(missing_ok=True)
            return None

        w, h, thumb_path = _render_image_thumb(image_bytes, mime_type, thumb_file)
        if w == 0 or h == 0:
            blob_file.unlink(missing_ok=True)
            thumb_file.unlink(missing_ok=True)
            return None

        now = time.time()
        with self._lock:
            cur = self._con.execute(
                """
                INSERT INTO items (
                    kind, preview_text, plain_text, html_text, mime_type,
                    blob_path, thumb_path, width, height, byte_size, pinned, created_at
                )
                VALUES ('image', '', NULL, NULL, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (mime_type, str(blob_file), thumb_path, w, h, len(image_bytes), now),
            )
            item_id = int(cur.lastrowid)
            self._con.commit()
            self._prune_unpinned_locked()
            self._bump_history_gen()
            row = self._con.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            return self._row_to_item(row) if row else None

    def list_items(self) -> list[ClipItem]:
        with self._lock:
            rows = self._con.execute(
                "SELECT * FROM items ORDER BY created_at DESC, id DESC"
            ).fetchall()
            return [self._row_to_item(r) for r in rows]

    def get_item(self, item_id: int) -> ClipItem | None:
        with self._lock:
            row = self._con.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            return self._row_to_item(row) if row else None

    def unpinned_count(self) -> int:
        with self._lock:
            row = self._con.execute("SELECT COUNT(*) FROM items WHERE pinned = 0").fetchone()
            return int(row[0]) if row else 0

    def update_text(self, item_id: int, new_text: str) -> ClipItem | None:
        """Update an existing text/HTML item in place (preserving pin state and ordering)."""
        if not new_text or not new_text.strip():
            return None
        preview = make_preview_text(new_text)
        raw_size = len(new_text.encode("utf-8"))
        with self._lock:
            row = self._con.execute("SELECT kind FROM items WHERE id = ?", (item_id,)).fetchone()
            if not row or row["kind"] == "image":
                return None
            self._con.execute(
                """
                UPDATE items
                SET kind = 'text', preview_text = ?, plain_text = ?, html_text = NULL,
                    mime_type = 'text/plain', byte_size = ?
                WHERE id = ?
                """,
                (preview, new_text, raw_size, item_id),
            )
            self._con.commit()
            self._bump_history_gen()
            updated = self._con.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
            return self._row_to_item(updated) if updated else None

    def bump_to_top(self, item_id: int) -> bool:
        """Float an existing item to the very top of history (preserving pin state)."""
        with self._lock:
            row = self._con.execute("SELECT id, created_at FROM items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return False
            top = self._con.execute(
                "SELECT id, created_at FROM items ORDER BY created_at DESC, id DESC LIMIT 1"
            ).fetchone()
            if top and int(top["id"]) == item_id:
                return False
            max_ts = float(top["created_at"]) if top else 0.0
            new_ts = max(time.time(), max_ts + 0.001)
            self._con.execute("UPDATE items SET created_at = ? WHERE id = ?", (new_ts, item_id))
            self._con.commit()
            self._bump_history_gen()
            return True

    def toggle_pin(self, item_id: int) -> bool | None:
        with self._lock:
            row = self._con.execute("SELECT pinned FROM items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return None
            new_val = 0 if row["pinned"] else 1
            self._con.execute("UPDATE items SET pinned = ? WHERE id = ?", (new_val, item_id))
            self._con.commit()
            if new_val == 0:
                self._prune_unpinned_locked()
            self._bump_history_gen()
            return bool(new_val)

    def delete_item(self, item_id: int) -> bool:
        with self._lock:
            row = self._con.execute(
                "SELECT blob_path, thumb_path FROM items WHERE id = ?", (item_id,)
            ).fetchone()
            if not row:
                return False
            self._con.execute("DELETE FROM items WHERE id = ?", (item_id,))
            self._con.commit()
            self._unlink_paths(row["blob_path"], row["thumb_path"])
            self._bump_history_gen()
            return True

    def clear_unpinned(self) -> int:
        with self._lock:
            rows = self._con.execute(
                "SELECT blob_path, thumb_path FROM items WHERE pinned = 0"
            ).fetchall()
            cur = self._con.execute("DELETE FROM items WHERE pinned = 0")
            self._con.commit()
            for r in rows:
                self._unlink_paths(r["blob_path"], r["thumb_path"])
            if cur.rowcount:
                self._bump_history_gen()
            return int(cur.rowcount)

    def _prune_unpinned_locked(self) -> None:
        cap = max(5, int(load_config().get("max_unpinned_items", 25)))
        rows = self._con.execute(
            """
            SELECT id, blob_path, thumb_path FROM items
            WHERE pinned = 0
            ORDER BY created_at DESC, id DESC
            LIMIT -1 OFFSET ?
            """,
            (cap,),
        ).fetchall()
        if not rows:
            return
        ids = [(r["id"],) for r in rows]
        self._con.executemany("DELETE FROM items WHERE id = ?", ids)
        self._con.commit()
        for r in rows:
            self._unlink_paths(r["blob_path"], r["thumb_path"])

    @staticmethod
    def _unlink_paths(*paths: str | None) -> None:
        for p in paths:
            if p:
                try:
                    Path(p).unlink(missing_ok=True)
                except OSError:
                    pass

    # --- Emoji / Kaomoji / Symbol Recents ---

    def record_recent(self, kind: str, value: str, label: str = "") -> None:
        with self._lock:
            self._con.execute(
                """
                INSERT INTO recents (kind, value, label, last_used)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(kind, value) DO UPDATE SET
                    last_used = excluded.last_used,
                    label = CASE WHEN excluded.label != '' THEN excluded.label ELSE recents.label END
                """,
                (kind, value, label, time.time()),
            )
            self._con.execute(
                """
                DELETE FROM recents
                WHERE kind = ? AND value NOT IN (
                    SELECT value FROM recents WHERE kind = ? ORDER BY last_used DESC LIMIT 36
                )
                """,
                (kind, kind),
            )
            self._con.commit()
            self._recents_gen[kind] = self._recents_gen.get(kind, 1) + 1

    def list_recents(self, kind: str, limit: int = 24) -> list[tuple[str, str]]:
        with self._lock:
            rows = self._con.execute(
                "SELECT value, label FROM recents WHERE kind = ? ORDER BY last_used DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
            return [(str(r["value"]), str(r["label"])) for r in rows]


def content_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
