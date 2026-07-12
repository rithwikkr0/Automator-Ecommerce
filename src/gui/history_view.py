import os
import tkinter as tk
import customtkinter as ctk
from datetime import datetime
from src.database.db_manager import DBManager
from src.reports.exporter import (
    export_to_csv, export_to_json, export_to_excel, export_to_pdf, export_to_html
)
from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL,
    COLOR_SUCCESS, COLOR_FAILED,
    create_glass_card, create_accent_button, create_secondary_button
)

class HistoryView(ctk.CTkFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, fg_color=BG_COLOR)
        self.db = DBManager()

        # Title
        title_lbl = ctk.CTkLabel(self, text="Posting Campaign History Logs", font=FONT_HEADING, text_color=TEXT_COLOR)
        title_lbl.pack(anchor="w", padx=30, pady=(25, 10))

        # Export row
        export_frame = ctk.CTkFrame(self, fg_color="transparent")
        export_frame.pack(fill="x", padx=30, pady=5)
        
        lbl_exp = ctk.CTkLabel(export_frame, text="Export Campaign Report:", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_exp.pack(side="left", padx=(0, 10))
        
        for fmt in ["CSV", "Excel", "JSON", "PDF", "HTML"]:
            btn = create_secondary_button(export_frame, f"Export {fmt}", lambda f=fmt: self._export_report(f), height=30)
            btn.pack(side="left", padx=3)

        # Scrollable table container
        self.table_frame = ctk.CTkScrollableFrame(self, fg_color=CARD_COLOR, border_color=CARD_BORDER, border_width=1, corner_radius=12)
        self.table_frame.pack(fill="both", expand=True, padx=30, pady=(15, 20))

        self._build_table_header()
        self._load_history_list()

    def _build_table_header(self):
        h = ctk.CTkFrame(self.table_frame, fg_color="#1C1C28", height=35)
        h.pack(fill="x", pady=(0, 10))
        
        headers = [("ASIN", 100), ("Pin Title", 250), ("Pinterest Board", 150), ("Account Name", 100), ("Status", 80), ("Date Posted", 150)]
        for label, width in headers:
            lbl = ctk.CTkLabel(h, text=label, font=FONT_BODY_BOLD, text_color=TEXT_COLOR, width=width, anchor="w")
            lbl.pack(side="left", padx=10)

    def _load_history_list(self):
        # Clear existing rows (keep headers)
        for child in self.table_frame.winfo_children():
            if child != self.table_frame.winfo_children()[0]:
                child.destroy()
                
        history_items = self.db.get_all_history()
        for item in history_items:
            self._create_row(item)

    def _create_row(self, item: dict):
        r = ctk.CTkFrame(self.table_frame, fg_color="transparent")
        r.pack(fill="x", pady=4)
        
        status = item.get("status", "Failed")
        status_color = COLOR_SUCCESS if status == "Success" else COLOR_FAILED
        
        asin_lbl = ctk.CTkLabel(r, text=item.get("asin", ""), font=FONT_BODY, text_color=TEXT_COLOR, width=100, anchor="w")
        asin_lbl.pack(side="left", padx=10)
        
        title = item.get("pin_title") or "Unknown Pin"
        title_lbl = ctk.CTkLabel(r, text=title[:32] + "..." if len(title) > 32 else title, font=FONT_BODY, text_color=TEXT_MUTED, width=250, anchor="w")
        title_lbl.pack(side="left", padx=10)
        
        board = item.get("board") or "--"
        board_lbl = ctk.CTkLabel(r, text=board, font=FONT_BODY, text_color=TEXT_COLOR, width=150, anchor="w")
        board_lbl.pack(side="left", padx=10)
        
        acc = item.get("pinterest_account") or "--"
        acc_lbl = ctk.CTkLabel(r, text=acc, font=FONT_BODY, text_color=TEXT_COLOR, width=100, anchor="w")
        acc_lbl.pack(side="left", padx=10)
        
        status_lbl = ctk.CTkLabel(r, text=status, font=FONT_BODY_BOLD, text_color=status_color, width=80, anchor="w")
        status_lbl.pack(side="left", padx=10)
        
        date_str = item.get("posted_at") or "--"
        date_lbl = ctk.CTkLabel(r, text=date_str, font=FONT_SMALL, text_color=TEXT_MUTED, width=150, anchor="w")
        date_lbl.pack(side="left", padx=10)

    def _export_report(self, fmt: str):
        history = self.db.get_all_history()
        if not history:
            tk.messagebox.showwarning("Warning", "No campaign history data available to export.")
            return
            
        reports_dir = "c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/reports"
        os.makedirs(reports_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"campaign_report_{timestamp}"
        
        try:
            if fmt == "CSV":
                path = os.path.join(reports_dir, f"{filename}.csv")
                export_to_csv(history, path)
            elif fmt == "JSON":
                path = os.path.join(reports_dir, f"{filename}.json")
                export_to_json(history, path)
            elif fmt == "Excel":
                path = os.path.join(reports_dir, f"{filename}.xlsx")
                export_to_excel(history, path)
            elif fmt == "PDF":
                path = os.path.join(reports_dir, f"{filename}.pdf")
                export_to_pdf(history, path)
            elif fmt == "HTML":
                path = os.path.join(reports_dir, f"{filename}.html")
                export_to_html(history, path)
                
            tk.messagebox.showinfo("Success", f"Campaign history exported as {fmt} to:\n{path}")
        except Exception as e:
            tk.messagebox.showerror("Error", f"Failed to export report: {e}")
