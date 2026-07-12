import shutil
import os
import glob
from pathlib import Path
from datetime import datetime
import logging

logger = logging.getLogger("AmazonPinterestBot")

def perform_db_backup(db_path: str, max_backups: int = 10):
    """Creates a timestamped copy of the SQLite database and deletes old versions."""
    try:
        db_file = Path(db_path)
        if not db_file.exists():
            return
        
        backup_dir = db_file.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"bot_backup_{timestamp}.db"
        backup_path = backup_dir / backup_name
        
        shutil.copy2(db_file, backup_path)
        logger.info(f"Database backed up to {backup_path}")
        
        # Clean up older backups if exceeding limit
        backups = sorted(glob.glob(str(backup_dir / "bot_backup_*.db")), key=os.path.getmtime)
        while len(backups) > max_backups:
            oldest = backups.pop(0)
            try:
                os.remove(oldest)
                logger.info(f"Removed old backup: {oldest}")
            except Exception as e:
                logger.error(f"Failed to delete old backup {oldest}: {e}")
                
    except Exception as e:
        logger.error(f"Database backup failed: {e}")
