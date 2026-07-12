import logging
import sys
from src.logger import setup_global_logger
from src.database.db_manager import DBManager
from src.gui.app import MainWindow

def main():
    # 1. Setup Global Logging configurations
    setup_global_logger()
    logger = logging.getLogger("AmazonPinterestBot")
    logger.info("Initializing PinAffiliate Automation Desktop Engine...")
    
    # 2. Force SQLite initialization & schema seeding
    db = DBManager()
    
    # 3. Create CustomTkinter Main Window GUI
    app = MainWindow()
    
    # Connect window closing protocol to handle cleanup
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    
    # Start main event loop
    logger.info("Launching Tkinter UI main loop.")
    app.mainloop()

if __name__ == "__main__":
    main()
