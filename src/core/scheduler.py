import logging
import random
from datetime import datetime, timedelta
from src.database.db_manager import DBManager

logger = logging.getLogger("AmazonPinterestBot")

class PostingScheduler:
    def __init__(self):
        self.db = DBManager()

    def is_within_working_hours(self, profile: str) -> bool:
        """Checks if current local time falls within configured working hours (e.g., '09:00' to '20:00')."""
        start_str = self.db.get_setting(profile, "working_hours_start", "09:00")
        end_str = self.db.get_setting(profile, "working_hours_end", "20:00")
        
        try:
            now = datetime.now().time()
            
            start_h, start_m = map(int, start_str.split(":"))
            end_h, end_m = map(int, end_str.split(":"))
            
            start_time = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
            end_time = now.replace(hour=end_h, minute=end_m, second=0, microsecond=0)
            
            if start_time <= end_time:
                return start_time <= now <= end_time
            else:
                # Overnight range (e.g. 22:00 to 06:00)
                return now >= start_time or now <= end_time
        except Exception as e:
            logger.error(f"Error parsing working hours: {e}")
            return True # Pass-through fallback on failure

    def get_posted_count(self, profile: str, days: int) -> int:
        """Retrieves count of successful posts from history within the last N days."""
        # Query history to find success posts
        since_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        with self.db._get_connection() as conn:
            cursor = conn.cursor()
            # Select history linked to active profile jobs
            cursor.execute("""
            SELECT COUNT(*) 
            FROM history h
            JOIN jobs j ON h.job_id = j.id
            WHERE h.status = 'Success' AND j.profile = ? AND h.posted_at >= ?
            """, (profile, since_date))
            return cursor.fetchone()[0]

    def can_post_now(self, profile: str) -> tuple[bool, str]:
        """Validates all scheduler bounds. Returns (bool, reason_string)."""
        # 1. Check working hours
        if not self.is_within_working_hours(profile):
            return False, f"Outside working hours ({self.db.get_setting(profile, 'working_hours_start', '09:00')} - {self.db.get_setting(profile, 'working_hours_end', '20:00')})"

        # 2. Check Daily Limit
        daily_limit = int(self.db.get_setting(profile, "daily_posting_limit", "15"))
        daily_posted = self.get_posted_count(profile, 1)
        if daily_posted >= daily_limit:
            return False, f"Daily posting limit reached ({daily_posted}/{daily_limit})"

        # 3. Check Weekly Limit
        weekly_limit = int(self.db.get_setting(profile, "weekly_posting_limit", "100"))
        weekly_posted = self.get_posted_count(profile, 7)
        if weekly_posted >= weekly_limit:
            return False, f"Weekly posting limit reached ({weekly_posted}/{weekly_limit})"

        # 4. Check Monthly Limit
        monthly_limit = int(self.db.get_setting(profile, "monthly_posting_limit", "400"))
        monthly_posted = self.get_posted_count(profile, 30)
        if monthly_posted >= monthly_limit:
            return False, f"Monthly posting limit reached ({monthly_posted}/{monthly_limit})"

        return True, "Ready"

    def get_random_delay_seconds(self, profile: str) -> int:
        """Returns delay seconds based on scheduler mode configuration."""
        mode = self.db.get_setting(profile, "scheduler_mode", "Custom")
        
        if mode == "Hourly":
            interval_hours = 1
        elif mode == "Every 2 hours":
            interval_hours = 2
        elif mode == "Every 3 hours":
            interval_hours = 3
        elif mode == "Every 6 hours":
            interval_hours = 6
        elif mode == "Daily":
            interval_hours = 24
        elif mode == "Weekly":
            interval_hours = 168
        else: # "Custom"
            try:
                min_m = int(self.db.get_setting(profile, "posting_interval_min", "37"))
                max_m = int(self.db.get_setting(profile, "posting_interval_max", "92"))
                if min_m > max_m:
                    min_m, max_m = max_m, min_m
                delay_minutes = random.randint(min_m, max_m)
                return delay_minutes * 60
            except Exception:
                return 15 * 60

        # Add random delay jitter (0 to 10 minutes) to look natural
        jitter = random.randint(0, 600)
        return (interval_hours * 3600) + jitter
