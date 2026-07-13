"""
Safe Comment Reply Queue

Tracks social media commenters who have asked for product info (e.g. "link?", "where to buy?")
and queues a single, manually-reviewed reply per user per post.

Design principles:
  ✔  NO automatic unsolicited DMs — all replies are manually reviewed first.
  ✔  One reply per (user, post) combination — no spam, no duplicates.
  ✔  Queue is persisted to SQLite via the main DBManager.
  ✔  Operators review and approve replies from the GUI before they are sent.
  ✔  Reply history is kept indefinitely for audit purposes.
"""

import re
import json
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger("AmazonPinterestBot")

# ─────────────────────────────────────────────────────────────────────────────
# Trigger detection
# ─────────────────────────────────────────────────────────────────────────────
TRIGGER_PATTERNS = [
    r"\blink\?",
    r"\bwhere\s+(to\s+)?buy\b",
    r"\bprice\?",
    r"\bhow\s+much\b",
    r"\bbuy\s+(this|it|one)\b",
    r"\bwant\s+(this|it|one)\b",
    r"\bsend\s+link\b",
    r"\bshare\s+(the\s+)?link\b",
    r"\bcan\s+i\s+(get|have|buy)\b",
    r"\bwhere\s+(can\s+i|do\s+i)\b",
    r"\bavailable\b.*\?",
    r"\bpurchase\b.*\?",
    r"\bsource\b.*\?",
    r"\border\b.*\?",
    r"\binterested\b",
    r"\bmust\s+have\b",
    r"\bneed\s+(this|it|one)\b",
    r"\bgive\s+(me\s+)?link\b",
    r"\bdm\s+me\b",
]

_COMPILED_TRIGGERS = [re.compile(p, re.IGNORECASE) for p in TRIGGER_PATTERNS]


def is_purchase_intent(comment_text: str) -> bool:
    """Return True if the comment text signals purchase intent / request for a link."""
    for pattern in _COMPILED_TRIGGERS:
        if pattern.search(comment_text):
            return True
    return False


# ─────────────────────────────────────────────────────────────────────────────
# Reply templates
# ─────────────────────────────────────────────────────────────────────────────
REPLY_TEMPLATES = {
    "link_in_bio": "Hey {username}! 😊 You can find the link in our bio. Tap the link for the best price available right now! 🛒",
    "check_description": "Hi {username}! The link is in the description/caption above. Check it out for exclusive deals! 🔥",
    "dm_with_link": "Hey {username}! We'd love to help — check out the affiliate link in our bio for the best current price! ✨",
    "product_info": "Hi {username}! This is the {product_title}. You can grab it using the link in our bio for the best deal today! 🛍️",
}


def build_reply(username: str, template_key: str = "link_in_bio", **kwargs) -> str:
    """Format a reply template with the given username and optional extra fields."""
    template = REPLY_TEMPLATES.get(template_key, REPLY_TEMPLATES["link_in_bio"])
    return template.format(username=username, **kwargs)


