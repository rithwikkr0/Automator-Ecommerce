import logging
import os
from pathlib import Path
from src.database.db_manager import DBManager

class DBLoggingHandler(logging.Handler):
    def emit(self, record):
        try:
            # Prevent infinite recursion when logging database operations
            if "INSERT INTO logs" in record.getMessage():
                return
            # Log to SQLite DB
            db = DBManager()
            db.add_log(record.levelname, record.name, record.getMessage())
        except Exception:
            pass

def setup_global_logger():
    log_dir = Path("c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    logger = logging.getLogger("AmazonPinterestBot")
    logger.setLevel(logging.INFO)
    
    # Format
    formatter = logging.Formatter('[%(asctime)s] %(levelname)s [%(name)s:%(lineno)d] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    
    # File Handler
    file_handler = logging.FileHandler(log_dir / "bot.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    # Console Handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # DB Handler
    db_handler = DBLoggingHandler()
    db_handler.setLevel(logging.INFO)
    logger.addHandler(db_handler)
    
    logger.info("Logger setup complete. Logging configured to file, console, and database.")
