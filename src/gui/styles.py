import customtkinter as ctk

# CustomTkinter Appearance Settings
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")  # Override colors manually where necessary

# Color Palette - Premium Slate Glass Dark Theme
BG_COLOR = "#0D0D11"          # Ultra dark screen background
SIDEBAR_COLOR = "#12121A"     # Slightly lighter navigation sidebar
CARD_COLOR = "#171721"        # Glassmorphic card base
CARD_BORDER = "#252535"       # Subtly glowing border for cards
TEXT_COLOR = "#E2E2E9"        # Soft off-white for primary text
TEXT_MUTED = "#8E8E9F"        # Slate grey for secondary text

# Accent Colors
ACCENT_PINK = "#FF4081"       # Vibrant magenta-pink accent
ACCENT_PINK_HOVER = "#F50057" 
ACCENT_PURPLE = "#7C4DFF"     # Neon violet accent
ACCENT_PURPLE_HOVER = "#651FFF"

# Status States
COLOR_SUCCESS = "#4CAF50"
COLOR_FAILED = "#F44336"
COLOR_WARNING = "#FF9800"

# Typographies
FONT_HEADING = ("Segoe UI", 24, "bold")
FONT_SUBHEADING = ("Segoe UI", 16, "bold")
FONT_BODY = ("Segoe UI", 13)
FONT_BODY_BOLD = ("Segoe UI", 13, "bold")
FONT_SMALL = ("Segoe UI", 11)
FONT_MONO = ("Consolas", 11)

def create_glass_card(parent, **kwargs) -> ctk.CTkFrame:
    """Helper to create a frame styled as a modern glassmorphic card."""
    card = ctk.CTkFrame(
        parent,
        fg_color=CARD_COLOR,
        border_color=CARD_BORDER,
        border_width=1.5,
        corner_radius=16,
        **kwargs
    )
    return card

def create_accent_button(parent, text, command, use_purple=False, **kwargs) -> ctk.CTkButton:
    """Helper to create a button styled with theme accent colors."""
    fg = ACCENT_PURPLE if use_purple else ACCENT_PINK
    hover = ACCENT_PURPLE_HOVER if use_purple else ACCENT_PINK_HOVER
    
    height = kwargs.pop("height", 38)
    
    btn = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        fg_color=fg,
        hover_color=hover,
        text_color=TEXT_COLOR,
        font=FONT_BODY_BOLD,
        corner_radius=10,
        height=height,
        **kwargs
    )
    return btn

def create_secondary_button(parent, text, command, **kwargs) -> ctk.CTkButton:
    """Helper to create a outline-style dark-filled button."""
    height = kwargs.pop("height", 38)
    
    btn = ctk.CTkButton(
        parent,
        text=text,
        command=command,
        fg_color="#212130",
        hover_color="#2D2D3F",
        border_color=CARD_BORDER,
        border_width=1,
        text_color=TEXT_COLOR,
        font=FONT_BODY_BOLD,
        corner_radius=10,
        height=height,
        **kwargs
    )
    return btn
