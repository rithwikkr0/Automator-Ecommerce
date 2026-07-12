import os
import json
import tkinter as tk
import customtkinter as ctk
import subprocess
from PIL import Image, ImageTk
from src.database.db_manager import DBManager
from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL,
    COLOR_SUCCESS, COLOR_FAILED, COLOR_WARNING,
    create_glass_card, create_accent_button, create_secondary_button
)

class QueueView(ctk.CTkFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, fg_color=BG_COLOR)
        self.db = DBManager()
        
        self.active_job_id = None

        # Title
        title_lbl = ctk.CTkLabel(self, text="Posting Queue Manager", font=FONT_HEADING, text_color=TEXT_COLOR)
        title_lbl.pack(anchor="w", padx=30, pady=(25, 10))

        # Job selection row
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=30, pady=5)
        
        lbl_job = ctk.CTkLabel(row, text="Select Campaign:", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_job.pack(side="left", padx=(0, 10))
        
        self.job_opt = ctk.CTkOptionMenu(row, values=[], command=self._on_job_selected)
        self.job_opt.pack(side="left", padx=(0, 10))
        
        self.refresh_btn = create_secondary_button(row, "Refresh List", self._load_queue_list)
        self.refresh_btn.pack(side="left")
        
        # Retry Failed Items button
        self.retry_btn = create_accent_button(row, "↺ Retry Failed Items", self._retry_failed, height=32)
        self.retry_btn.pack(side="left", padx=(10, 0))

        # Scrollable table container
        self.table_frame = ctk.CTkScrollableFrame(self, fg_color=CARD_COLOR, border_color=CARD_BORDER, border_width=1, corner_radius=12)
        self.table_frame.pack(fill="both", expand=True, padx=30, pady=(15, 20))

        # Header titles
        self._build_table_header()

        self._refresh_jobs_list()

    def _build_table_header(self):
        h = ctk.CTkFrame(self.table_frame, fg_color="#1C1C28", height=35)
        h.pack(fill="x", pady=(0, 10))
        
        headers = [("ASIN", 100), ("Pin Title", 250), ("Board Target", 120), ("Status", 100), ("Action Operations", 240)]
        for label, width in headers:
            lbl = ctk.CTkLabel(h, text=label, font=FONT_BODY_BOLD, text_color=TEXT_COLOR, width=width, anchor="w")
            lbl.pack(side="left", padx=10)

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
                self._load_queue_list()

    def _load_queue_list(self):
        # Clear existing rows (keep headers)
        for child in self.table_frame.winfo_children():
            if child != self.table_frame.winfo_children()[0]: # keep header
                child.destroy()
                
        if not self.active_job_id:
            return
            
        queue_items = self.db.get_job_queue(self.active_job_id)
        for item in queue_items:
            self._create_row(item)

    def _create_row(self, item: dict):
        r = ctk.CTkFrame(self.table_frame, fg_color="transparent")
        r.pack(fill="x", pady=4)
        
        # Color state badge
        status = item.get("status", "Pending")
        status_color = TEXT_MUTED
        if status == "Approved":
            status_color = COLOR_SUCCESS
        elif status == "Failed":
            status_color = COLOR_FAILED
        elif status == "Running":
            status_color = COLOR_WARNING
            
        # Draw columns
        asin_lbl = ctk.CTkLabel(r, text=item.get("asin", ""), font=FONT_BODY, text_color=TEXT_COLOR, width=100, anchor="w")
        asin_lbl.pack(side="left", padx=10)
        
        title = item.get("pin_title") or item.get("product_title") or "Generating assets..."
        title_lbl = ctk.CTkLabel(r, text=title[:32] + "..." if len(title) > 32 else title, font=FONT_BODY, text_color=TEXT_MUTED, width=250, anchor="w")
        title_lbl.pack(side="left", padx=10)
        
        board = item.get("board") or "--"
        board_lbl = ctk.CTkLabel(r, text=board, font=FONT_BODY, text_color=TEXT_COLOR, width=120, anchor="w")
        board_lbl.pack(side="left", padx=10)
        
        status_lbl = ctk.CTkLabel(r, text=status, font=FONT_BODY_BOLD, text_color=status_color, width=100, anchor="w")
        status_lbl.pack(side="left", padx=10)
        
        # Action Buttons frame
        ops = ctk.CTkFrame(r, fg_color="transparent", width=240)
        ops.pack(side="left", padx=10)
        
        # Toggle approve/skip/retry operation
        if status in ("Pending", "Pending Review", "Skipped"):
            app_btn = create_accent_button(ops, "Approve", lambda q=item["id"]: self._toggle_approve(q), height=28, width=70)
            app_btn.pack(side="left", padx=2)
        elif status == "Approved":
            skip_btn = create_secondary_button(ops, "Skip", lambda q=item["id"]: self._toggle_skip(q), height=28, width=70)
            skip_btn.pack(side="left", padx=2)
        elif status == "Failed":
            retry_btn = create_accent_button(ops, "Retry", lambda q=item["id"]: self._retry_single(q), height=28, width=70)
            retry_btn.pack(side="left", padx=2)
            
        edit_btn = create_secondary_button(ops, "Edit", lambda q=item: self._edit_dialog(q), height=28, width=50)
        edit_btn.pack(side="left", padx=2)

        prev_btn = create_secondary_button(ops, "Preview", lambda q=item: self._preview_dialog(q), height=28, width=70)
        prev_btn.pack(side="left", padx=2)

    def _toggle_approve(self, queue_id: int):
        self.db.update_queue_item(queue_id, {"status": "Approved"})
        self._load_queue_list()

    def _toggle_skip(self, queue_id: int):
        self.db.update_queue_item(queue_id, {"status": "Skipped"})
        self._load_queue_list()

    def _retry_single(self, queue_id: int):
        """Reset a single Failed item back to Approved with attempts=0."""
        self.db.update_queue_item(queue_id, {"status": "Approved", "attempts": 0, "error_message": "",
            "pinterest_status": "Pending", "instagram_status": "Pending", "youtube_status": "Pending"})
        self._load_queue_list()

    def _retry_failed(self):
        """Retry all Failed items in the current profile without regenerating assets."""
        profile = self.db.get_active_profile()
        count = self.db.retry_failed_items(profile)
        tk.messagebox.showinfo("Retry Failed Items", f"Reset {count} failed item(s) to Approved. They will be retried on next publish cycle.")
        self._load_queue_list()

    def _edit_dialog(self, item: dict):
        dialog = EditQueueDialog(self, item)
        self.wait_window(dialog)
        self._load_queue_list()

    def _preview_dialog(self, item: dict):
        dialog = PreviewDialog(self, item)
        self.wait_window(dialog)


class EditQueueDialog(ctk.CTkToplevel):
    def __init__(self, parent, item: dict):
        super().__init__(parent)
        self.db = DBManager()
        self.item_id = item["id"]
        
        self.title("Edit Pin Metadata Details")
        self.geometry("500x820")
        self.configure(fg_color=BG_COLOR)
        
        self.transient(parent)
        self.grab_set()
        
        # Scroll container
        scroll = ctk.CTkScrollableFrame(self, fg_color=BG_COLOR)
        scroll.pack(fill="both", expand=True, padx=20, pady=20)
        
        lbl_header = ctk.CTkLabel(scroll, text="Manual Review Editor", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl_header.pack(pady=15)
        
        # 1. Title Input
        lbl_t = ctk.CTkLabel(scroll, text="Product Copy Title", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_t.pack(anchor="w", padx=10, pady=(10, 2))
        self.title_entry = ctk.CTkEntry(scroll)
        self.title_entry.pack(fill="x", padx=10, pady=2)
        self.title_entry.insert(0, item.get("pin_title") or "")
        
        # 2. Description Text Area
        lbl_d = ctk.CTkLabel(scroll, text="Caption Description", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_d.pack(anchor="w", padx=10, pady=(10, 2))
        self.desc_txt = ctk.CTkTextbox(scroll, height=120)
        self.desc_txt.pack(fill="x", padx=10, pady=2)
        self.desc_txt.insert("0.0", item.get("pin_description") or "")
        
        # 3. Board Name
        lbl_b = ctk.CTkLabel(scroll, text="Target Board Target", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_b.pack(anchor="w", padx=10, pady=(10, 2))
        self.board_entry = ctk.CTkEntry(scroll)
        self.board_entry.pack(fill="x", padx=10, pady=2)
        self.board_entry.insert(0, item.get("board") or "")

        # 4. CTA
        lbl_c = ctk.CTkLabel(scroll, text="CTA Call-To-Action", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_c.pack(anchor="w", padx=10, pady=(10, 2))
        self.cta_entry = ctk.CTkEntry(scroll)
        self.cta_entry.pack(fill="x", padx=10, pady=2)
        self.cta_entry.insert(0, item.get("pin_cta") or "")

        # 5. Alt Text
        lbl_a = ctk.CTkLabel(scroll, text="Alt Image Text", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_a.pack(anchor="w", padx=10, pady=(10, 2))
        self.alt_entry = ctk.CTkEntry(scroll)
        self.alt_entry.pack(fill="x", padx=10, pady=2)
        self.alt_entry.insert(0, item.get("pin_alt_text") or "")
        
        # 6. Destinations checklist
        lbl_dest = ctk.CTkLabel(scroll, text="Selected Platforms / Destinations", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_dest.pack(anchor="w", padx=10, pady=(15, 2))
        
        self.dest_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        self.dest_frame.pack(fill="x", padx=10, pady=5)
        
        dests = []
        try:
            dests = json.loads(item.get("published_platforms", '["Pinterest"]'))
        except Exception:
            dests = ["Pinterest"]
            
        self.pin_check = ctk.CTkCheckBox(self.dest_frame, text="Pinterest")
        self.pin_check.pack(side="left", padx=(0, 20))
        if "Pinterest" in dests:
            self.pin_check.select()
            
        self.ig_check = ctk.CTkCheckBox(self.dest_frame, text="Instagram Reels")
        self.ig_check.pack(side="left", padx=(0, 20))
        if "Instagram" in dests:
            self.ig_check.select()

        self.yt_check = ctk.CTkCheckBox(self.dest_frame, text="YouTube Shorts")
        self.yt_check.pack(side="left")
        if "YouTube" in dests:
            self.yt_check.select()

        # Platforms Independent Scheduling Configurations
        lbl_sched_header = ctk.CTkLabel(scroll, text="Platform Independent Scheduling Settings", font=FONT_BODY_BOLD, text_color=TEXT_COLOR)
        lbl_sched_header.pack(anchor="w", padx=10, pady=(20, 5))
        
        # 1. Pinterest Scheduling
        pin_sched_row = ctk.CTkFrame(scroll, fg_color="transparent")
        pin_sched_row.pack(fill="x", padx=10, pady=2)
        self.pin_sched_check = ctk.CTkCheckBox(pin_sched_row, text="Enable Pinterest Scheduling")
        self.pin_sched_check.pack(side="left", padx=(0, 20))
        if item.get("pinterest_schedule_enabled", 0) == 1:
            self.pin_sched_check.select()
        self.pin_sched_entry = ctk.CTkEntry(pin_sched_row, placeholder_text="YYYY-MM-DD HH:MM:SS", width=200)
        self.pin_sched_entry.pack(side="left")
        self.pin_sched_entry.insert(0, item.get("pinterest_scheduled_time") or "")

        # 2. Instagram Scheduling
        ig_sched_row = ctk.CTkFrame(scroll, fg_color="transparent")
        ig_sched_row.pack(fill="x", padx=10, pady=2)
        self.ig_sched_check = ctk.CTkCheckBox(ig_sched_row, text="Enable Instagram Scheduling")
        self.ig_sched_check.pack(side="left", padx=(0, 20))
        if item.get("instagram_schedule_enabled", 0) == 1:
            self.ig_sched_check.select()
        self.ig_sched_entry = ctk.CTkEntry(ig_sched_row, placeholder_text="YYYY-MM-DD HH:MM:SS", width=200)
        self.ig_sched_entry.pack(side="left")
        self.ig_sched_entry.insert(0, item.get("instagram_scheduled_time") or "")

        # 3. YouTube Scheduling
        yt_sched_row = ctk.CTkFrame(scroll, fg_color="transparent")
        yt_sched_row.pack(fill="x", padx=10, pady=2)
        self.yt_sched_check = ctk.CTkCheckBox(yt_sched_row, text="Enable YouTube Scheduling")
        self.yt_sched_check.pack(side="left", padx=(0, 20))
        if item.get("youtube_schedule_enabled", 0) == 1:
            self.yt_sched_check.select()
        self.yt_sched_entry = ctk.CTkEntry(yt_sched_row, placeholder_text="YYYY-MM-DD HH:MM:SS", width=200)
        self.yt_sched_entry.pack(side="left")
        self.yt_sched_entry.insert(0, item.get("youtube_scheduled_time") or "")

        # Operations Row
        row = ctk.CTkFrame(scroll, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=25)
        
        save_btn = create_accent_button(row, "Save Details", self._save)
        save_btn.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        cancel_btn = create_secondary_button(row, "Cancel", self.destroy)
        cancel_btn.pack(side="left", fill="x", expand=True)
 
    def _save(self):
        dests = []
        if self.pin_check.get() == 1: dests.append("Pinterest")
        if self.ig_check.get() == 1: dests.append("Instagram")
        if self.yt_check.get() == 1: dests.append("YouTube")
        
        self.db.update_queue_item(self.item_id, {
            "pin_title": self.title_entry.get(),
            "pin_description": self.desc_txt.get("0.0", tk.END).strip(),
            "board": self.board_entry.get(),
            "pin_cta": self.cta_entry.get(),
            "pin_alt_text": self.alt_entry.get(),
            "published_platforms": json.dumps(dests),
            "pinterest_schedule_enabled": 1 if self.pin_sched_check.get() == 1 else 0,
            "pinterest_scheduled_time": self.pin_sched_entry.get().strip() or None,
            "instagram_schedule_enabled": 1 if self.ig_sched_check.get() == 1 else 0,
            "instagram_scheduled_time": self.ig_sched_entry.get().strip() or None,
            "youtube_schedule_enabled": 1 if self.yt_sched_check.get() == 1 else 0,
            "youtube_scheduled_time": self.yt_sched_entry.get().strip() or None
        })
        self.destroy()


class PreviewDialog(ctk.CTkToplevel):
    def __init__(self, parent, item: dict):
        super().__init__(parent)
        self.title("Preview Campaign Assets")
        self.geometry("700x850")
        self.configure(fg_color=BG_COLOR)
        
        self.transient(parent)
        self.grab_set()
        
        scroll = ctk.CTkScrollableFrame(self, fg_color=BG_COLOR)
        scroll.pack(fill="both", expand=True, padx=20, pady=20)
        
        lbl = ctk.CTkLabel(scroll, text="Asset Preview Card", font=FONT_HEADING, text_color=TEXT_COLOR)
        lbl.pack(pady=10)
        
        # 1. Render Pinterest Pin Image
        pin_path = item.get("image_path")
        if pin_path and os.path.exists(pin_path):
            try:
                # Load image dynamically
                pil_img = Image.open(pin_path)
                pil_img.thumbnail((300, 450), Image.Resampling.LANCZOS)
                self.img_tk = ImageTk.PhotoImage(pil_img)
                
                img_lbl = ctk.CTkLabel(scroll, image=self.img_tk, text="")
                img_lbl.pack(pady=10)
            except Exception as e:
                err_lbl = ctk.CTkLabel(scroll, text=f"Failed to load image preview: {e}", text_color=COLOR_FAILED)
                err_lbl.pack(pady=10)
        else:
            no_img = ctk.CTkLabel(scroll, text="No Pin Image asset generated yet.", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
            no_img.pack(pady=10)
            
        # 2. Instagram Reel Preview button
        reel_path = item.get("reel_path")
        if reel_path and os.path.exists(reel_path):
            reel_btn = create_accent_button(scroll, "▶  Play Instagram Reel MP4", lambda: self._play_video(reel_path))
            reel_btn.pack(pady=15)
        else:
            no_reel = ctk.CTkLabel(scroll, text="No Instagram Reel video asset generated.", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
            no_reel.pack(pady=5)
            
        # 3. Caption block
        lbl_c = ctk.CTkLabel(scroll, text="Full Copywriting Caption:", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl_c.pack(anchor="w", padx=10, pady=(15, 5))
        
        caption_box = ctk.CTkTextbox(scroll, height=200)
        caption_box.pack(fill="x", padx=10, pady=5)
        
        desc = item.get("pin_description") or ""
        cta = item.get("pin_cta") or ""
        hashtags = item.get("pin_hashtags") or ""
        keywords = item.get("pin_keywords") or ""
        full_text = f"{desc}\n\n{cta}\n\nSearch Terms: {keywords}\n\n{hashtags}"
        
        caption_box.insert("0.0", full_text)
        caption_box.configure(state="disabled")
        
        # 4. Details list card
        details_frame = create_glass_card(scroll)
        details_frame.pack(fill="x", padx=10, pady=15, ipady=10)
        
        details = [
            ("Target Board:", item.get("board", "--")),
            ("Selected Platforms:", item.get("published_platforms", "[\"Pinterest\"]")),
            ("Pinterest Status:", item.get("pinterest_status", "Pending")),
            ("Instagram Status:", item.get("instagram_status", "Pending")),
            ("YouTube Status:", item.get("youtube_status", "Pending")),
            ("Retry Attempts:", f"{item.get('attempts', 0)} / 3")
        ]
        
        for k, v in details:
            row = ctk.CTkFrame(details_frame, fg_color="transparent")
            row.pack(fill="x", padx=15, pady=3)
            ctk.CTkLabel(row, text=k, font=FONT_BODY_BOLD, text_color=TEXT_MUTED, width=150, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=v, font=FONT_BODY, text_color=TEXT_COLOR, anchor="w").pack(side="left")
            
        # Close Button
        close_btn = create_secondary_button(scroll, "Close Preview", self.destroy)
        close_btn.pack(pady=15)

    def _play_video(self, path):
        try:
            import platform
            if platform.system() == "Windows":
                os.startfile(path)
            elif platform.system() == "Darwin":
                subprocess.run(["open", path])
            else:
                subprocess.run(["xdg-open", path])
        except Exception as e:
            tk.messagebox.showerror("Error", f"Failed to play video file: {e}")
