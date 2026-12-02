"""ฐานข้อมูล SQLite ขนาดเล็กสำหรับกันแจ้งเตือนคลิปซ้ำ"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from youtube import Video

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    video_id            TEXT PRIMARY KEY,
    youtube_channel_id  TEXT NOT NULL,
    title               TEXT NOT NULL,
    published_at        TEXT,
    discovered_at       TEXT NOT NULL,
    notified            INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos (youtube_channel_id);
CREATE INDEX IF NOT EXISTS idx_videos_notified ON videos (notified);

CREATE TABLE IF NOT EXISTS channel_state (
    youtube_channel_id  TEXT PRIMARY KEY,
    baseline_done       INTEGER NOT NULL DEFAULT 0
);
"""


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class VideoStore:
    """บันทึก video_id ที่เคยเห็นแล้ว กันการโพสต์ซ้ำ

    ใช้ PRIMARY KEY ของ video_id เป็นด่านสุดท้าย: ต่อให้เรียก add ซ้ำ
    ก็จะไม่เกิดแถวใหม่ และบอทจะไม่แจ้งเตือนคลิปเดิมอีก
    """

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def has_video(self, video_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM videos WHERE video_id = ? LIMIT 1", (video_id,)
        ).fetchone()
        return row is not None

    def add_video(self, video: Video, notified: bool) -> None:
        self._conn.execute(
            """
            INSERT OR IGNORE INTO videos
                (video_id, youtube_channel_id, title, published_at, discovered_at, notified)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                video.video_id,
                video.channel_id,
                video.title,
                video.published_at.isoformat(timespec="seconds"),
                _utcnow_iso(),
                1 if notified else 0,
            ),
        )
        self._conn.commit()

    def baseline_done(self, youtube_channel_id: str) -> bool:
        row = self._conn.execute(
            "SELECT baseline_done FROM channel_state WHERE youtube_channel_id = ?",
            (youtube_channel_id,),
        ).fetchone()
        return bool(row and row["baseline_done"])

    def mark_baseline_done(self, youtube_channel_id: str) -> None:
        self._conn.execute(
            """
            INSERT INTO channel_state (youtube_channel_id, baseline_done)
            VALUES (?, 1)
            ON CONFLICT(youtube_channel_id) DO UPDATE SET baseline_done = 1
            """,
            (youtube_channel_id,),
        )
        self._conn.commit()

    def stats(self) -> tuple[int, int]:
        total = self._conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        notified = self._conn.execute(
            "SELECT COUNT(*) FROM videos WHERE notified = 1"
        ).fetchone()[0]
        return int(total), int(notified)

    def close(self) -> None:
        self._conn.close()
