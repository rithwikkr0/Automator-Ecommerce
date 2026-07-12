import sqlite3
import os
import json
import logging
from datetime import datetime
from pathlib import Path
from src.core.crypt_utils import encrypt_value, decrypt_value

logger = logging.getLogger("AmazonPinterestBot")

class DBManager:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(DBManager, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, db_path=None):
        if self._initialized:
            return
        
        if db_path is None:
            db_dir = Path("c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/database")
            db_dir.mkdir(parents=True, exist_ok=True)
            self.db_path = str(db_dir / "bot.db")
        else:
            self.db_path = db_path
            
        self._init_db()
        self._initialized = True

    def _get_connection(self):
        import contextlib
        @contextlib.contextmanager
        def conn_ctx():
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()
        return conn_ctx()

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Enable Foreign Keys
            cursor.execute("PRAGMA foreign_keys = ON;")
            
            # 1. Settings Table (profile-scoped)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                profile TEXT,
                key TEXT,
                value TEXT,
                is_encrypted INTEGER DEFAULT 0,
                PRIMARY KEY (profile, key)
            )
            """)

            # 2. Jobs Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                profile TEXT,
                status TEXT DEFAULT 'Idle',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """)

            # 3. Products Table (raw metadata caching)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                asin TEXT PRIMARY KEY,
                marketplace TEXT,
                title TEXT,
                brand TEXT,
                price REAL,
                discount REAL,
                rating REAL,
                reviews_count INTEGER,
                availability TEXT,
                category TEXT,
                original_url TEXT,
                image_url TEXT,
                raw_metadata TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """)

            # 4. Queue Table (workflow state)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER,
                asin TEXT,
                affiliate_url TEXT,
                pin_title TEXT,
                pin_description TEXT,
                pin_keywords TEXT,
                pin_hashtags TEXT,
                pin_cta TEXT,
                pin_alt_text TEXT,
                board TEXT,
                image_path TEXT,
                status TEXT DEFAULT 'Pending', -- Pending, Approved, Running, Completed, Failed, Skipped
                attempts INTEGER DEFAULT 0,
                error_message TEXT,
                scheduled_time TEXT,
                processed_at TEXT,
                FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE,
                FOREIGN KEY(asin) REFERENCES products(asin) ON DELETE CASCADE
            )
            """)

            # 5. History Table (log of actions)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                queue_id INTEGER,
                job_id INTEGER,
                asin TEXT,
                pin_title TEXT,
                board TEXT,
                pinterest_url TEXT,
                pinterest_account TEXT,
                status TEXT,
                error_message TEXT,
                duration REAL,
                posted_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """)

            # 6. Logs Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                level TEXT,
                module TEXT,
                message TEXT
            )
            """)

            conn.commit()

        # Run schema migrations
        self._run_migrations()
        
        # Seed default settings
        self._seed_default_settings()

    def _run_migrations(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Migrate queue table
            cursor.execute("PRAGMA table_info(queue);")
            q_cols = [row["name"] for row in cursor.fetchall()]
            if "published_platforms" not in q_cols:
                try:
                    cursor.execute("ALTER TABLE queue ADD COLUMN published_platforms TEXT DEFAULT '[\"Pinterest\"]';")
                except Exception as e:
                    logger.error(f"Migration error published_platforms: {e}")
            if "reel_path" not in q_cols:
                try:
                    cursor.execute("ALTER TABLE queue ADD COLUMN reel_path TEXT;")
                except Exception as e:
                    logger.error(f"Migration error reel_path: {e}")
            if "instagram_status" not in q_cols:
                try:
                    cursor.execute("ALTER TABLE queue ADD COLUMN instagram_status TEXT DEFAULT 'Pending';")
                except Exception as e:
                    logger.error(f"Migration error instagram_status: {e}")
            if "pinterest_status" not in q_cols:
                try:
                    cursor.execute("ALTER TABLE queue ADD COLUMN pinterest_status TEXT DEFAULT 'Pending';")
                except Exception as e:
                    logger.error(f"Migration error pinterest_status: {e}")
            if "youtube_status" not in q_cols:
                try:
                    cursor.execute("ALTER TABLE queue ADD COLUMN youtube_status TEXT DEFAULT 'Pending';")
                except Exception as e:
                    logger.error(f"Migration error youtube_status: {e}")

            # Platform-Specific schedule migrations
            for col in ["pinterest_scheduled_time", "instagram_scheduled_time", "youtube_scheduled_time"]:
                if col not in q_cols:
                    try:
                        cursor.execute(f"ALTER TABLE queue ADD COLUMN {col} TEXT;")
                    except Exception as e:
                        logger.error(f"Migration error {col}: {e}")

            for col in ["pinterest_schedule_enabled", "instagram_schedule_enabled", "youtube_schedule_enabled"]:
                if col not in q_cols:
                    try:
                        cursor.execute(f"ALTER TABLE queue ADD COLUMN {col} INTEGER DEFAULT 0;")
                    except Exception as e:
                        logger.error(f"Migration error {col}: {e}")

            # Migrate history table
            cursor.execute("PRAGMA table_info(history);")
            h_cols = [row["name"] for row in cursor.fetchall()]
            if "instagram_url" not in h_cols:
                try:
                    cursor.execute("ALTER TABLE history ADD COLUMN instagram_url TEXT;")
                except Exception as e:
                    logger.error(f"Migration error instagram_url: {e}")
            if "instagram_account" not in h_cols:
                try:
                    cursor.execute("ALTER TABLE history ADD COLUMN instagram_account TEXT;")
                except Exception as e:
                    logger.error(f"Migration error instagram_account: {e}")
            if "youtube_url" not in h_cols:
                try:
                    cursor.execute("ALTER TABLE history ADD COLUMN youtube_url TEXT;")
                except Exception as e:
                    logger.error(f"Migration error youtube_url: {e}")
            if "youtube_account" not in h_cols:
                try:
                    cursor.execute("ALTER TABLE history ADD COLUMN youtube_account TEXT;")
                except Exception as e:
                    logger.error(f"Migration error youtube_account: {e}")

            # Migrate products table
            cursor.execute("PRAGMA table_info(products);")
            p_cols = [row["name"] for row in cursor.fetchall()]
            p_migrations = [
                ("last_imported", "TEXT"),
                ("last_updated", "TEXT"),
                ("product_hash", "TEXT"),
                ("import_count", "INTEGER DEFAULT 1"),
                ("last_price", "REAL"),
                ("last_discount", "REAL")
            ]
            for col, col_type in p_migrations:
                if col not in p_cols:
                    try:
                        cursor.execute(f"ALTER TABLE products ADD COLUMN {col} {col_type};")
                    except Exception as e:
                        logger.error(f"Migration error products.{col}: {e}")
            
            conn.commit()

    def _seed_default_settings(self):
        defaults = [
            ("amazon_marketplace", "amazon.in", 0),
            ("pinterest_accounts", json.dumps(["Account 1", "Account 2", "Account 3"]), 0),
            ("instagram_accounts", json.dumps(["Insta_Account_1", "Insta_Account_2"]), 0),
            ("default_board", "Affiliate Products", 0),
            ("posting_interval_min", "37", 0),
            ("posting_interval_max", "92", 0),
            ("daily_posting_limit", "15", 0),
            ("weekly_posting_limit", "100", 0),
            ("monthly_posting_limit", "400", 0),
            ("working_hours_start", "09:00", 0),
            ("working_hours_end", "20:00", 0),
            ("ai_provider", "Gemini", 0),
            ("ai_model", "gemini-2.5-flash", 0),
            ("gemini_api_key", "", 1),
            ("openai_api_key", "", 1),
            ("openai_api_base", "https://api.openai.com/v1", 0),
            ("openai_model", "gpt-4-turbo", 0),
            ("ollama_url", "http://localhost:11434", 0),
            ("ollama_model", "qwen", 0),
            ("amazon_associate_ids", json.dumps(["tracking-id-1", "tracking-id-2"]), 0),
            ("browser_type", "Chromium", 0),
            ("headless_mode", "False", 0),
            ("image_autocrop", "True", 0),
            ("image_width", "1000", 0),
            ("image_height", "1500", 0),
            ("image_compress", "True", 0),
            ("image_sharpen", "True", 0),
            ("image_watermark", "", 0),
            ("posting_mode", "Manual Review", 0), # "Auto-Publish" or "Manual Review"
            ("scheduler_mode", "Custom", 0), # "Hourly", "Every 2 hours", "Every 3 hours", "Every 6 hours", "Daily", "Weekly", "Custom"
            ("scheduler_interval_hours", "1", 0),
            ("price_badge_style", "Rounded", 0), # "Rounded", "Sticker", "Premium", "Ribbon"
            ("music_tech", "", 0),
            ("music_fashion", "", 0),
            ("music_home", "", 0),
            ("music_kitchen", "", 0),
            ("music_beauty", "", 0),
            ("music_fitness", "", 0),
            ("youtube_accounts", json.dumps(["YT_Account_1", "YT_Account_2"]), 0),
            ("smart_cart_sync", "True", 0),
            ("publishing_mode", "All Platforms", 0) # "All Platforms", "Pinterest only", "Instagram only", "YouTube only"
        ]
        
        # Seed both "Personal" and "Business" profiles
        for profile in ["Personal", "Business", "default"]:
            for key, val, enc in defaults:
                self.get_setting(profile, key, default_value=val, is_encrypted=enc)

    # --- SETTINGS CRUD ---
    def get_setting(self, profile: str, key: str, default_value: str = "", is_encrypted: int = 0) -> str:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value, is_encrypted FROM settings WHERE profile = ? AND key = ?", (profile, key))
            row = cursor.fetchone()
            if row:
                val = row["value"]
                if row["is_encrypted"] == 1:
                    return decrypt_value(val)
                return val
            
            # Seed default if missing
            db_val = encrypt_value(default_value) if is_encrypted == 1 else default_value
            cursor.execute("INSERT OR REPLACE INTO settings (profile, key, value, is_encrypted) VALUES (?, ?, ?, ?)",
                           (profile, key, db_val, is_encrypted))
            conn.commit()
            return default_value

    def set_setting(self, profile: str, key: str, value: str, is_encrypted: int = 0):
        db_val = encrypt_value(value) if is_encrypted == 1 else value
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO settings (profile, key, value, is_encrypted) VALUES (?, ?, ?, ?)",
                           (profile, key, db_val, is_encrypted))
            conn.commit()

    def get_active_profile(self) -> str:
        # Default global setting
        return self.get_setting("default", "active_profile", "Personal")

    def set_active_profile(self, profile: str):
        self.set_setting("default", "active_profile", profile)

    def list_profiles(self) -> list:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT profile FROM settings")
            profiles = [row["profile"] for row in cursor.fetchall() if row["profile"] != "default"]
            if not profiles:
                profiles = ["Personal", "Business"]
            return profiles

    # --- JOBS CRUD ---
    def add_job(self, name: str, profile: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO jobs (name, profile) VALUES (?, ?)", (name, profile))
            conn.commit()
            cursor.execute("SELECT id FROM jobs WHERE name = ?", (name,))
            row = cursor.fetchone()
            return row["id"] if row else 0

    def get_job(self, job_id: int) -> dict:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
            row = cursor.fetchone()
            return dict(row) if row else {}

    def get_all_jobs(self) -> list:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM jobs ORDER BY id DESC")
            return [dict(row) for row in cursor.fetchall()]

    def update_job_status(self, job_id: int, status: str):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))
            conn.commit()

    # --- PRODUCTS CRUD ---
    def add_product(self, product_data: dict, p_hash: str = "") -> bool:
        asin = product_data.get("asin")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute("SELECT * FROM products WHERE asin = ?", (asin,))
            existing = cursor.fetchone()
            
            if existing:
                cnt = (existing["import_count"] or 0) + 1
                old_hash = existing["product_hash"]
                last_upd = existing["last_updated"]
                if old_hash != p_hash:
                    last_upd = now_str
                    
                cursor.execute("""
                UPDATE products SET
                    marketplace = ?, title = ?, brand = ?, price = ?, discount = ?,
                    rating = ?, reviews_count = ?, availability = ?, category = ?,
                    original_url = ?, image_url = ?, raw_metadata = ?,
                    last_imported = ?, last_updated = ?, product_hash = ?,
                    import_count = ?, last_price = ?, last_discount = ?
                WHERE asin = ?
                """, (
                    product_data.get("marketplace"),
                    product_data.get("title"),
                    product_data.get("brand"),
                    product_data.get("price"),
                    product_data.get("discount"),
                    product_data.get("rating"),
                    product_data.get("reviews_count"),
                    product_data.get("availability"),
                    product_data.get("category"),
                    product_data.get("original_url"),
                    product_data.get("image_url"),
                    json.dumps(product_data),
                    now_str,
                    last_upd,
                    p_hash,
                    cnt,
                    existing["price"],
                    existing["discount"],
                    asin
                ))
            else:
                cursor.execute("""
                INSERT INTO products (
                    asin, marketplace, title, brand, price, discount, rating, 
                    reviews_count, availability, category, original_url, image_url, raw_metadata,
                    last_imported, last_updated, product_hash, import_count, last_price, last_discount
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    asin,
                    product_data.get("marketplace"),
                    product_data.get("title"),
                    product_data.get("brand"),
                    product_data.get("price"),
                    product_data.get("discount"),
                    product_data.get("rating"),
                    product_data.get("reviews_count"),
                    product_data.get("availability"),
                    product_data.get("category"),
                    product_data.get("original_url"),
                    product_data.get("image_url"),
                    json.dumps(product_data),
                    now_str,
                    now_str,
                    p_hash,
                    1,
                    product_data.get("price"),
                    product_data.get("discount")
                ))
            conn.commit()
            return True

    def get_product(self, asin: str) -> dict:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM products WHERE asin = ?", (asin,))
            row = cursor.fetchone()
            return dict(row) if row else {}

    def has_active_queue_item(self, asin: str) -> bool:
        """Checks if an active queue item already exists for this ASIN."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT COUNT(*) FROM queue 
            WHERE asin = ? AND status IN ('Pending', 'Approved', 'Running', 'Completed', 'Published')
            """, (asin,))
            return cursor.fetchone()[0] > 0

    def get_existing_product_assets(self, asin: str) -> dict:
        """Finds the most recent processed assets for this ASIN in the database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT image_path, reel_path, pin_title, pin_description, pin_keywords, pin_hashtags, pin_cta, pin_alt_text, board 
            FROM queue 
            WHERE asin = ? AND image_path IS NOT NULL AND image_path != ''
            ORDER BY id DESC LIMIT 1
            """, (asin,))
            row = cursor.fetchone()
            return dict(row) if row else {}

    def add_reused_assets_to_queue(self, job_id: int, asin: str, assets: dict, status: str = 'Approved') -> int:
        """Creates a queue item reusing previously generated Pin and Reel assets directly."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO queue (
                job_id, asin, pin_title, pin_description, pin_keywords, pin_hashtags, 
                pin_cta, pin_alt_text, board, image_path, reel_path, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                job_id,
                asin,
                assets.get("pin_title"),
                assets.get("pin_description"),
                assets.get("pin_keywords"),
                assets.get("pin_hashtags"),
                assets.get("pin_cta"),
                assets.get("pin_alt_text"),
                assets.get("board"),
                assets.get("image_path"),
                assets.get("reel_path"),
                status
            ))
            conn.commit()
            return cursor.lastrowid

    # --- QUEUE CRUD ---
    def add_to_queue(self, job_id: int, asin: str, status: str = 'Pending') -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO queue (job_id, asin, status) 
            VALUES (?, ?, ?)
            """, (job_id, asin, status))
            conn.commit()
            return cursor.lastrowid

    def get_queue_item(self, queue_id: int) -> dict:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM queue WHERE id = ?", (queue_id,))
            row = cursor.fetchone()
            return dict(row) if row else {}

    def get_job_queue(self, job_id: int) -> list:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT q.*, p.title as product_title, p.price as product_price, p.category as product_category 
            FROM queue q
            LEFT JOIN products p ON q.asin = p.asin
            WHERE q.job_id = ?
            ORDER BY q.id ASC
            """, (job_id,))
            return [dict(row) for row in cursor.fetchall()]

    def update_queue_item(self, queue_id: int, data: dict):
        fields = []
        params = []
        for k, v in data.items():
            if k != "id":
                fields.append(f"{k} = ?")
                params.append(v)
        params.append(queue_id)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"UPDATE queue SET {', '.join(fields)} WHERE id = ?", params)
            conn.commit()

    def get_next_publish_item(self, profile: str) -> dict:
        """Finds the NEXT UNPROCESSED item in the queue in strict sequential order.
        
        Rules:
        - Only pick Approved items (Manual Review mode) or Approved/Pending (Auto-Publish mode).
        - Never pick Running, Completed, Skipped, or Failed items.
        - Always pick the lowest queue ID first (sequential order).
        - Never pick an item with attempts >= 3 (permanently failed).
        """
        posting_mode = self.get_setting(profile, "posting_mode", "Manual Review")
        statuses = ('Approved',) if posting_mode == "Manual Review" else ('Approved', 'Pending Review')
        
        placeholders = ",".join("?" for _ in statuses)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"""
            SELECT q.*, j.profile as profile
            FROM queue q
            JOIN jobs j ON q.job_id = j.id
            WHERE q.status IN ({placeholders})
              AND j.profile = ?
              AND q.attempts < 3
            ORDER BY q.id ASC LIMIT 1
            """, (*statuses, profile))
            row = cursor.fetchone()
            return dict(row) if row else {}

    def reset_stale_running_items(self, profile: str):
        """On startup, reset any items stuck in 'Running' state back to 'Approved' so they can be retried.
        Also automatically ensures native scheduling is enabled and populated for all active items."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            UPDATE queue SET status = 'Approved'
            WHERE status = 'Running'
              AND job_id IN (SELECT id FROM jobs WHERE profile = ?)
            """, (profile,))
            count = cursor.rowcount
            
            # Automatically turn on native platform scheduling by default and populate times
            cursor.execute("""
            UPDATE queue
            SET pinterest_schedule_enabled = 1,
                pinterest_scheduled_time = COALESCE(pinterest_scheduled_time, scheduled_time),
                instagram_schedule_enabled = 1,
                instagram_scheduled_time = COALESCE(instagram_scheduled_time, scheduled_time),
                youtube_schedule_enabled = 1,
                youtube_scheduled_time = COALESCE(youtube_scheduled_time, scheduled_time)
            WHERE (pinterest_schedule_enabled = 0 OR instagram_schedule_enabled = 0 OR youtube_schedule_enabled = 0 OR pinterest_scheduled_time IS NULL)
              AND status IN ('Approved', 'Pending', 'Pending Review')
              AND job_id IN (SELECT id FROM jobs WHERE profile = ?)
            """, (profile,))
            sched_count = cursor.rowcount
            conn.commit()
            
        if count > 0:
            logger.info(f"Reset {count} stale 'Running' queue items back to 'Approved' for profile '{profile}'.")
        if sched_count > 0:
            logger.info(f"Enabled native platform scheduling by default for {sched_count} active items.")

    def retry_failed_items(self, profile: str) -> int:
        """Resets all 'Failed' items back to 'Approved' with attempts=0 so they can be retried.
        Does NOT regenerate assets — only resets publishing status."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            UPDATE queue
            SET status       = 'Approved',
                attempts     = 0,
                error_message = '',
                pinterest_status = CASE WHEN pinterest_status = 'Success' THEN 'Success' ELSE 'Pending' END,
                instagram_status = CASE WHEN instagram_status = 'Success' THEN 'Success' ELSE 'Pending' END,
                youtube_status   = CASE WHEN youtube_status   = 'Success' THEN 'Success' ELSE 'Pending' END
            WHERE status = 'Failed'
              AND job_id IN (SELECT id FROM jobs WHERE profile = ?)
            """, (profile,))
            count = cursor.rowcount
            conn.commit()
        return count

    # --- HISTORY CRUD ---
    def add_history(self, history_data: dict) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO history (
                queue_id, job_id, asin, pin_title, board, pinterest_url, pinterest_account, instagram_url, instagram_account, youtube_url, youtube_account, status, error_message, duration
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                history_data.get("queue_id"),
                history_data.get("job_id"),
                history_data.get("asin"),
                history_data.get("pin_title"),
                history_data.get("board"),
                history_data.get("pinterest_url"),
                history_data.get("pinterest_account"),
                history_data.get("instagram_url"),
                history_data.get("instagram_account"),
                history_data.get("youtube_url"),
                history_data.get("youtube_account"),
                history_data.get("status"),
                history_data.get("error_message"),
                history_data.get("duration")
            ))
            conn.commit()
            return cursor.lastrowid

    def get_all_history(self) -> list:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM history ORDER BY id DESC")
            return [dict(row) for row in cursor.fetchall()]

    # --- LOGS CRUD ---
    def add_log(self, level: str, module: str, message: str):
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                INSERT INTO logs (timestamp, level, module, message)
                VALUES (?, ?, ?, ?)
                """, (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), level, module, message))
                conn.commit()
        except Exception:
            pass

    def get_logs(self, limit: int = 300) -> list:
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,))
                return [dict(row) for row in cursor.fetchall()]
        except Exception:
            return []

    # --- STATISTICS ---
    def get_job_stats(self, job_id: int) -> dict:
        stats = {
            "imported": 0,
            "published": 0,
            "failed": 0,
            "pending": 0,
            "skipped": 0,
            "duplicates": 0
        }
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ?", (job_id,))
            stats["imported"] = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ? AND status = 'Completed'", (job_id,))
            stats["published"] = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ? AND status = 'Failed'", (job_id,))
            stats["failed"] = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ? AND status IN ('Pending', 'Approved', 'Running')", (job_id,))
            stats["pending"] = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ? AND status = 'Skipped'", (job_id,))
            stats["skipped"] = cursor.fetchone()[0]
            
        return stats

    def is_asin_posted(self, asin: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM history WHERE asin = ? AND status = 'Success'", (asin,))
            return cursor.fetchone()[0] > 0
