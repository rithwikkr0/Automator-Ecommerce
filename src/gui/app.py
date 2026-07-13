import customtkinter as ctk
import logging
from src.core.queue_manager import QueueManager
from src.gui.styles import (
    BG_COLOR, SIDEBAR_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED, ACCENT_PINK,
    FONT_SMALL, FONT_BODY_BOLD
)

# Import sub-views
from src.gui.dashboard import DashboardView
from src.gui.queue_view import QueueView
from src.gui.history_view import HistoryView
from src.gui.analytics_view import AnalyticsView
from src.gui.settings_view import SettingsView
from src.gui.logs_view import LogsView
from src.gui.explainer_view import ExplainerView
from src.gui.reply_queue_view import ReplyQueueView

logger = logging.getLogger("AmazonPinterestBot")

class MainWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # Configure App Window
        self.title("Amazon Cart → Pinterest Affiliate Automation Bot")
        self.geometry("1300x850")
        self.configure(fg_color=BG_COLOR)

        # Initialize core pipeline queue manager
        self.queue_mgr = QueueManager()

        # Layout grids (Sidebar column + content container column)
        self.grid_columnconfigure(0, weight=0, minsize=260)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.frames = {}
        self.active_frame_name = None

        self._create_sidebar()
        self._create_content_container()
        self._bind_keyboard_shortcuts()

        # Start at Dashboard View
        self.select_frame("Dashboard")
        logger.info("MainWindow CustomTkinter shell initialized.")

    def _create_sidebar(self):
        sidebar = ctk.CTkFrame(
            self,
            fg_color=SIDEBAR_COLOR,
            border_color=CARD_BORDER,
            border_width=1.5,
            corner_radius=0
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_columnconfigure(0, weight=1)

        # Logo text
        logo_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        logo_frame.pack(fill="x", padx=20, pady=(30, 20))

        logo_lbl = ctk.CTkLabel(logo_frame, text="🛒 PinAffiliate AI", font=("Segoe UI", 20, "bold"), text_color=ACCENT_PINK)
        logo_lbl.pack(anchor="w")

        sub_lbl = ctk.CTkLabel(logo_frame, text="Amazon -> Pinterest Bot", font=FONT_SMALL, text_color=TEXT_MUTED)
        sub_lbl.pack(anchor="w", pady=(2, 0))

        # Navigation menu items
        self.nav_buttons = {}
        nav_items = [
            ("Dashboard",    "📊 Dashboard Console"),
            ("Posting Queue", "📋 Posting Queue"),
            ("History Log",   "📂 Campaign History"),
            ("Analytics",     "📈 Stats & Analytics"),
            ("Explainer",     "🎬 GitHub Explainer"),
            ("Reply Queue",   "💬 Reply Queue"),
            ("Settings",      "⚙️ Configurations"),
            ("Logs",          "📋 System Console Logs")
        ]

        nav_list_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav_list_frame.pack(fill="both", expand=True, padx=15, pady=10)

        for name, label in nav_items:
            btn = ctk.CTkButton(
                nav_list_frame,
                text=label,
                anchor="w",
                fg_color="transparent",
                text_color=TEXT_COLOR,
                font=FONT_BODY_BOLD,
                height=42,
                corner_radius=8,
                hover_color="#1E1E2C",
                command=lambda n=name: self.select_frame(n)
            )
            btn.pack(fill="x", pady=4)
            self.nav_buttons[name] = btn

        # Footer
        footer = ctk.CTkLabel(sidebar, text="v4.0.0 AI Content Studio", font=FONT_SMALL, text_color=TEXT_MUTED)
        footer.pack(side="bottom", pady=20)

    def _create_content_container(self):
        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.grid(row=0, column=1, sticky="nsew")
        self.container.grid_columnconfigure(0, weight=1)
        self.container.grid_rowconfigure(0, weight=1)

        self.view_classes = {
            "Dashboard":    DashboardView,
            "Posting Queue": QueueView,
            "History Log":  HistoryView,
            "Analytics":    AnalyticsView,
            "Explainer":    ExplainerView,
            "Reply Queue":  ReplyQueueView,
            "Settings":     SettingsView,
            "Logs":         LogsView
        }

    def select_frame(self, name):
        """Displays the specified frame and updates navigation button styling."""
        if self.active_frame_name == name:
            return

        if name not in self.frames:
            view_cls = self.view_classes[name]
            self.frames[name] = view_cls(self.container, self)

        # Highlight sidebar active button
        for btn_name, btn in self.nav_buttons.items():
            if btn_name == name:
                btn.configure(fg_color=ACCENT_PINK, text_color="#FFFFFF")
            else:
                btn.configure(fg_color="transparent", text_color=TEXT_COLOR)

        # Forget previous active frame
        if self.active_frame_name and self.active_frame_name in self.frames:
            self.frames[self.active_frame_name].grid_forget()

        # Place new active frame
        self.frames[name].grid(row=0, column=0, sticky="nsew")
        self.active_frame_name = name

        # Trigger refresh actions on sub-views if available
        target_frame = self.frames[name]
        if hasattr(target_frame, "_load_queue_list"):
            target_frame._load_queue_list()
        elif hasattr(target_frame, "_load_history_list"):
            target_frame._load_history_list()
        elif hasattr(target_frame, "_render_charts"):
            target_frame._render_charts()
        elif hasattr(target_frame, "_load_logs_list"):
            target_frame._load_logs_list()
        elif hasattr(target_frame, "_load_settings"):
            target_frame._load_settings()

        logger.info(f"Switched UI context view to '{name}'")

    def _bind_keyboard_shortcuts(self):
        shortcuts = [
            ("<Control-Key-1>", "Dashboard"),
            ("<Control-Key-2>", "Posting Queue"),
            ("<Control-Key-3>", "History Log"),
            ("<Control-Key-4>", "Analytics"),
            ("<Control-Key-5>", "Explainer"),
            ("<Control-Key-6>", "Reply Queue"),
            ("<Control-Key-7>", "Settings"),
            ("<Control-Key-8>", "Logs")
        ]
        for keysym, target_name in shortcuts:
            self.bind(keysym, lambda e, name=target_name: self.select_frame(name))

    def on_closing(self):
        """Shutdown thread operations cleanly on exit."""
        self.queue_mgr.stop_publisher_loop()
        self.destroy()
