import os
import json
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageTk
from datetime import datetime
from src.database.db_manager import DBManager
from src.core.queue_manager import QueueManager
from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL, FONT_MONO,
    COLOR_SUCCESS, COLOR_FAILED, COLOR_WARNING,
    create_glass_card, create_accent_button, create_secondary_button
)

class DashboardView(ctk.CTkFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, fg_color=BG_COLOR)
        self.db = DBManager()
        self.queue_mgr = controller.queue_mgr if controller else QueueManager()
        
        self.active_job_id = None
        
        # Grid layout
        self.grid_columnconfigure(0, weight=3) # Controls & Preview
        self.grid_columnconfigure(1, weight=2) # Stats & Log
        self.grid_rowconfigure(0, weight=1)

        # Left Column Frame
        self.left_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.left_frame.grid(row=0, column=0, sticky="nsew", padx=(20, 10), pady=20)
        
        # Right Column Frame
        self.right_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.right_frame.grid(row=0, column=1, sticky="nsew", padx=(10, 20), pady=20)
        
        self._build_controls_card()
        self._build_preview_card()
        self._build_stats_card()
        self._build_smart_sync_card()
        self._build_live_logs_card()
        
        # Load jobs list and trigger selection
        self._refresh_jobs_list()
        
        # Setup polling for progress updates
        self._poll_progress()

    def _build_controls_card(self):
        card = create_glass_card(self.left_frame)
        card.pack(fill="x", pady=(0, 15), ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Campaign Scheduler Control", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Job select dropdown row
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=20, pady=5)
        
        lbl_job = ctk.CTkLabel(row1, text="Job Campaign:", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_job.pack(side="left", padx=(0, 10))
        
        self.job_opt = ctk.CTkOptionMenu(row1, values=[], command=self._on_job_selected)
        self.job_opt.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        new_job_btn = create_secondary_button(row1, "+ New Campaign", self._create_job_dialog)
        new_job_btn.pack(side="left")
        
        # Start, Pause, Cancel buttons
        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=20, pady=15)
        
        self.start_btn = create_accent_button(row2, "Start Posting Queue", self._start_posting, use_purple=False)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        
        self.pause_btn = create_secondary_button(row2, "Pause Queue", self._pause_posting)
        self.pause_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        
        self.stop_btn = create_secondary_button(row2, "Stop Daemon", self._stop_posting)
        self.stop_btn.pack(side="left", fill="x", expand=True)

        # Scrape Import Triggers
        row3 = ctk.CTkFrame(card, fg_color="transparent")
        row3.pack(fill="x", padx=20, pady=(5, 10))
        
        self.import_btn = create_secondary_button(row3, "Import Amazon Cart items", self._import_cart)
        self.import_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        
        self.asset_btn = create_secondary_button(row3, "Generate AI Assets", self._generate_assets)
        self.asset_btn.pack(side="left", fill="x", expand=True)

    def _build_preview_card(self):
        self.preview_card = create_glass_card(self.left_frame)
        self.preview_card.pack(fill="both", expand=True)
        
        self.preview_lbl = ctk.CTkLabel(self.preview_card, text="Currently Processing Preview", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        self.preview_lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Image preview and Details split
        self.split_frame = ctk.CTkFrame(self.preview_card, fg_color="transparent")
        self.split_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Image Canvas Panel
        self.img_panel = ctk.CTkLabel(self.split_frame, text="No Product Active", fg_color="#1F1F2E", corner_radius=10, width=220, height=330)
        self.img_panel.pack(side="left", fill="y", padx=(0, 15))
        
        # Details side Panel
        self.details_panel = ctk.CTkFrame(self.split_frame, fg_color="transparent")
        self.details_panel.pack(side="left", fill="both", expand=True)
        
        self.title_val = ctk.CTkLabel(self.details_panel, text="Product details will appear here once the scheduler begins processing.", font=FONT_BODY, text_color=TEXT_MUTED, wraplength=350, justify="left")
        self.title_val.pack(anchor="w", pady=(10, 5))
        
        self.price_val = ctk.CTkLabel(self.details_panel, text="Price: --", font=FONT_BODY_BOLD, text_color=TEXT_COLOR)
        self.price_val.pack(anchor="w", pady=5)
        
        self.link_val = ctk.CTkLabel(self.details_panel, text="Affiliate URL: --", font=FONT_SMALL, text_color=TEXT_MUTED, wraplength=350, justify="left")
        self.link_val.pack(anchor="w", pady=5)
        
        self.board_val = ctk.CTkLabel(self.details_panel, text="Pinterest Board: --", font=FONT_BODY, text_color=TEXT_COLOR)
        self.board_val.pack(anchor="w", pady=5)

    def _build_stats_card(self):
        card = create_glass_card(self.right_frame)
        card.pack(fill="x", pady=(0, 15), ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Job Summary Statistics", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Progress Bar row
        self.prog_lbl = ctk.CTkLabel(card, text="Progress: 0%", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        self.prog_lbl.pack(anchor="w", padx=20, pady=(5, 2))
        
        self.prog_bar = ctk.CTkProgressBar(card, fg_color="#1A1A26", progress_color="#FF4081")
        self.prog_bar.pack(fill="x", padx=20, pady=(2, 10))
        self.prog_bar.set(0.0)
        
        # Grid of cards for stat counters (3x2 layout)
        g = ctk.CTkFrame(card, fg_color="transparent")
        g.pack(fill="x", padx=20, pady=5)
        g.grid_columnconfigure((0, 1), weight=1)
        
        # Row 0
        self.stat_imp = self._create_stat_tile(g, "Imported", "0", 0, 0)
        self.stat_pub = self._create_stat_tile(g, "Pinterest Pins", "0", 0, 1)
        # Row 1
        self.stat_fail = self._create_stat_tile(g, "Failed Uploads", "0", 1, 0)
        self.stat_rate = self._create_stat_tile(g, "Success Rate", "100%", 1, 1)
        # Row 2
        self.stat_reels = self._create_stat_tile(g, "Reels Created", "0", 2, 0)
        self.stat_ig = self._create_stat_tile(g, "Instagram Reels", "0", 2, 1)
        
        # Scheduler Details Row
        self.sched_lbl = ctk.CTkLabel(card, text="Scheduler Status: Idle | Next Run: --", font=FONT_SMALL, text_color=TEXT_MUTED)
        self.sched_lbl.pack(anchor="w", padx=20, pady=(10, 5))

    def _build_smart_sync_card(self):
        card = create_glass_card(self.right_frame)
        card.pack(fill="x", pady=(0, 15), ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Smart Sync & YouTube Shorts", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        g = ctk.CTkFrame(card, fg_color="transparent")
        g.pack(fill="x", padx=20, pady=5)
        g.grid_columnconfigure((0, 1), weight=1)
        
        # Row 0
        self.smart_imp = self._create_stat_tile(g, "Total Sync Imported", "0", 0, 0)
        self.smart_skip = self._create_stat_tile(g, "Products Skipped", "0", 0, 1)
        # Row 1
        self.smart_upd = self._create_stat_tile(g, "Updated Products", "0", 1, 0)
        self.smart_dup = self._create_stat_tile(g, "Duplicates Blocked", "0", 1, 1)
        # Row 2
        self.smart_yt = self._create_stat_tile(g, "YouTube Shorts", "0", 2, 0)
        self.yt_success = self._create_stat_tile(g, "Shorts Success", "0", 2, 1)
        
        self.sync_time_lbl = ctk.CTkLabel(card, text="Last Sync: --", font=FONT_SMALL, text_color=TEXT_MUTED)
        self.sync_time_lbl.pack(anchor="w", padx=20, pady=(5, 5))

    def _create_stat_tile(self, parent, label, init_val, r, c) -> ctk.CTkLabel:
        f = ctk.CTkFrame(parent, fg_color="#1C1C28", corner_radius=10, border_color="#2E2E3F", border_width=1)
        f.grid(row=r, column=c, padx=5, pady=5, sticky="nsew")
        
        lbl = ctk.CTkLabel(f, text=label, font=FONT_SMALL, text_color=TEXT_MUTED)
        lbl.pack(pady=(8, 2))
        
        val = ctk.CTkLabel(f, text=init_val, font=("Segoe UI", 18, "bold"), text_color=TEXT_COLOR)
        val.pack(pady=(0, 8))
        return val

    def _build_live_logs_card(self):
        card = create_glass_card(self.right_frame)
        card.pack(fill="both", expand=True)
        
        lbl = ctk.CTkLabel(card, text="System Log Console", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        self.log_txt = ctk.CTkTextbox(card, font=FONT_MONO, fg_color="#0D0D11", text_color="#2ECC71", border_color=CARD_BORDER, border_width=1, height=220)
        self.log_txt.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        
        # Connect log callbacks
        self.queue_mgr.set_callbacks(log_cb=self._append_gui_log)

    def _append_gui_log(self, text: str):
        if hasattr(self, "log_txt") and self.log_txt.winfo_exists():
            self.log_txt.insert(tk.END, text + "\n")
            self.log_txt.see(tk.END)

    # --- ACTIONS & STATE CONTROLS ---
    def _refresh_jobs_list(self):
        jobs = self.db.get_all_jobs()
        job_names = [j["name"] for j in jobs]
        self.job_opt.configure(values=job_names)
        if job_names:
            self.job_opt.set(job_names[0])
            self._on_job_selected(job_names[0])

    def _on_job_selected(self, name: str):
        with self.db._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM jobs WHERE name = ?", (name,))
            row = cursor.fetchone()
            if row:
                self.active_job_id = row["id"]
                self._update_stats_display()

    def _create_job_dialog(self):
        dialog = ctk.CTkInputDialog(text="Enter Campaign Job Name:", title="New Job")
        name = dialog.get_input()
        if name and name.strip():
            job_name = name.strip()
            profile = self.db.get_active_profile()
            self.active_job_id = self.db.add_job(job_name, profile)
            self._refresh_jobs_list()
            self.job_opt.set(job_name)

    def _update_stats_display(self):
        if not self.active_job_id:
            return
        
        stats = self.db.get_job_stats(self.active_job_id)
        self.stat_imp.configure(text=str(stats["imported"]))
        self.stat_pub.configure(text=str(stats["published"]))
        self.stat_fail.configure(text=str(stats["failed"]))
        
        total_attempts = stats["published"] + stats["failed"]
        rate = 100.0
        if total_attempts > 0:
            rate = (stats["published"] / total_attempts) * 100
        self.stat_rate.configure(text=f"{rate:.1f}%")
        
        # Query Reels and Instagram stats
        reels_count = 0
        ig_count = 0
        try:
            with self.db._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ? AND reel_path IS NOT NULL AND status != 'Pending'", (self.active_job_id,))
                reels_count = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM history WHERE job_id = ? AND status = 'Success' AND instagram_url IS NOT NULL AND instagram_url != ''", (self.active_job_id,))
                ig_count = cursor.fetchone()[0]
        except Exception:
            pass
            
        self.stat_reels.configure(text=str(reels_count))
        self.stat_ig.configure(text=str(ig_count))
        
        # Smart Sync dashboard updates
        profile = self.db.get_active_profile()
        self.smart_imp.configure(text=self.db.get_setting(profile, "smart_imported_count", "0"))
        self.smart_skip.configure(text=self.db.get_setting(profile, "smart_skipped_count", "0"))
        self.smart_upd.configure(text=self.db.get_setting(profile, "smart_updated_count", "0"))
        self.smart_dup.configure(text=self.db.get_setting(profile, "smart_duplicates_count", "0"))
        
        sync_time = self.db.get_setting(profile, "smart_last_sync_time", "Never")
        self.sync_time_lbl.configure(text=f"Last Sync: {sync_time}")
        
        # YouTube Shorts stats
        yt_count = 0
        yt_success_count = 0
        try:
            with self.db._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM queue WHERE job_id = ? AND reel_path IS NOT NULL AND status != 'Pending' AND published_platforms LIKE '%YouTube%'", (self.active_job_id,))
                yt_count = cursor.fetchone()[0]
                cursor.execute("SELECT COUNT(*) FROM history WHERE job_id = ? AND status = 'Success' AND youtube_url IS NOT NULL AND youtube_url != ''", (self.active_job_id,))
                yt_success_count = cursor.fetchone()[0]
        except Exception:
            pass
            
        self.smart_yt.configure(text=str(yt_count))
        self.yt_success.configure(text=str(yt_success_count))
        
        # Update progress bar
        if stats["imported"] > 0:
            prog_val = stats["published"] / stats["imported"]
            self.prog_bar.set(prog_val)
            self.prog_lbl.configure(text=f"Progress: {int(prog_val*100)}%")
        else:
            self.prog_bar.set(0.0)
            self.prog_lbl.configure(text="Progress: 0%")

        # Update Scheduler Status line
        sched_state = "Active" if self.queue_mgr.is_publishing else "Idle"
        next_run = "Staggered Delay" if self.queue_mgr.is_publishing else "--"
        self.sched_lbl.configure(text=f"Scheduler Status: {sched_state} | Next Run: {next_run}")

    def _start_posting(self):
        if self.active_job_id:
            self.queue_mgr.start_publisher_loop()
            self._update_stats_display()

    def _pause_posting(self):
        self.queue_mgr.pause_publisher_loop()
        self._update_stats_display()

    def _stop_posting(self):
        self.queue_mgr.stop_publisher_loop()
        self._update_stats_display()

    def _import_cart(self):
        if self.active_job_id:
            self.queue_mgr.start_import_job(self.active_job_id)

    def _generate_assets(self):
        if self.active_job_id:
            self.queue_mgr.start_assets_generation(self.active_job_id)

    def _poll_progress(self):
        self._update_stats_display()
        
        # Check if queue has a currently rendering / active item to preview
        if self.active_job_id:
            try:
                active_item = self.queue_mgr.get_currently_processing_item(self.active_job_id)
                if active_item:
                    title = active_item.get("pin_title") or active_item.get("product_title") or "Processing..."
                    self.title_val.configure(text=title[:80] + "..." if len(title) > 80 else title, text_color=TEXT_COLOR)
                    
                    price = active_item.get("price", 0.0)
                    self.price_val.configure(text=f"Price: {price}")
                    
                    url = active_item.get("affiliate_url") or active_item.get("original_url") or "--"
                    self.link_val.configure(text=f"Link: {url[:60]}...")
                    
                    board = active_item.get("board") or "--"
                    self.board_val.configure(text=f"Board: {board}")
                    
                    # Update preview thumbnail
                    pin_path = active_item.get("image_path")
                    if pin_path and os.path.exists(pin_path):
                        pil_img = Image.open(pin_path)
                        pil_img.thumbnail((220, 330), Image.Resampling.LANCZOS)
                        self.tk_thumb = ImageTk.PhotoImage(pil_img)
                        self.img_panel.configure(image=self.tk_thumb, text="")
                    else:
                        self.img_panel.configure(image=None, text="Rendering Assets...")
            except Exception:
                pass
                
        # Poll every 3 seconds
        self.after(3000, self._poll_progress)
