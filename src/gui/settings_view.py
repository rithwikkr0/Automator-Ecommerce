import json
import tkinter as tk
import customtkinter as ctk
from tkinter import filedialog
from src.database.db_manager import DBManager
from src.gui.styles import (
    BG_COLOR, TEXT_COLOR, TEXT_MUTED, CARD_COLOR, CARD_BORDER,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_BODY_BOLD,
    create_glass_card, create_accent_button, create_secondary_button
)

class SettingsView(ctk.CTkFrame):
    def __init__(self, parent, controller=None):
        super().__init__(parent, fg_color=BG_COLOR)
        self.db = DBManager()
        
        # Header title
        title_lbl = ctk.CTkLabel(self, text="Application Configurations", font=FONT_HEADING, text_color=TEXT_COLOR)
        title_lbl.pack(anchor="w", padx=30, pady=(25, 15))

        # Scrollable container for forms
        self.scroll = ctk.CTkScrollableFrame(self, fg_color=BG_COLOR)
        self.scroll.pack(fill="both", expand=True, padx=30, pady=(0, 20))

        self._build_profile_section()
        self._build_amazon_section()
        self._build_ai_section()
        self._build_pinterest_section()
        self._build_instagram_section()
        self._build_youtube_section()
        self._build_music_section()
        self._build_scheduler_section()
        self._build_image_section()
        
        # Save Button
        save_btn = create_accent_button(self.scroll, "Save Configurations", self._save_settings, height=45)
        save_btn.pack(fill="x", padx=10, pady=25)

        self._load_settings()

    def _browse_file(self, entry_widget):
        file_path = filedialog.askopenfilename(filetypes=[("Audio Files", "*.mp3 *.wav *.ogg *.m4a")])
        if file_path:
            entry_widget.delete(0, tk.END)
            entry_widget.insert(0, file_path)

    def _build_profile_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Active Configuration Profile", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Profile selector row
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=5)
        
        self.profile_opt = ctk.CTkOptionMenu(row, values=["Personal", "Business"], command=self._on_profile_change)
        self.profile_opt.pack(side="left", padx=(0, 10))
        
        add_profile_btn = create_secondary_button(row, "+ New Profile", self._add_new_profile_dialog)
        add_profile_btn.pack(side="left")

    def _build_amazon_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Amazon Marketplace & Associates", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Smart Sync checkbox
        self.smart_sync_check = ctk.CTkCheckBox(card, text="Smart Cart Synchronization (Speed up repeats, skip duplicate checks)")
        self.smart_sync_check.pack(anchor="w", padx=20, pady=(5, 10))

        # Marketplace selector
        lbl_m = ctk.CTkLabel(card, text="Marketplace", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_m.pack(anchor="w", padx=20, pady=(5, 2))
        self.market_opt = ctk.CTkOptionMenu(card, values=["amazon.in", "amazon.com", "amazon.co.uk", "amazon.ca", "amazon.de"])
        self.market_opt.pack(fill="x", padx=20, pady=2)
        
        # Associate tracking IDs
        lbl_id = ctk.CTkLabel(card, text="Amazon Associate IDs (comma-separated)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_id.pack(anchor="w", padx=20, pady=(10, 2))
        self.assoc_entry = ctk.CTkEntry(card, placeholder_text="tracking-id-21, tracking-id-2")
        self.assoc_entry.pack(fill="x", padx=20, pady=2)

    def _build_ai_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="AI Content Engine & Prompts", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # AI Provider selector
        lbl_p = ctk.CTkLabel(card, text="AI Provider", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_p.pack(anchor="w", padx=20, pady=(5, 2))
        self.ai_opt = ctk.CTkOptionMenu(card, values=["Gemini", "OpenAI", "Ollama"])
        self.ai_opt.pack(fill="x", padx=20, pady=2)
        
        # API Key (masked)
        lbl_k = ctk.CTkLabel(card, text="API Secret Key", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_k.pack(anchor="w", padx=20, pady=(10, 2))
        self.key_entry = ctk.CTkEntry(card, show="*", placeholder_text="AI Provider API Key")
        self.key_entry.pack(fill="x", padx=20, pady=2)
        
        # Model Name
        lbl_m = ctk.CTkLabel(card, text="Model Name", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_m.pack(anchor="w", padx=20, pady=(10, 2))
        self.model_entry = ctk.CTkEntry(card, placeholder_text="gemini-2.5-flash / gpt-4-turbo / qwen")
        self.model_entry.pack(fill="x", padx=20, pady=2)
        
        # Base URL (for OpenAI / Ollama)
        lbl_u = ctk.CTkLabel(card, text="API Base URL (OpenAI / Ollama only)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_u.pack(anchor="w", padx=20, pady=(10, 2))
        self.base_entry = ctk.CTkEntry(card, placeholder_text="https://api.openai.com/v1")
        self.base_entry.pack(fill="x", padx=20, pady=2)

    def _build_pinterest_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Pinterest Accounts & Publishing", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Accounts list
        lbl_a = ctk.CTkLabel(card, text="Pinterest Account Names (comma-separated)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_a.pack(anchor="w", padx=20, pady=(5, 2))
        self.accounts_entry = ctk.CTkEntry(card, placeholder_text="Account 1, Account 2")
        self.accounts_entry.pack(fill="x", padx=20, pady=2)
        
        # Default board
        lbl_b = ctk.CTkLabel(card, text="Default Board Name", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_b.pack(anchor="w", padx=20, pady=(10, 2))
        self.board_entry = ctk.CTkEntry(card, placeholder_text="Affiliate Products")
        self.board_entry.pack(fill="x", padx=20, pady=2)
        
        # Posting mode
        lbl_m = ctk.CTkLabel(card, text="Posting Workflow Mode", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_m.pack(anchor="w", padx=20, pady=(10, 2))
        self.mode_opt = ctk.CTkOptionMenu(card, values=["Manual Review", "Auto-Publish"])
        self.mode_opt.pack(fill="x", padx=20, pady=2)

        # Destinations mode
        lbl_pub = ctk.CTkLabel(card, text="Active Destinations Mode", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_pub.pack(anchor="w", padx=20, pady=(10, 2))
        self.pub_mode_opt = ctk.CTkOptionMenu(card, values=["All Platforms", "Pinterest only", "Instagram only", "YouTube only", "Pinterest & Instagram"])
        self.pub_mode_opt.pack(fill="x", padx=20, pady=2)

    def _build_instagram_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Instagram Accounts Configuration", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Accounts list
        lbl_a = ctk.CTkLabel(card, text="Instagram Account Names (comma-separated)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_a.pack(anchor="w", padx=20, pady=(5, 2))
        self.ig_accounts_entry = ctk.CTkEntry(card, placeholder_text="insta_account_1, insta_account_2")
        self.ig_accounts_entry.pack(fill="x", padx=20, pady=2)

    def _build_youtube_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="YouTube Shorts Configuration", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Accounts list
        lbl_a = ctk.CTkLabel(card, text="YouTube Account Profile Names (comma-separated)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_a.pack(anchor="w", padx=20, pady=(5, 2))
        self.yt_accounts_entry = ctk.CTkEntry(card, placeholder_text="YT_Account_1, YT_Account_2")
        self.yt_accounts_entry.pack(fill="x", padx=20, pady=2)

    def _build_music_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Reel Background Music per Category", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        self.music_entries = {}
        categories = ["Tech", "Fashion", "Home", "Kitchen", "Beauty", "Fitness"]
        
        for cat in categories:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=4)
            
            lbl_cat = ctk.CTkLabel(row, text=f"{cat} Track:", font=FONT_BODY_BOLD, text_color=TEXT_MUTED, width=120, anchor="w")
            lbl_cat.pack(side="left")
            
            entry = ctk.CTkEntry(row, placeholder_text="Path to local MP3 file...")
            entry.pack(side="left", fill="x", expand=True, padx=5)
            
            browse_btn = create_secondary_button(row, "Browse...", lambda e=entry: self._browse_file(e))
            browse_btn.pack(side="right")
            
            self.music_entries[cat.lower()] = entry

    def _build_scheduler_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="Scheduler & Limits Settings", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))

        # Scheduler Mode selector
        lbl_sm = ctk.CTkLabel(card, text="Scheduler Interval Mode", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_sm.pack(anchor="w", padx=20, pady=(5, 2))
        self.sched_mode_opt = ctk.CTkOptionMenu(card, values=["Hourly", "Every 2 hours", "Every 3 hours", "Every 6 hours", "Daily", "Weekly", "Custom"])
        self.sched_mode_opt.pack(fill="x", padx=20, pady=2)
        
        # Posting delays min / max
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=20, pady=5)
        
        f1 = ctk.CTkFrame(row1, fg_color="transparent")
        f1.pack(side="left", fill="x", expand=True, padx=(0, 10))
        lbl_min = ctk.CTkLabel(f1, text="Min Delay (Custom min)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_min.pack(anchor="w")
        self.min_delay_entry = ctk.CTkEntry(f1)
        self.min_delay_entry.pack(fill="x", pady=2)
        
        f2 = ctk.CTkFrame(row1, fg_color="transparent")
        f2.pack(side="left", fill="x", expand=True)
        lbl_max = ctk.CTkLabel(f2, text="Max Delay (Custom min)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_max.pack(anchor="w")
        self.max_delay_entry = ctk.CTkEntry(f2)
        self.max_delay_entry.pack(fill="x", pady=2)
        
        # Daily posting limit
        lbl_d = ctk.CTkLabel(card, text="Maximum Daily Posting Limit (Posts/day)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_d.pack(anchor="w", padx=20, pady=(10, 2))
        self.daily_limit_entry = ctk.CTkEntry(card)
        self.daily_limit_entry.pack(fill="x", padx=20, pady=2)
        
        # Working hours start / end
        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=20, pady=5)
        
        f3 = ctk.CTkFrame(row2, fg_color="transparent")
        f3.pack(side="left", fill="x", expand=True, padx=(0, 10))
        lbl_sh = ctk.CTkLabel(f3, text="Posting Window Start (HH:MM)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_sh.pack(anchor="w")
        self.sh_entry = ctk.CTkEntry(f3, placeholder_text="09:00")
        self.sh_entry.pack(fill="x", pady=2)
        
        f4 = ctk.CTkFrame(row2, fg_color="transparent")
        f4.pack(side="left", fill="x", expand=True)
        lbl_eh = ctk.CTkLabel(f4, text="Posting Window End (HH:MM)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_eh.pack(anchor="w")
        self.eh_entry = ctk.CTkEntry(f4, placeholder_text="20:00")
        self.eh_entry.pack(fill="x", pady=2)

        # Browser selector & Headless checkbox
        row3 = ctk.CTkFrame(card, fg_color="transparent")
        row3.pack(fill="x", padx=20, pady=(10, 5))
        
        f5 = ctk.CTkFrame(row3, fg_color="transparent")
        f5.pack(side="left", fill="x", expand=True, padx=(0, 10))
        lbl_bt = ctk.CTkLabel(f5, text="Browser Type", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_bt.pack(anchor="w")
        self.browser_opt = ctk.CTkOptionMenu(f5, values=["Chromium", "Chrome", "Microsoft Edge"])
        self.browser_opt.pack(fill="x", pady=2)
        
        f6 = ctk.CTkFrame(row3, fg_color="transparent")
        f6.pack(side="left", fill="x", expand=True)
        lbl_empty = ctk.CTkLabel(f6, text="", font=FONT_BODY_BOLD)
        lbl_empty.pack(anchor="w")
        self.headless_check = ctk.CTkCheckBox(f6, text="Run Headless (Hidden Browser)")
        self.headless_check.pack(pady=5)

        # Custom Profile Path
        lbl_cpp = ctk.CTkLabel(card, text="Custom Browser Profile Path (optional)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_cpp.pack(anchor="w", padx=20, pady=(10, 2))
        self.cpp_entry = ctk.CTkEntry(card, placeholder_text="C:\\Users\\Username\\AppData\\Local\\Google\\Chrome\\User Data")
        self.cpp_entry.pack(fill="x", padx=20, pady=2)

    def _build_image_section(self):
        card = create_glass_card(self.scroll)
        card.pack(fill="x", padx=10, pady=10, ipady=10)
        
        lbl = ctk.CTkLabel(card, text="PIL Image Editing & Canvas Designer", font=FONT_SUBHEADING, text_color=TEXT_COLOR)
        lbl.pack(anchor="w", padx=20, pady=(15, 10))
        
        # Price Badge dropdown
        lbl_b = ctk.CTkLabel(card, text="Price Badge Style", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_b.pack(anchor="w", padx=20, pady=(5, 2))
        self.badge_style_opt = ctk.CTkOptionMenu(card, values=["Rounded", "Sticker", "Premium", "Ribbon"])
        self.badge_style_opt.pack(fill="x", padx=20, pady=2)

        # Checkbox toggles for transformations
        self.autocrop_check = ctk.CTkCheckBox(card, text="Autocrop white/black empty margins")
        self.autocrop_check.pack(anchor="w", padx=20, pady=5)
        
        self.compress_check = ctk.CTkCheckBox(card, text="Compress Image size (Quality 85 JPEG)")
        self.compress_check.pack(anchor="w", padx=20, pady=5)
        
        self.sharpen_check = ctk.CTkCheckBox(card, text="Apply Sharpen filters")
        self.sharpen_check.pack(anchor="w", padx=20, pady=5)
        
        # Watermark entry
        lbl_w = ctk.CTkLabel(card, text="Watermark Text Overlay (optional)", font=FONT_BODY_BOLD, text_color=TEXT_MUTED)
        lbl_w.pack(anchor="w", padx=20, pady=(10, 2))
        self.watermark_entry = ctk.CTkEntry(card, placeholder_text="MyAffiliateShop.com")
        self.watermark_entry.pack(fill="x", padx=20, pady=2)

    # --- SETTINGS LOADING & SYNC ---
    def _on_profile_change(self, profile: str):
        self.db.set_active_profile(profile)
        self._load_settings()

    def _load_settings(self):
        profile = self.db.get_active_profile()
        self.profile_opt.set(profile)
        
        smart_sync = self.db.get_setting(profile, "smart_cart_sync", "True") == "True"
        if smart_sync:
            self.smart_sync_check.select()
        else:
            self.smart_sync_check.deselect()

        self.market_opt.set(self.db.get_setting(profile, "amazon_marketplace", "amazon.in"))
        
        try:
            assoc_ids = json.loads(self.db.get_setting(profile, "amazon_associate_ids", "[]"))
        except Exception:
            assoc_ids = []
        self.assoc_entry.delete(0, tk.END)
        self.assoc_entry.insert(0, ", ".join(assoc_ids))
        
        self.ai_opt.set(self.db.get_setting(profile, "ai_provider", "Gemini"))
        
        provider = self.ai_opt.get()
        key_field = "gemini_api_key" if provider == "Gemini" else "openai_api_key"
        self.key_entry.delete(0, tk.END)
        self.key_entry.insert(0, self.db.get_setting(profile, key_field, "", is_encrypted=1))
        
        self.model_entry.delete(0, tk.END)
        self.model_entry.insert(0, self.db.get_setting(profile, "ai_model", "gemini-2.5-flash"))
        
        self.base_entry.delete(0, tk.END)
        self.base_entry.insert(0, self.db.get_setting(profile, "openai_api_base", "https://api.openai.com/v1"))
        
        try:
            accs = json.loads(self.db.get_setting(profile, "pinterest_accounts", "[]"))
        except Exception:
            accs = []
        self.accounts_entry.delete(0, tk.END)
        self.accounts_entry.insert(0, ", ".join(accs))
        
        self.board_entry.delete(0, tk.END)
        self.board_entry.insert(0, self.db.get_setting(profile, "default_board", "Affiliate Products"))
        
        self.mode_opt.set(self.db.get_setting(profile, "posting_mode", "Manual Review"))
        self.pub_mode_opt.set(self.db.get_setting(profile, "publishing_mode", "All Platforms"))

        try:
            ig_accs = json.loads(self.db.get_setting(profile, "instagram_accounts", "[]"))
        except Exception:
            ig_accs = []
        self.ig_accounts_entry.delete(0, tk.END)
        self.ig_accounts_entry.insert(0, ", ".join(ig_accs))

        try:
            yt_accs = json.loads(self.db.get_setting(profile, "youtube_accounts", "[]"))
        except Exception:
            yt_accs = []
        self.yt_accounts_entry.delete(0, tk.END)
        self.yt_accounts_entry.insert(0, ", ".join(yt_accs))

        # Load Category Music paths
        for cat in ["tech", "fashion", "home", "kitchen", "beauty", "fitness"]:
            val = self.db.get_setting(profile, f"music_{cat}", "")
            self.music_entries[cat].delete(0, tk.END)
            self.music_entries[cat].insert(0, val)

        self.sched_mode_opt.set(self.db.get_setting(profile, "scheduler_mode", "Custom"))
        
        self.min_delay_entry.delete(0, tk.END)
        self.min_delay_entry.insert(0, self.db.get_setting(profile, "posting_interval_min", "45"))
        
        self.max_delay_entry.delete(0, tk.END)
        self.max_delay_entry.insert(0, self.db.get_setting(profile, "posting_interval_max", "80"))
        
        self.daily_limit_entry.delete(0, tk.END)
        self.daily_limit_entry.insert(0, self.db.get_setting(profile, "daily_posting_limit", "15"))
        
        self.sh_entry.delete(0, tk.END)
        self.sh_entry.insert(0, self.db.get_setting(profile, "working_hours_start", "09:00"))
        
        self.eh_entry.delete(0, tk.END)
        self.eh_entry.insert(0, self.db.get_setting(profile, "working_hours_end", "20:00"))
        
        self.browser_opt.set(self.db.get_setting(profile, "browser_type", "Chromium"))
        self.badge_style_opt.set(self.db.get_setting(profile, "price_badge_style", "Rounded"))
        
        headless = self.db.get_setting(profile, "headless_mode", "False") == "True"
        if headless:
            self.headless_check.select()
        else:
            self.headless_check.deselect()
            
        autocrop = self.db.get_setting(profile, "image_autocrop", "True") == "True"
        if autocrop:
            self.autocrop_check.select()
        else:
            self.autocrop_check.deselect()
            
        compress = self.db.get_setting(profile, "image_compress", "True") == "True"
        if compress:
            self.compress_check.select()
        else:
            self.compress_check.deselect()
            
        sharpen = self.db.get_setting(profile, "image_sharpen", "True") == "True"
        if sharpen:
            self.sharpen_check.select()
        else:
            self.sharpen_check.deselect()
            
        self.watermark_entry.delete(0, tk.END)
        self.watermark_entry.insert(0, self.db.get_setting(profile, "image_watermark", ""))

        self.cpp_entry.delete(0, tk.END)
        self.cpp_entry.insert(0, self.db.get_setting(profile, "custom_browser_profile_path", ""))

    def _save_settings(self):
        profile = self.db.get_active_profile()
        
        self.db.set_setting(profile, "smart_cart_sync", str(self.smart_sync_check.get() == 1))
        self.db.set_setting(profile, "amazon_marketplace", self.market_opt.get())
        
        ids = [i.strip() for i in self.assoc_entry.get().split(",") if i.strip()]
        self.db.set_setting(profile, "amazon_associate_ids", json.dumps(ids))
        
        provider = self.ai_opt.get()
        self.db.set_setting(profile, "ai_provider", provider)
        
        key_field = "gemini_api_key" if provider == "Gemini" else "openai_api_key"
        self.db.set_setting(profile, key_field, self.key_entry.get(), is_encrypted=1)
        
        self.db.set_setting(profile, "ai_model", self.model_entry.get())
        self.db.set_setting(profile, "openai_api_base", self.base_entry.get())
        
        accs = [a.strip() for a in self.accounts_entry.get().split(",") if a.strip()]
        self.db.set_setting(profile, "pinterest_accounts", json.dumps(accs))
        
        self.db.set_setting(profile, "default_board", self.board_entry.get())
        self.db.set_setting(profile, "posting_mode", self.mode_opt.get())
        self.db.set_setting(profile, "publishing_mode", self.pub_mode_opt.get())

        ig_accs = [i.strip() for i in self.ig_accounts_entry.get().split(",") if i.strip()]
        self.db.set_setting(profile, "instagram_accounts", json.dumps(ig_accs))

        yt_accs = [y.strip() for y in self.yt_accounts_entry.get().split(",") if y.strip()]
        self.db.set_setting(profile, "youtube_accounts", json.dumps(yt_accs))

        # Save Category Music paths
        for cat in ["tech", "fashion", "home", "kitchen", "beauty", "fitness"]:
            self.db.set_setting(profile, f"music_{cat}", self.music_entries[cat].get())

        self.db.set_setting(profile, "scheduler_mode", self.sched_mode_opt.get())
        self.db.set_setting(profile, "posting_interval_min", self.min_delay_entry.get())
        self.db.set_setting(profile, "posting_interval_max", self.max_delay_entry.get())
        self.db.set_setting(profile, "daily_posting_limit", self.daily_limit_entry.get())
        self.db.set_setting(profile, "working_hours_start", self.sh_entry.get())
        self.db.set_setting(profile, "working_hours_end", self.eh_entry.get())
        
        self.db.set_setting(profile, "browser_type", self.browser_opt.get())
        self.db.set_setting(profile, "price_badge_style", self.badge_style_opt.get())
        self.db.set_setting(profile, "headless_mode", str(self.headless_check.get() == 1))
        
        self.db.set_setting(profile, "image_autocrop", str(self.autocrop_check.get() == 1))
        self.db.set_setting(profile, "image_compress", str(self.compress_check.get() == 1))
        self.db.set_setting(profile, "image_sharpen", str(self.sharpen_check.get() == 1))
        self.db.set_setting(profile, "image_watermark", self.watermark_entry.get())
        self.db.set_setting(profile, "custom_browser_profile_path", self.cpp_entry.get())
        
        tk.messagebox.showinfo("Success", f"Configurations for Profile '{profile}' saved successfully!")

    def _add_new_profile_dialog(self):
        dialog = ctk.CTkInputDialog(text="Enter new profile name:", title="Add Profile")
        name = dialog.get_input()
        if name and name.strip():
            clean_name = name.strip()
            self.db.get_setting(clean_name, "amazon_marketplace", "amazon.in")
            self.profile_opt.configure(values=self.db.list_profiles())
            self.profile_opt.set(clean_name)
            self._on_profile_change(clean_name)
