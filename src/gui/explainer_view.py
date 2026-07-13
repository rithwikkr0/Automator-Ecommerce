"""
GitHub Explainer View — AI Content Studio panel

Lets the user:
  1. Enter a local repo path OR a GitHub owner/repo string
  2. Click "Analyse Repo" to extract metadata
  3. Generate an AI narration script (displayed for review/edit)
  4. Render a 60-second landscape explainer video
  5. Open the output video in the default media player
"""

import os
import threading
import logging
import customtkinter as ctk
from tkinter import filedialog

from src.gui.styles import (
    BG_COLOR, CARD_COLOR, CARD_BORDER, TEXT_COLOR, TEXT_MUTED,
    ACCENT_PINK, ACCENT_PURPLE, COLOR_SUCCESS, COLOR_FAILED, COLOR_WARNING,
    FONT_HEADING, FONT_SUBHEADING, FONT_BODY, FONT_BODY_BOLD, FONT_SMALL, FONT_MONO,
    create_glass_card, create_accent_button, create_secondary_button,
)

logger = logging.getLogger("AmazonPinterestBot")


class ExplainerView(ctk.CTkFrame):
    """GitHub Explainer Video generator view."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.db  = app.queue_mgr.db

        self._repo_info   = {}
        self._script_data = {}
        self._is_busy     = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_body()

    # ─────────────────────────────────────────────────────────────────────────
    # Layout
    # ─────────────────────────────────────────────────────────────────────────
    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=28, pady=(22, 0))
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="🎬  GitHub Explainer Studio",
                     font=FONT_HEADING, text_color=TEXT_COLOR).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(hdr, text="Generate a 60-second AI-narrated video from any GitHub repository",
                     font=FONT_SMALL, text_color=TEXT_MUTED).grid(row=1, column=0, sticky="w")

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=28, pady=18)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self._build_left_panel(body)
        self._build_right_panel(body)

    def _build_left_panel(self, parent):
        """Input + controls + progress"""
        left = create_glass_card(parent)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left, text="Repository Source", font=FONT_SUBHEADING,
                     text_color=ACCENT_PINK).pack(anchor="w", padx=20, pady=(18, 4))

        # ── Source type toggle
        self._source_var = ctk.StringVar(value="local")
        toggle_frame = ctk.CTkFrame(left, fg_color="transparent")
        toggle_frame.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkRadioButton(toggle_frame, text="Local Folder",
                           variable=self._source_var, value="local",
                           command=self._on_source_toggle,
                           text_color=TEXT_COLOR, font=FONT_BODY).pack(side="left", padx=(0, 20))
        ctk.CTkRadioButton(toggle_frame, text="GitHub URL / owner/repo",
                           variable=self._source_var, value="remote",
                           command=self._on_source_toggle,
                           text_color=TEXT_COLOR, font=FONT_BODY).pack(side="left")

        # ── Local path row
        self._local_frame = ctk.CTkFrame(left, fg_color="transparent")
        self._local_frame.pack(fill="x", padx=20, pady=4)
        self._local_entry = ctk.CTkEntry(
            self._local_frame, placeholder_text="Path to local repo folder…",
            height=38, font=FONT_BODY, text_color=TEXT_COLOR,
            fg_color="#1B1B2A", border_color=CARD_BORDER)
        self._local_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(self._local_frame, text="Browse", width=80, height=38,
                      fg_color=ACCENT_PURPLE, hover_color="#651FFF",
                      font=FONT_BODY_BOLD, command=self._browse_folder).pack(side="left")

        # ── Remote row (hidden initially)
        self._remote_frame = ctk.CTkFrame(left, fg_color="transparent")
        self._remote_entry = ctk.CTkEntry(
            self._remote_frame,
            placeholder_text="owner/repo  or  https://github.com/owner/repo",
            height=38, font=FONT_BODY, text_color=TEXT_COLOR,
            fg_color="#1B1B2A", border_color=CARD_BORDER)
        self._remote_entry.pack(fill="x")

        # ── Output path
        ctk.CTkLabel(left, text="Output Video Path", font=FONT_BODY_BOLD,
                     text_color=TEXT_MUTED).pack(anchor="w", padx=20, pady=(14, 2))
        out_row = ctk.CTkFrame(left, fg_color="transparent")
        out_row.pack(fill="x", padx=20, pady=4)
        self._output_entry = ctk.CTkEntry(
            out_row, placeholder_text="downloads/explainers/output.mp4",
            height=38, font=FONT_BODY, text_color=TEXT_COLOR,
            fg_color="#1B1B2A", border_color=CARD_BORDER)
        self._output_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(out_row, text="Save As", width=80, height=38,
                      fg_color="#212130", hover_color="#2D2D3F",
                      border_color=CARD_BORDER, border_width=1,
                      font=FONT_BODY_BOLD, command=self._browse_save_path).pack(side="left")

        # ── Music path (optional)
        ctk.CTkLabel(left, text="Background Music (optional .mp3/.wav)",
                     font=FONT_BODY_BOLD, text_color=TEXT_MUTED).pack(anchor="w", padx=20, pady=(14, 2))
        music_row = ctk.CTkFrame(left, fg_color="transparent")
        music_row.pack(fill="x", padx=20, pady=4)
        self._music_entry = ctk.CTkEntry(
            music_row, placeholder_text="Leave blank for voice-only",
            height=38, font=FONT_BODY, text_color=TEXT_COLOR,
            fg_color="#1B1B2A", border_color=CARD_BORDER)
        self._music_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(music_row, text="Browse", width=80, height=38,
                      fg_color="#212130", hover_color="#2D2D3F",
                      border_color=CARD_BORDER, border_width=1,
                      font=FONT_BODY_BOLD, command=self._browse_music).pack(side="left")

        ctk.CTkFrame(left, height=1, fg_color=CARD_BORDER).pack(fill="x", padx=20, pady=14)

        # ── Action buttons
        btn_row = ctk.CTkFrame(left, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=4)

        self._analyse_btn = create_accent_button(
            btn_row, "🔍  Analyse Repo", self._analyse_repo, use_purple=True)
        self._analyse_btn.pack(side="left", padx=(0, 8))

        self._generate_btn = create_accent_button(
            btn_row, "🎬  Generate Video", self._generate_video)
        self._generate_btn.configure(state="disabled")
        self._generate_btn.pack(side="left")

        self._open_btn = create_secondary_button(
            btn_row, "📂  Open Video", self._open_video)
        self._open_btn.configure(state="disabled")
        self._open_btn.pack(side="left", padx=(8, 0))

        # ── Progress bar + status
        self._status_lbl = ctk.CTkLabel(left, text="", font=FONT_SMALL,
                                        text_color=TEXT_MUTED)
        self._status_lbl.pack(anchor="w", padx=20, pady=(8, 2))

        self._progress = ctk.CTkProgressBar(left, height=6,
                                             fg_color=CARD_BORDER,
                                             progress_color=ACCENT_PINK)
        self._progress.pack(fill="x", padx=20, pady=(0, 14))
        self._progress.set(0)

        # ── Repo info card
        ctk.CTkLabel(left, text="Repository Info", font=FONT_SUBHEADING,
                     text_color=ACCENT_PINK).pack(anchor="w", padx=20, pady=(4, 4))
        self._info_box = ctk.CTkTextbox(
            left, height=120, font=FONT_MONO,
            fg_color="#111118", text_color=TEXT_MUTED,
            border_color=CARD_BORDER, border_width=1, state="disabled")
        self._info_box.pack(fill="x", padx=20, pady=(0, 18))

    def _build_right_panel(self, parent):
        """Script preview + edit"""
        right = create_glass_card(parent)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        hdr2 = ctk.CTkFrame(right, fg_color="transparent")
        hdr2.pack(fill="x", padx=20, pady=(18, 4))
        ctk.CTkLabel(hdr2, text="AI Narration Script",
                     font=FONT_SUBHEADING, text_color=ACCENT_PINK).pack(side="left")
        self._regen_btn = ctk.CTkButton(
            hdr2, text="↻ Regenerate", width=110, height=30,
            fg_color="#212130", hover_color="#2D2D3F",
            border_color=CARD_BORDER, border_width=1,
            font=FONT_SMALL, command=self._regen_script)
        self._regen_btn.configure(state="disabled")
        self._regen_btn.pack(side="right")

        ctk.CTkLabel(right,
                     text="Review and edit the narration before generating the video.",
                     font=FONT_SMALL, text_color=TEXT_MUTED).pack(anchor="w", padx=20, pady=(0, 8))

        self._script_box = ctk.CTkTextbox(
            right, font=FONT_BODY,
            fg_color="#111118", text_color=TEXT_COLOR,
            border_color=CARD_BORDER, border_width=1)
        self._script_box.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self._script_box.insert("end",
            "Click '🔍 Analyse Repo' to extract repository metadata,\n"
            "then the AI will generate a narration script here for review.\n\n"
            "You can edit the script before generating the final video.")
        self._script_box.configure(state="disabled")

        ctk.CTkLabel(right, text="💡 Tip: Edit the script freely before rendering.",
                     font=FONT_SMALL, text_color=TEXT_MUTED).pack(anchor="w", padx=20, pady=(0, 18))

    # ─────────────────────────────────────────────────────────────────────────
    # UI helpers
    # ─────────────────────────────────────────────────────────────────────────
    def _on_source_toggle(self):
        if self._source_var.get() == "local":
            self._remote_frame.pack_forget()
            self._local_frame.pack(fill="x", padx=20, pady=4,
                                   before=self._local_frame.master.children.get(
                                       list(self._local_frame.master.children.keys())[3]))
        else:
            self._local_frame.pack_forget()
            self._remote_frame.pack(fill="x", padx=20, pady=4)

    def _browse_folder(self):
        path = filedialog.askdirectory(title="Select Repository Folder")
        if path:
            self._local_entry.delete(0, "end")
            self._local_entry.insert(0, path)
            # Set default output
            if not self._output_entry.get():
                default_out = os.path.join("downloads", "explainers",
                                           os.path.basename(path) + "_explainer.mp4")
                self._output_entry.insert(0, default_out)

    def _browse_save_path(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4")],
            title="Save Explainer Video As")
        if path:
            self._output_entry.delete(0, "end")
            self._output_entry.insert(0, path)

    def _browse_music(self):
        path = filedialog.askopenfilename(
            filetypes=[("Audio", "*.mp3 *.wav *.aac *.ogg")],
            title="Select Background Music")
        if path:
            self._music_entry.delete(0, "end")
            self._music_entry.insert(0, path)

    def _set_status(self, msg: str, color: str = None):
        self._status_lbl.configure(text=msg,
                                   text_color=color or TEXT_MUTED)

    def _set_progress(self, pct: float):
        self._progress.set(max(0.0, min(1.0, pct / 100)))

    def _set_script_text(self, text: str):
        self._script_box.configure(state="normal")
        self._script_box.delete("1.0", "end")
        self._script_box.insert("end", text)

    def _get_script_text(self) -> str:
        return self._script_box.get("1.0", "end").strip()

    def _set_info_text(self, text: str):
        self._info_box.configure(state="normal")
        self._info_box.delete("1.0", "end")
        self._info_box.insert("end", text)
        self._info_box.configure(state="disabled")

    # ─────────────────────────────────────────────────────────────────────────
    # Actions
    # ─────────────────────────────────────────────────────────────────────────
    def _analyse_repo(self):
        if self._is_busy:
            return
        self._is_busy = True
        self._analyse_btn.configure(state="disabled")
        self._generate_btn.configure(state="disabled")
        self._set_status("Analysing repository…", TEXT_MUTED)
        self._set_progress(10)
        threading.Thread(target=self._analyse_worker, daemon=True).start()

    def _analyse_worker(self):
        try:
            from src.core.github_explainer import (
                parse_local_repo, parse_remote_repo,
                generate_explainer_script
            )
            from src.plugins.ai.providers import GeminiProvider, OpenAIProvider, OllamaProvider

            if self._source_var.get() == "local":
                path = self._local_entry.get().strip()
                if not path or not os.path.isdir(path):
                    self.after(0, self._set_status, "❌ Invalid folder path", COLOR_FAILED)
                    return
                self._repo_info = parse_local_repo(path)
            else:
                raw = self._remote_entry.get().strip()
                raw = raw.replace("https://github.com/", "").strip("/")
                parts = raw.split("/")
                if len(parts) < 2:
                    self.after(0, self._set_status, "❌ Enter as owner/repo", COLOR_FAILED)
                    return
                self._repo_info = parse_remote_repo(parts[0], parts[1])

            self.after(0, self._set_progress, 40)
            self.after(0, self._set_status, "Generating AI script…", TEXT_MUTED)

            # Info summary
            ri = self._repo_info
            info_text = (
                f"Name:      {ri.get('name','')}\n"
                f"Languages: {', '.join(ri.get('languages', []))}\n"
                f"Files:     {ri.get('file_count', 0)}\n"
                f"Commits:   {ri.get('commit_count', 0)}\n"
                f"Stars:     {ri.get('stars', 0)}  Forks: {ri.get('forks', 0)}\n"
                f"Key Files: {', '.join(ri.get('top_files', [])[:3])}"
            )
            self.after(0, self._set_info_text, info_text)

            # AI Script
            profile  = self.db.get_active_profile()
            provider_name = self.db.get_setting(profile, "ai_provider", "Gemini")
            api_key   = self.db.get_setting(profile, provider_name.lower() + "_api_key", "")
            model     = self.db.get_setting(profile, "ai_model", "gemini-2.5-flash")
            api_base  = self.db.get_setting(profile, "openai_api_base", "")

            provider = None
            if provider_name == "Gemini":   provider = GeminiProvider()
            elif provider_name == "OpenAI": provider = OpenAIProvider()
            elif provider_name == "Ollama": provider = OllamaProvider()

            if provider and api_key:
                self._script_data = generate_explainer_script(
                    self._repo_info, provider, api_key, model, api_base)
            else:
                from src.core.github_explainer import generate_explainer_script
                self._script_data = generate_explainer_script(
                    self._repo_info, None, "", "", "")

            script_preview = self._script_data.get("full_script", "No script generated.")
            self.after(0, self._set_script_text, script_preview)
            self.after(0, self._set_progress, 80)
            self.after(0, self._set_status, "✅ Ready — review script and click Generate Video", COLOR_SUCCESS)
            self.after(0, self._generate_btn.configure, {"state": "normal"})
            self.after(0, self._regen_btn.configure, {"state": "normal"})

        except Exception as e:
            logger.error(f"[ExplainerView] Analyse error: {e}", exc_info=True)
            self.after(0, self._set_status, f"❌ Error: {e}", COLOR_FAILED)
        finally:
            self._is_busy = False
            self.after(0, self._analyse_btn.configure, {"state": "normal"})

    def _regen_script(self):
        if not self._repo_info:
            return
        threading.Thread(target=self._analyse_worker, daemon=True).start()

    def _generate_video(self):
        if self._is_busy:
            return

        output_path = self._output_entry.get().strip()
        if not output_path:
            self._set_status("❌ Set an output video path first.", COLOR_FAILED)
            return

        # Pull the (possibly user-edited) script text back
        edited = self._get_script_text()
        if edited:
            self._script_data["full_script"] = edited

        self._is_busy = True
        self._generate_btn.configure(state="disabled")
        self._open_btn.configure(state="disabled")
        self._set_status("Rendering explainer video…", TEXT_MUTED)
        self._set_progress(0)
        threading.Thread(target=self._generate_worker,
                         args=(output_path,), daemon=True).start()

    def _generate_worker(self, output_path):
        try:
            from src.core.github_explainer import create_explainer_video

            music_path = self._music_entry.get().strip()

            def progress_cb(msg, pct):
                self.after(0, self._set_status, msg)
                self.after(0, self._set_progress, pct)

            result = create_explainer_video(
                self._repo_info,
                self._script_data,
                output_path,
                music_path=music_path,
                progress_callback=progress_cb,
            )

            if result and os.path.isfile(result):
                size_mb = os.path.getsize(result) / 1024 / 1024
                self.after(0, self._set_status,
                           f"✅ Video saved ({size_mb:.1f} MB): {result}", COLOR_SUCCESS)
                self.after(0, self._set_progress, 100)
                self.after(0, self._open_btn.configure, {"state": "normal"})
                self._last_video_path = result
            else:
                self.after(0, self._set_status, "❌ Video generation failed. Check logs.", COLOR_FAILED)

        except Exception as e:
            logger.error(f"[ExplainerView] Generate error: {e}", exc_info=True)
            self.after(0, self._set_status, f"❌ Error: {e}", COLOR_FAILED)
        finally:
            self._is_busy = False
            self.after(0, self._generate_btn.configure, {"state": "normal"})

    def _open_video(self):
        path = getattr(self, "_last_video_path", "") or self._output_entry.get().strip()
        if path and os.path.isfile(path):
            import subprocess
            subprocess.Popen(["explorer" if os.name == "nt" else "xdg-open", path])
        else:
            self._set_status("❌ Video file not found.", COLOR_FAILED)