# ─────────────────────────────────────────────────────────────────────────────
# Reply Queue Manager
# ─────────────────────────────────────────────────────────────────────────────
class ReplyQueueManager:
    """
    Manages the comment reply queue.

    All queue state is stored in the SQLite database via db_manager.
    Uses the ``reply_queue`` table (created lazily on first use).
    """

    TABLE_DDL = """
    CREATE TABLE IF NOT EXISTS reply_queue (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        profile         TEXT    NOT NULL,
        platform        TEXT    NOT NULL,
        post_id         TEXT    NOT NULL,
        commenter       TEXT    NOT NULL,
        comment_text    TEXT,
        suggested_reply TEXT,
        status          TEXT    DEFAULT 'Pending',
        created_at      TEXT,
        replied_at      TEXT
    );
    CREATE UNIQUE INDEX IF NOT EXISTS uq_reply_queue
        ON reply_queue (profile, platform, post_id, commenter);
    """

    def __init__(self, db_manager):
        self.db = db_manager
        self._ensure_table()

    def _ensure_table(self):
        """Create reply_queue table if it doesn't exist yet."""
        try:
            import sqlite3
            conn = sqlite3.connect(self.db.db_path)
            for stmt in self.TABLE_DDL.strip().split(";"):
                stmt = stmt.strip()
                if stmt:
                    conn.execute(stmt)
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"[ReplyQueue] Could not create reply_queue table: {e}")

    def _conn(self):
        import sqlite3
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # ── Enqueue ──────────────────────────────────────────────────────────────
    def enqueue(
        self,
        profile: str,
        platform: str,
        post_id: str,
        commenter: str,
        comment_text: str,
        suggested_reply: str = "",
    ) -> bool:
        """
        Add a reply to the queue.
        Returns True if added, False if already exists (no duplicates).
        """
        try:
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO reply_queue
                        (profile, platform, post_id, commenter, comment_text,
                         suggested_reply, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?)
                    """,
                    (profile, platform, post_id, commenter, comment_text,
                     suggested_reply, datetime.now().isoformat()),
                )
                added = conn.total_changes > 0
                conn.commit()
            if added:
                logger.info(f"[ReplyQueue] Queued reply for @{commenter} on {platform}/{post_id}")
            return added
        except Exception as e:
            logger.error(f"[ReplyQueue] enqueue failed: {e}")
            return False

    # ── Scan comment list ─────────────────────────────────────────────────────
    def scan_comments(
        self,
        profile: str,
        platform: str,
        post_id: str,
        comments: list[dict],
        product_title: str = "",
    ) -> int:
        """
        Scan a list of comment dicts (each with 'username' and 'text' keys)
        and enqueue purchase-intent commenters.

        Returns the number of new entries added.
        """
        added = 0
        for c in comments:
            username = c.get("username", "friend")
            text     = c.get("text", "")
            if is_purchase_intent(text):
                reply = build_reply(
                    username, "product_info", product_title=product_title[:60]
                ) if product_title else build_reply(username)
                if self.enqueue(profile, platform, post_id, username, text, reply):
                    added += 1
        return added

    # ── Pending items ─────────────────────────────────────────────────────────
    def get_pending(self, profile: str, limit: int = 50) -> list[dict]:
        """Return pending reply items for the given profile."""
        try:
            with self._conn() as conn:
                rows = conn.execute(
                    "SELECT * FROM reply_queue WHERE profile=? AND status='Pending' "
                    "ORDER BY created_at ASC LIMIT ?",
                    (profile, limit),
                ).fetchall()
            return [dict(r) for r in rows]
        except Exception as e:
            logger.error(f"[ReplyQueue] get_pending failed: {e}")
            return []

    # ── Approve / Mark sent ────────────────────────────────────────────────────
    def approve(self, item_id: int) -> bool:
        """Mark an item as Approved (ready to send on next cycle)."""
        return self._set_status(item_id, "Approved")

    def mark_sent(self, item_id: int) -> bool:
        """Mark an item as Sent after the reply has been posted."""
        try:
            with self._conn() as conn:
                conn.execute(
                    "UPDATE reply_queue SET status='Sent', replied_at=? WHERE id=?",
                    (datetime.now().isoformat(), item_id),
                )
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"[ReplyQueue] mark_sent failed: {e}")
            return False

    def dismiss(self, item_id: int) -> bool:
        """Dismiss (skip) an item without replying."""
        return self._set_status(item_id, "Dismissed")

    def _set_status(self, item_id: int, status: str) -> bool:
        try:
            with self._conn() as conn:
                conn.execute("UPDATE reply_queue SET status=? WHERE id=?", (status, item_id))
                conn.commit()
            return True
        except Exception as e:
            logger.error(f"[ReplyQueue] _set_status failed: {e}")
            return False

    # ── Statistics ────────────────────────────────────────────────────────────
    def get_stats(self, profile: str) -> dict:
        """Return basic stats for the queue panel header."""
        try:
            with self._conn() as conn:
                rows = conn.execute(
                    "SELECT status, COUNT(*) as n FROM reply_queue "
                    "WHERE profile=? GROUP BY status",
                    (profile,),
                ).fetchall()
            stats = {r["status"]: r["n"] for r in rows}
            return {
                "pending":   stats.get("Pending", 0),
                "approved":  stats.get("Approved", 0),
                "sent":      stats.get("Sent", 0),
                "dismissed": stats.get("Dismissed", 0),
            }
        except Exception as e:
            logger.error(f"[ReplyQueue] get_stats failed: {e}")
            return {"pending": 0, "approved": 0, "sent": 0, "dismissed": 0}
