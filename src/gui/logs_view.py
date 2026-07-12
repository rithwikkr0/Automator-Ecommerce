import tkinter as tk
import customtkinter as ctk
from src.database.db_manager import DBManager
from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    FONT_HEADING, FONT_SUBHEADING, FONT_MONO,
    create_glass_card, create_accent_button, create_secondary_button
)

class LogsView(ctk.CTkFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, fg_color=BG_COLOR)
        self.db = DBManager()

        # Title
        title_lbl = ctk.CTkLabel(self, text="Database System Logs", font=FONT_HEADING, text_color=TEXT_COLOR)
        title_lbl.pack(anchor="w", padx=30, pady=(25, 10))

        # Control Row
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=30, pady=5)
        
        refresh_btn = create_secondary_button(row, "Refresh Console Logs", self._load_logs_list, height=32)
        refresh_btn.pack(side="left", padx=(0, 10))
        
        clear_btn = create_secondary_button(row, "Clear History Log", self._clear_db_logs, height=32)
        clear_btn.pack(side="left")

        # Scrollable console box
        self.console_card = create_glass_card(self)
        self.console_card.pack(fill="both", expand=True, padx=30, pady=(15, 20))
        
        self.txt = ctk.CTkTextbox(self.console_card, font=FONT_MONO, fg_color="#0D0D11", text_color="#39FF14", border_color=CARD_BORDER, border_width=1)
        self.txt.pack(fill="both", expand=True, padx=20, pady=20)

        self._load_logs_list()

    def _load_logs_list(self):
        self.txt.configure(state="normal")
        self.txt.delete("0.0", tk.END)
        
        logs = self.db.get_logs(limit=250)
        if not logs:
            self.txt.insert("0.0", "--- No logs found inside database ---")
        else:
            for l in reversed(logs):
                line = f"[{l['timestamp']}] {l['level']} ({l['module']}): {l['message']}\n"
                self.txt.insert(tk.END, line)
                
        self.txt.configure(state="disabled")
        self.txt.see(tk.END)

    def _clear_db_logs(self):
        confirm = tk.messagebox.askyesno("Confirm Clear", "Are you sure you want to delete all logs in the database?")
        if confirm:
            self.db.clear_logs()
            self._load_logs_list()
