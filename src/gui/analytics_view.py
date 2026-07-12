import tkinter as tk
import customtkinter as ctk
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from src.database.db_manager import DBManager
from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_SMALL,
    COLOR_SUCCESS, COLOR_FAILED,
    create_glass_card
)

class AnalyticsView(ctk.CTkFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, fg_color=BG_COLOR)
        self.db = DBManager()

        # Title
        title_lbl = ctk.CTkLabel(self, text="Multi-Platform Campaign Analytics", font=FONT_HEADING, text_color=TEXT_COLOR)
        title_lbl.pack(anchor="w", padx=30, pady=(25, 10))

        # Refresh row
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=30, pady=5)
        self.refresh_btn = create_secondary_button(row, "Refresh Graphs", self._render_charts, height=32)
        self.refresh_btn.pack(side="left")

        # Container for graphs
        self.charts_card = create_glass_card(self)
        self.charts_card.pack(fill="both", expand=True, padx=30, pady=(15, 20))
        
        self.banner_frame = None
        self.canvas_widget = None
        self._render_charts()

    def _create_stat_badge(self, parent, label, val_text):
        f = ctk.CTkFrame(parent, fg_color="#1C1C28", corner_radius=8, border_color="#2E2E3F", border_width=1)
        f.pack(side="left", fill="x", expand=True, padx=4)
        
        lbl = ctk.CTkLabel(f, text=label, font=FONT_SMALL, text_color=TEXT_MUTED)
        lbl.pack(pady=(5, 1))
        val = ctk.CTkLabel(f, text=val_text, font=("Segoe UI", 16, "bold"), text_color=TEXT_COLOR)
        val.pack(pady=(0, 5))

    def _render_charts(self):
        # Clear existing widget if any
        if self.canvas_widget:
            self.canvas_widget.destroy()
        if self.banner_frame:
            self.banner_frame.destroy()

        history = self.db.get_all_history()
        
        if not history:
            lbl = ctk.CTkLabel(self.charts_card, text="No campaign history available yet. Run a job to populate graphs.", font=FONT_BODY, text_color=TEXT_MUTED)
            lbl.pack(expand=True)
            self.canvas_widget = lbl
            return

        # 1. Calculations
        total = len(history)
        success = sum(1 for r in history if r.get("status") == "Success")
        failed = total - success
        
        ig_success = sum(1 for r in history if r.get("status") == "Success" and r.get("instagram_url") is not None and r.get("instagram_url") != "")
        pin_success = sum(1 for r in history if r.get("status") == "Success" and r.get("pinterest_url") is not None and r.get("pinterest_url") != "")
        yt_success = sum(1 for r in history if r.get("status") == "Success" and r.get("youtube_url") is not None and r.get("youtube_url") != "")
        
        durations = [r.get("duration") for r in history if r.get("duration") is not None]
        avg_dur = sum(durations) / len(durations) if durations else 0.0

        # Build Stats Banner Row
        self.banner_frame = ctk.CTkFrame(self.charts_card, fg_color="transparent")
        self.banner_frame.pack(fill="x", padx=15, pady=(15, 5))
        
        self._create_stat_badge(self.banner_frame, "Pins Published", str(pin_success))
        self._create_stat_badge(self.banner_frame, "Reels Published", str(ig_success))
        self._create_stat_badge(self.banner_frame, "Shorts Published", str(yt_success))
        self._create_stat_badge(self.banner_frame, "Failed Uploads", str(failed))
        self._create_stat_badge(self.banner_frame, "Avg Posting Speed", f"{avg_dur:.1f}s")
        
        # 2. Build Figure
        fig = Figure(figsize=(7, 4.2), dpi=100)
        fig.patch.set_facecolor(CARD_COLOR)
        
        # Style all matplotlib text elements for dark theme
        matplotlib.rcParams['text.color'] = TEXT_COLOR
        matplotlib.rcParams['axes.labelcolor'] = TEXT_MUTED
        matplotlib.rcParams['xtick.color'] = TEXT_MUTED
        matplotlib.rcParams['ytick.color'] = TEXT_MUTED

        # Subplot 1: Success Rate Donut
        ax1 = fig.add_subplot(1, 2, 1)
        ax1.set_facecolor(CARD_COLOR)
        labels = ['Success', 'Failed']
        sizes = [success, failed]
        colors_list = [COLOR_SUCCESS, COLOR_FAILED]
        
        if sum(sizes) == 0:
            sizes = [1, 0]
            
        wedges, texts, autotexts = ax1.pie(
            sizes, 
            labels=labels, 
            colors=colors_list, 
            autopct='%1.1f%%', 
            startangle=90, 
            textprops=dict(color=TEXT_COLOR),
            wedgeprops=dict(width=0.4, edgecolor=CARD_BORDER)
        )
        for text in texts + autotexts:
            text.set_fontsize(9)
        ax1.set_title("Posting Success Rate", color=TEXT_COLOR, fontsize=12, pad=10)

        # Subplot 2: Platform Uploads Bar Chart
        ax2 = fig.add_subplot(1, 2, 2)
        ax2.set_facecolor(CARD_COLOR)
        
        platforms = ["Pinterest", "Instagram", "YouTube"]
        success_counts = [pin_success, ig_success, yt_success]
        
        colors = ["#E60023", "#E1306C", "#FF0000"] # Pinterest, Instagram, YouTube official colors
        
        bars = ax2.bar(platforms, success_counts, color=colors, edgecolor=CARD_BORDER, width=0.5)
        ax2.set_title("Combined Uploads Statistics", color=TEXT_COLOR, fontsize=12, pad=10)
        ax2.set_ylabel("Successful Posts")
        
        # Remove top/right spines
        ax2.spines['top'].set_visible(False)
        ax2.spines['right'].set_visible(False)
        ax2.spines['left'].set_color(CARD_BORDER)
        ax2.spines['bottom'].set_color(CARD_BORDER)
        ax2.grid(axis='y', linestyle='--', alpha=0.3)

        fig.tight_layout()

        # 3. Canvas rendering
        canvas = FigureCanvasTkAgg(fig, master=self.charts_card)
        canvas.draw()
        self.canvas_widget = canvas.get_tk_widget()
        self.canvas_widget.pack(fill="both", expand=True, padx=15, pady=15)
        
def create_secondary_button(parent, text, command, **kwargs) -> ctk.CTkButton:
    height = kwargs.pop("height", 38)
    return ctk.CTkButton(
        parent,
        text=text,
        command=command,
        fg_color="#212130",
        hover_color="#2D2D3F",
        border_color=CARD_BORDER,
        border_width=1,
        text_color=TEXT_COLOR,
        font=FONT_BODY,
        height=height,
        **kwargs
    )
