"""
Reply Queue View — Safe Comment Reply Manager

Shows comments from social platforms where users asked for product info.
Operators review suggested replies, edit them, then approve or dismiss — 
no auto-sending, full manual control before any reply goes out.
"""

import threading
import logging
import customtkinter as ctk
from datetime import datetime

from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    ACCENT_PINK, ACCENT_PURPLE, COLOR_SUCCESS, COLOR_FAILED, COLOR_WARNING,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL, FONT_MONO,
    create_glass_card, create_accent_button, create_secondary_button,
)

logger = logging.getLogger("AmazonPinterestBot")

PLATFORM_COLORS = {
    "Instagram": "#E1306C",
    "Pinterest": "#BD081C",
    "YouTube":   "#FF0000",
}
STATUS_COLORS = {
    "Pending":   COLOR_WARNING,
    "Approved":  ACCENT_PURPLE,
    "Sent":      COLOR_SUCCESS,
    "Dismissed": "#555566",
}


class ReplyQueueView(ctk.CTkFrame):
    """Manual comment reply queue management panel."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.db  = app.queue_mgr.db

        self._items      = []   # list of queue row dicts
        self._selected   = None
        self._row_widgets = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_body()
        self._load_queue()

    # ─────────────────────────────────────────────────────────────────────────
    # Layout
    # ─────────────────────────────────────────────────────────────────────────
    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=28, pady=(22, 0))
        hdr.grid_columnconfigure(1, weight=1)

        left = ctk.CTkFrame(hdr, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(left, text="💬  Comment Reply Queue",
                     font=FONT_HEADING, text_color=TEXT_COLOR).pack(anchor="w")
        ctk.CTkLabel(left,
                     text="Review purchase-intent comments and approve replies before sending",
                     font=FONT_SMALL, text_color=TEXT_MUTED).pack(anchor="w")

        # Stat badges
        self._stat_frame = ctk.CTkFrame(hdr, fg_color="transparent")
        self._stat_frame.grid(row=0, column=1, sticky="e")
        self._stat_labels = {}
        for key, label, color in [
            ("pending",   "Pending",   COLOR_WARNING),
            ("approved",  "Approved",  ACCENT_PURPLE),
            ("sent",      "Sent",      COLOR_SUCCESS),
            ("dismissed", "Dismissed", TEXT_MUTED),
        ]:
            badge = ctk.CTkFrame(self._stat_frame, fg_color=CARD_COLOR,
                                 border_color=CARD_BORDER, border_width=1,
                                 corner_radius=8)
            badge.pack(side="left", padx=4)
            ctk.CTkLabel(badge, text=label, font=FONT_SMALL,
                         text_color=TEXT_MUTED).pack(padx=12, pady=(6, 0))
            val_lbl = ctk.CTkLabel(badge, text="0", font=FONT_SUBHEADING,
                                   text_color=color)
            val_lbl.pack(padx=12, pady=(0, 6))
            self._stat_labels[key] = val_lbl

        # Refresh + filter bar
        ctrl = ctk.CTkFrame(self, fg_color="transparent")
        ctrl.grid(row=0, column=0, sticky="e", padx=28, pady=(60, 0))

        self._filter_var = ctk.StringVar(value="Pending")
        filter_seg = ctk.CTkSegmentedButton(
            ctrl,
            values=["Pending", "Approved", "Sent", "Dismissed", "All"],
            variable=self._filter_var,
            command=lambda _: self._load_queue(),
            font=FONT_SMALL,
            selected_color=ACCENT_PINK,
            selected_hover_color="#F50057",
        )
        filter_seg.pack(side="left", padx=(0, 12))
        create_secondary_button(ctrl, "↻  Refresh", self._load_queue, width=90).pack(side="left")

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=28, pady=18)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self._build_list_panel(body)
        self._build_detail_panel(body)

    def _build_list_panel(self, parent):
        """Left: scrollable list of queue items."""
        frame = create_glass_card(parent)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(frame, text="Queued Comments", font=FONT_SUBHEADING,
                     text_color=ACCENT_PINK).grid(row=0, column=0, sticky="w",
                                                  padx=18, pady=(14, 8))

        self._list_scroll = ctk.CTkScrollableFrame(
            frame, fg_color="transparent", label_text="")
        self._list_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self._list_scroll.grid_columnconfigure(0, weight=1)

    def _build_detail_panel(self, parent):
        """Right: detail view for selected item."""
        self._detail_frame = create_glass_card(parent)
        self._detail_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self._detail_frame.grid_columnconfigure(0, weight=1)
        self._detail_frame.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(self._detail_frame, text="Comment Detail",
                     font=FONT_SUBHEADING, text_color=ACCENT_PINK).grid(
            row=0, column=0, sticky="w", padx=18, pady=(14, 4))

        # Comment info labels
        info_f = ctk.CTkFrame(self._detail_frame, fg_color="transparent")
        info_f.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 8))
        info_f.grid_columnconfigure(1, weight=1)

        self._det_labels = {}
        for i, (key, lbl) in enumerate([
            ("platform",     "Platform"),
            ("post_id",      "Post ID"),
            ("commenter",    "Commenter"),
            ("comment_text", "Original Comment"),
            ("created_at",   "Received"),
        ]):
            ctk.CTkLabel(info_f, text=lbl + ":", font=FONT_SMALL,
                         text_color=TEXT_MUTED).grid(row=i, column=0, sticky="w", padx=(0, 12), pady=2)
            val = ctk.CTkLabel(info_f, text="—", font=FONT_SMALL,
                               text_color=TEXT_COLOR, wraplength=260, justify="left")
            val.grid(row=i, column=1, sticky="w", pady=2)
            self._det_labels[key] = val

        ctk.CTkFrame(self._detail_frame, height=1, fg_color=CARD_BORDER).grid(
            row=2, column=0, sticky="ew", padx=18, pady=8)

        # Editable reply textbox
        ctk.CTkLabel(self._detail_frame, text="Suggested Reply  (you may edit)",
                     font=FONT_BODY_BOLD, text_color=TEXT_MUTED).grid(
            row=3, column=0, sticky="w", padx=18, pady=(0, 4))

        self._reply_box = ctk.CTkTextbox(
            self._detail_frame, height=110, font=FONT_BODY,
            fg_color="#111118", text_color=TEXT_COLOR,
            border_color=CARD_BORDER, border_width=1)
        self._reply_box.grid(row=4, column=0, sticky="nsew", padx=18, pady=(0, 12))

        # Action buttons
        act_row = ctk.CTkFrame(self._detail_frame, fg_color="transparent")
        act_row.grid(row=5, column=0, sticky="ew", padx=18, pady=(0, 18))

        self._approve_btn = create_accent_button(
            act_row, "✅  Approve", self._approve_item, use_purple=False)
        self._approve_btn.pack(side="left", padx=(0, 8))
        self._approve_btn.configure(state="disabled")

        self._dismiss_btn = create_secondary_button(
            act_row, "✗  Dismiss", self._dismiss_item)
        self._dismiss_btn.pack(side="left")
        self._dismiss_btn.configure(state="disabled")

        self._copy_btn = create_secondary_button(
            act_row, "📋  Copy Reply", self._copy_reply)
        self._copy_btn.pack(side="right")
        self._copy_btn.configure(state="disabled")

    # ─────────────────────────────────────────────────────────────────────────
    # Data loading
    # ─────────────────────────────────────────────────────────────────────────
    def _get_rq(self):
        from src.core.reply_queue import ReplyQueueManager
        return ReplyQueueManager(self.db)

    def _load_queue(self, _=None):
        rq = self._get_rq()
        profile = self.db.get_active_profile()
        status_filter = self._filter_var.get()

        # All items for stats
        stats = rq.get_stats(profile)
        for key, lbl in self._stat_labels.items():
            lbl.configure(text=str(stats.get(key, 0)))

        # Items matching filter
        all_items = []
        if status_filter == "All":
            for s in ["Pending", "Approved", "Sent", "Dismissed"]:
                items = rq.get_pending(profile, limit=200)
                # get_pending only returns Pending; call raw for others
                all_items += [i for i in items if i["status"] == s]
            # Fetch non-pending via direct query
            try:
                import sqlite3
                conn = sqlite3.connect(self.db.db_path)
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM reply_queue WHERE profile=? ORDER BY created_at DESC LIMIT 200",
                    (profile,)).fetchall()
                all_items = [dict(r) for r in rows]
                conn.close()
            except Exception:
                pass
        elif status_filter == "Pending":
            all_items = rq.get_pending(profile, limit=100)
        else:
            try:
                import sqlite3
                conn = sqlite3.connect(self.db.db_path)
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM reply_queue WHERE profile=? AND status=? "
                    "ORDER BY created_at DESC LIMIT 100",
                    (profile, status_filter)).fetchall()
                all_items = [dict(r) for r in rows]
                conn.close()
            except Exception:
                all_items = []

        self._items = all_items
        self._render_list()

    def _render_list(self):
        for w in self._row_widgets:
            try:
                w.destroy()
            except Exception:
                pass
        self._row_widgets = []

        if not self._items:
            lbl = ctk.CTkLabel(self._list_scroll,
                               text="No items in this filter.\n\nComments are added automatically when\npurchase-intent is detected.",
                               font=FONT_SMALL, text_color=TEXT_MUTED, justify="center")
            lbl.grid(row=0, column=0, pady=40)
            self._row_widgets.append(lbl)
            return

        for i, item in enumerate(self._items):
            self._render_row(i, item)

    def _render_row(self, row_idx, item):
        status   = item.get("status", "Pending")
        platform = item.get("platform", "")
        commenter = item.get("commenter", "")
        comment   = (item.get("comment_text") or "")[:60]
        created   = (item.get("created_at") or "")[:16].replace("T", " ")

        plat_color = PLATFORM_COLORS.get(platform, TEXT_MUTED)
        status_col = STATUS_COLORS.get(status, TEXT_MUTED)

        card = ctk.CTkFrame(self._list_scroll,
                            fg_color=CARD_COLOR if self._selected != item.get("id") else "#1E1E30",
                            border_color=CARD_BORDER, border_width=1,
                            corner_radius=10)
        card.grid(row=row_idx, column=0, sticky="ew", pady=4)
        card.grid_columnconfigure(0, weight=1)
        card.bind("<Button-1>", lambda e, it=item: self._select_item(it))

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(8, 2))
        top.bind("<Button-1>", lambda e, it=item: self._select_item(it))

        ctk.CTkLabel(top, text=platform, font=FONT_SMALL,
                     text_color=plat_color).pack(side="left")
        ctk.CTkLabel(top, text=status, font=FONT_SMALL,
                     text_color=status_col).pack(side="right")

        ctk.CTkLabel(card, text=f"@{commenter}", font=FONT_BODY_BOLD,
                     text_color=TEXT_COLOR).pack(anchor="w", padx=12, pady=(0, 2))
        ctk.CTkLabel(card, text=f'"{comment}…"' if len(item.get("comment_text","")) > 60 else f'"{comment}"',
                     font=FONT_SMALL, text_color=TEXT_MUTED,
                     wraplength=300, justify="left").pack(anchor="w", padx=12, pady=(0, 4))
        ctk.CTkLabel(card, text=created, font=FONT_SMALL,
                     text_color=TEXT_MUTED).pack(anchor="e", padx=12, pady=(0, 6))

        self._row_widgets.append(card)

    def _select_item(self, item):
        self._selected = item.get("id")
        self._render_list()

        for key, lbl in self._det_labels.items():
            val = str(item.get(key, "—") or "—")
            if key == "created_at":
                val = val[:16].replace("T", " ")
            lbl.configure(text=val)

        reply = item.get("suggested_reply", "") or ""
        self._reply_box.configure(state="normal")
        self._reply_box.delete("1.0", "end")
        self._reply_box.insert("end", reply)

        status = item.get("status", "Pending")
        can_act = status in ("Pending",)
        self._approve_btn.configure(state="normal" if can_act else "disabled")
        self._dismiss_btn.configure(state="normal" if status not in ("Sent", "Dismissed") else "disabled")
        self._copy_btn.configure(state="normal")

    # ─────────────────────────────────────────────────────────────────────────
    # Actions
    # ─────────────────────────────────────────────────────────────────────────
    def _approve_item(self):
        if self._selected is None:
            return
        rq = self._get_rq()
        rq.approve(self._selected)
        self._load_queue()

    def _dismiss_item(self):
        if self._selected is None:
            return
        rq = self._get_rq()
        rq.dismiss(self._selected)
        self._load_queue()

    def _copy_reply(self):
        text = self._reply_box.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
