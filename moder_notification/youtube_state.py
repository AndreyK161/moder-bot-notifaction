import sqlite3
import time
from pathlib import Path


class YouTubeState:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, timeout=30)
        with self._db:
            self._db.execute("""
                CREATE TABLE IF NOT EXISTS channels (
                    handle TEXT PRIMARY KEY,
                    started_at REAL NOT NULL
                )
            """)
            self._db.execute("""
                CREATE TABLE IF NOT EXISTS deliveries (
                    channel TEXT NOT NULL,
                    comment TEXT NOT NULL,
                    chat INTEGER NOT NULL,
                    part INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    sent INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (channel, comment, chat, part)
                )
            """)

    def start_channel(self, handle: str) -> float:
        with self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO channels VALUES (?, ?)", (handle, time.time()),
            )
        return self._db.execute(
            "SELECT started_at FROM channels WHERE handle = ?", (handle,),
        ).fetchone()[0]

    def enqueue(self, channel: str, comment: str, chats: tuple[int, ...], messages: list[str]):
        rows = [
            (channel, comment, chat, part, message)
            for chat in chats
            for part, message in enumerate(messages)
        ]
        with self._db:
            self._db.executemany(
                "INSERT OR IGNORE INTO deliveries "
                "(channel, comment, chat, part, message) VALUES (?, ?, ?, ?, ?)", rows,
            )

    def pending(self, chat_ids: tuple[int, ...]):
        if not chat_ids:
            return []
        placeholders = ",".join("?" for _ in chat_ids)
        return self._db.execute(
            "SELECT rowid, chat, message FROM deliveries "
            f"WHERE sent = 0 AND chat IN ({placeholders}) ORDER BY rowid LIMIT 100",
            chat_ids,
        ).fetchall()

    def mark_sent(self, delivery_id: int):
        with self._db:
            self._db.execute(
                "UPDATE deliveries SET sent = 1, message = '' WHERE rowid = ?", (delivery_id,),
            )

    def close(self):
        self._db.close()
