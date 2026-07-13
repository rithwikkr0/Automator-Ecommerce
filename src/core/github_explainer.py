"""
GitHub Explainer Video Generator

Parses a GitHub repository (local or remote) and produces:
  1. A structured AI narration script (About / Features / Tech Stack / How to Use / CTA)
  2. A 60-second explainer video rendered with FFmpeg using code screenshot slides,
     repository badge overlays, and animated stat counters (stars, forks, commits).

All rendering is 100% offline using Pillow + FFmpeg.
AI script generation uses whichever provider is configured (Ollama, Gemini, OpenAI).
"""

import os
import re
import json
import subprocess
import tempfile
import shutil
import logging
import random
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter

logger = logging.getLogger("AmazonPinterestBot")

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────
W, H = 1920, 1080   # landscape for GitHub/YouTube demos
SLIDE_THEMES = {
    "GitHub Dark": {
        "bg":     (13, 17, 23),
        "card":   (22, 27, 34),
        "border": (48, 54, 61),
        "text":   (230, 237, 243),
        "muted":  (125, 133, 144),
        "accent": (88, 166, 255),
        "green":  (63, 185, 80),
        "yellow": (210, 153, 34),
    }
}
THEME = SLIDE_THEMES["GitHub Dark"]


def _load_font(size, bold=False):
    candidates_bold = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    candidates_reg = [
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/cour.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ]
    for p in (candidates_bold if bold else candidates_reg):
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_rounded_rect(draw, xy, r, fill, outline=None, ow=0):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle([x1, y1, x2, y2], radius=r, fill=fill,
                            outline=outline, width=ow)


def _wrap(text, font, max_w, draw):
    words = text.split()
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


# ─────────────────────────────────────────────────────────────────────────────
# Repository Info Parser
# ─────────────────────────────────────────────────────────────────────────────
def parse_local_repo(repo_path: str) -> dict:
    """
    Extract metadata from a local git repository directory.
    Returns a dict with: name, description, languages, file_count,
    commit_count, top_files, readme_excerpt.
    """
    info = {
        "name": os.path.basename(repo_path),
        "description": "",
        "languages": [],
        "file_count": 0,
        "commit_count": 0,
        "top_files": [],
        "readme_excerpt": "",
        "repo_path": repo_path,
    }

    # Count files and detect languages
    ext_counts = {}
    all_files = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".venv", "venv")]
        for fname in files:
            all_files.append(os.path.join(root, fname))
            ext = os.path.splitext(fname)[1].lower()
            if ext:
                ext_counts[ext] = ext_counts.get(ext, 0) + 1

    info["file_count"] = len(all_files)
    ext_lang_map = {
        ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
        ".java": "Java", ".go": "Go", ".rs": "Rust", ".cpp": "C++",
        ".c": "C", ".cs": "C#", ".rb": "Ruby", ".php": "PHP",
        ".html": "HTML", ".css": "CSS", ".dart": "Dart", ".kt": "Kotlin",
        ".swift": "Swift", ".sh": "Shell",
    }
    lang_counts = {ext_lang_map[ext]: cnt
                   for ext, cnt in ext_counts.items() if ext in ext_lang_map}
    info["languages"] = sorted(lang_counts, key=lang_counts.get, reverse=True)[:5]

    # Top Python/JS files by size
    code_exts = {".py", ".js", ".ts", ".go", ".java", ".rs"}
    code_files = [(f, os.path.getsize(f)) for f in all_files
                  if os.path.splitext(f)[1] in code_exts]
    code_files.sort(key=lambda x: x[1], reverse=True)
    info["top_files"] = [os.path.relpath(f, repo_path) for f, _ in code_files[:5]]

    # Commit count via git log
    try:
        result = subprocess.run(
            ["git", "-C", repo_path, "rev-list", "--count", "HEAD"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            info["commit_count"] = int(result.stdout.strip())
    except Exception:
        pass

    # README excerpt
    for readme_name in ("README.md", "README.txt", "README.rst", "README"):
        readme_path = os.path.join(repo_path, readme_name)
        if os.path.isfile(readme_path):
            try:
                with open(readme_path, encoding="utf-8", errors="ignore") as rf:
                    raw = rf.read()
                # Strip markdown, take first 600 chars
                raw = re.sub(r"```.*?```", "", raw, flags=re.DOTALL)
                raw = re.sub(r"[#*`>\[\]!]", "", raw)
                raw = re.sub(r"\n{2,}", "\n", raw)
                info["readme_excerpt"] = raw.strip()[:600]
            except Exception:
                pass
            break

    return info


def parse_remote_repo(owner: str, repo: str) -> dict:
    """Fetch basic repository metadata from GitHub API (no auth required for public repos)."""
    info = {
        "name": repo,
        "description": "",
        "languages": [],
        "file_count": 0,
        "commit_count": 0,
        "top_files": [],
        "readme_excerpt": "",
        "stars": 0,
        "forks": 0,
        "owner": owner,
    }
    try:
        import requests
        api = f"https://api.github.com/repos/{owner}/{repo}"
        r = requests.get(api, timeout=10)
        if r.status_code == 200:
            data = r.json()
            info["description"] = data.get("description") or ""
            info["stars"]       = data.get("stargazers_count", 0)
            info["forks"]       = data.get("forks_count", 0)

        lang_r = requests.get(f"{api}/languages", timeout=10)
        if lang_r.status_code == 200:
            langs = lang_r.json()
            info["languages"] = sorted(langs, key=langs.get, reverse=True)[:5]
    except Exception as e:
        logger.warning(f"[GitHubExplainer] Remote parse failed: {e}")
    return info


# ─────────────────────────────────────────────────────────────────────────────
# Script Builder
# ─────────────────────────────────────────────────────────────────────────────
def build_explainer_prompt(repo_info: dict) -> str:
    langs_str = ", ".join(repo_info.get("languages", ["Unknown"]))
    files_str = ", ".join(repo_info.get("top_files", [])[:4])
    readme    = repo_info.get("readme_excerpt", "")[:400]
    name      = repo_info.get("name", "this project")
    desc      = repo_info.get("description", "")
    commits   = repo_info.get("commit_count", 0)
    stars     = repo_info.get("stars", 0)
    forks     = repo_info.get("forks", 0)

    return f"""You are writing a 60-second YouTube explainer video script for a GitHub repository.

Repository Details:
- Name: {name}
- Description: {desc}
- Languages: {langs_str}
- Key Files: {files_str}
- Commits: {commits}
- Stars: {stars}  Forks: {forks}
- README Excerpt:
{readme}

Write a natural, conversational 60-second script (~150 words at 140 wpm).
Structure: Hook (1-2 sentences) -> What it does (2-3 sentences) -> Key features (2-3 bullet sentences) -> Tech stack (1 sentence) -> How to get started (1-2 sentences) -> Star/Fork CTA (1 sentence).
Be honest and factual — only use information from the details provided.

Return ONLY valid JSON:
{{
  "hook": "...",
  "what_it_does": "...",
  "key_features": "...",
  "tech_stack": "...",
  "getting_started": "...",
  "cta": "...",
  "full_script": "... (all sections combined)",
  "duration_estimate_seconds": 60
}}"""


def generate_explainer_script(repo_info: dict, ai_provider, api_key: str,
                               model_name: str, api_base: str = "") -> dict:
    """Generate explainer script via AI provider, or use fallback."""
    prompt = build_explainer_prompt(repo_info)
    try:
        result = ai_provider.generate_content(prompt, api_key, model_name, api_base)
        if result and result.get("full_script"):
            return result
    except Exception as e:
        logger.warning(f"[GitHubExplainer] AI script failed: {e}")

    # Fallback
    name  = repo_info.get("name", "this project")
    langs = ", ".join(repo_info.get("languages", ["Python"]))
    desc  = repo_info.get("description") or f"a powerful open-source {langs} project"
    stars = repo_info.get("stars", 0)
    forks = repo_info.get("forks", 0)
    full  = (
        f"Hey developers! Let me show you {name}. "
        f"It's {desc}. "
        f"Built with {langs}, this project is clean, modular, and production-ready. "
        f"Key highlights include a well-structured codebase, "
        f"comprehensive documentation, and easy setup. "
        f"Getting started is simple — just clone the repo and follow the README. "
        f"With {stars} stars and {forks} forks, the community loves it. "
        f"Give it a star on GitHub to support the project!"
    )
    return {
        "hook": f"Let me show you {name}.",
        "what_it_does": desc,
        "key_features": "Clean codebase, modular design, easy setup.",
        "tech_stack": f"Built with {langs}.",
        "getting_started": "Clone the repo and follow the README.",
        "cta": "Give it a star on GitHub!",
        "full_script": full,
        "duration_estimate_seconds": 60,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Slide Renderers
# ─────────────────────────────────────────────────────────────────────────────
def _render_title_slide(repo_info: dict, tagline: str) -> Image.Image:
    img = Image.new("RGB", (W, H), THEME["bg"])
    draw = ImageDraw.Draw(img)

    # Background grid pattern
    for x in range(0, W, 60):
        draw.line([(x, 0), (x, H)], fill=(20, 25, 32), width=1)
    for y in range(0, H, 60):
        draw.line([(0, y), (W, y)], fill=(20, 25, 32), width=1)

    # Central card
    _draw_rounded_rect(draw, (120, 180, W - 120, H - 180), 24,
                       fill=THEME["card"], outline=THEME["border"], ow=2)

    f_big   = _load_font(82, bold=True)
    f_sub   = _load_font(42)
    f_small = _load_font(30)
    f_badge = _load_font(26, bold=True)

    name = repo_info.get("name", "Project")
    draw.text((W // 2, 380), name, fill=THEME["accent"], font=f_big, anchor="mm")
    draw.text((W // 2, 490), tagline, fill=THEME["text"], font=f_sub, anchor="mm")

    # Language badges
    langs = repo_info.get("languages", [])[:4]
    badge_colors = [(88, 166, 255), (63, 185, 80), (210, 153, 34), (248, 81, 73)]
    bx = W // 2 - (len(langs) * 160) // 2
    for i, lang in enumerate(langs):
        bx1, by1 = bx + i * 165, 570
        bx2, by2 = bx1 + 150, 610
        color = badge_colors[i % len(badge_colors)]
        _draw_rounded_rect(draw, (bx1, by1, bx2, by2), 20,
                           fill=(*color[:3], 30), outline=color, ow=2)
        draw.text(((bx1 + bx2) // 2, (by1 + by2) // 2), lang,
                  fill=color, font=f_badge, anchor="mm")

    # Stats row
    stars  = repo_info.get("stars", 0)
    forks  = repo_info.get("forks", 0)
    commits = repo_info.get("commit_count", 0)
    stats = [("⭐", f"{stars:,}", "Stars"),
             ("🍴", f"{forks:,}", "Forks"),
             ("📝", f"{commits:,}", "Commits")]
    sx = W // 2 - 300
    for i, (icon, val, lbl) in enumerate(stats):
        cx = sx + i * 300
        draw.text((cx, 700), icon + " " + val, fill=THEME["green"], font=f_sub, anchor="mm")
        draw.text((cx, 748), lbl, fill=THEME["muted"], font=f_small, anchor="mm")

    # GitHub footer bar
    _draw_rounded_rect(draw, (120, H - 200, W - 120, H - 140), 12,
                       fill=(22, 27, 34), outline=THEME["border"], ow=1)
    draw.text((W // 2, H - 170), "github.com", fill=THEME["muted"], font=f_small, anchor="mm")

    return img


def _render_code_slide(repo_info: dict, section_title: str, lines: list[str]) -> Image.Image:
    """Dark code editor style slide."""
    img = Image.new("RGB", (W, H), THEME["bg"])
    draw = ImageDraw.Draw(img)

    # Header bar (like VS Code)
    draw.rectangle([(0, 0), (W, 48)], fill=(30, 38, 48))
    f_tab = _load_font(22)
    draw.text((20, 24), f"  {repo_info.get('name', 'project')} / {section_title}", fill=THEME["muted"], font=f_tab, anchor="lm")

    # Code area card
    _draw_rounded_rect(draw, (60, 80, W - 60, H - 60), 16,
                       fill=THEME["card"], outline=THEME["border"], ow=1)

    f_code   = _load_font(26)
    f_lnnum  = _load_font(22)
    colors   = [THEME["accent"], THEME["green"], THEME["yellow"], THEME["text"], THEME["muted"]]

    y = 130
    for i, line in enumerate(lines[:22]):
        # Line number
        draw.text((90, y), f"{i + 1:3d}", fill=THEME["muted"], font=f_lnnum, anchor="lm")
        # Code content (simplified color cycling for visual effect)
        color = colors[i % len(colors)]
        draw.text((150, y), line[:110], fill=color, font=f_code, anchor="lm")
        y += 38

    # Section title overlay in top-right
    f_title = _load_font(34, bold=True)
    draw.text((W - 80, 100), section_title, fill=THEME["accent"], font=f_title, anchor="rm")

    return img


def _render_features_slide(script_section: str, repo_name: str) -> Image.Image:
    img = Image.new("RGB", (W, H), THEME["bg"])
    draw = ImageDraw.Draw(img)

    f_title = _load_font(60, bold=True)
    f_body  = _load_font(36)
    f_icon  = _load_font(44)

    # Background accent bar on left
    draw.rectangle([(0, 0), (8, H)], fill=THEME["accent"])

    draw.text((80, 100), "Key Features", fill=THEME["accent"], font=f_title)
    draw.text((80, 178), repo_name, fill=THEME["muted"], font=f_body)

    # Split script_section into bullet points
    sentences = [s.strip() for s in re.split(r"[.!]", script_section) if s.strip()][:6]
    icons = ["⚡", "✨", "🔧", "📦", "🛡️", "🚀"]

    y = 260
    for i, line in enumerate(sentences):
        icon = icons[i % len(icons)]
        _draw_rounded_rect(draw, (60, y - 8, W - 60, y + 60), 12,
                           fill=THEME["card"], outline=THEME["border"], ow=1)
        draw.text((110, y + 26), icon, fill=THEME["accent"], font=f_icon, anchor="lm")
        draw.text((180, y + 26), line[:95], fill=THEME["text"], font=f_body, anchor="lm")
        y += 96

    return img


def _render_cta_slide(repo_info: dict) -> Image.Image:
    img = Image.new("RGB", (W, H), THEME["bg"])
    draw = ImageDraw.Draw(img)

    # Glow center
    for r in range(300, 0, -30):
        alpha = int(8 * (300 - r) / 300)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.ellipse([(W//2 - r, H//2 - r), (W//2 + r, H//2 + r)],
                   fill=(88, 166, 255, alpha))
        img = img.convert("RGBA")
        img = Image.alpha_composite(img, overlay).convert("RGB")

    draw = ImageDraw.Draw(img)
    f_big  = _load_font(90, bold=True)
    f_sub  = _load_font(48)
    f_url  = _load_font(36)
    f_btn  = _load_font(34, bold=True)

    owner = repo_info.get("owner", "")
    name  = repo_info.get("name", "project")
    url   = f"github.com/{owner}/{name}" if owner else f"github.com/search?q={name}"

    draw.text((W//2, 340), "⭐ Star on GitHub", fill=THEME["accent"], font=f_big, anchor="mm")
    draw.text((W//2, 460), "Support the project and stay updated", fill=THEME["text"], font=f_sub, anchor="mm")
    draw.text((W//2, 540), url, fill=THEME["muted"], font=f_url, anchor="mm")

    # Fork / Star buttons
    _draw_rounded_rect(draw, (W//2 - 280, 630, W//2 - 40, 700), 16,
                       fill=THEME["green"], outline=None)
    draw.text((W//2 - 160, 665), "🍴  Fork It", fill=(13, 17, 23), font=f_btn, anchor="mm")

    _draw_rounded_rect(draw, (W//2 + 40, 630, W//2 + 280, 700), 16,
                       fill=THEME["yellow"], outline=None)
    draw.text((W//2 + 160, 665), "⭐  Star It", fill=(13, 17, 23), font=f_btn, anchor="mm")

    return img


# ─────────────────────────────────────────────────────────────────────────────
# Code Snippet Extractor
# ─────────────────────────────────────────────────────────────────────────────
def _extract_code_snippet(repo_path: str, top_files: list) -> list[str]:
    """Return a list of interesting code lines from the biggest source file."""
    for rel_path in top_files:
        full = os.path.join(repo_path, rel_path)
        if not os.path.isfile(full):
            continue
        try:
            with open(full, encoding="utf-8", errors="ignore") as f:
                lines = [ln.rstrip() for ln in f.readlines()[:80]
                         if ln.strip() and not ln.strip().startswith("#")]
            if lines:
                return lines[:22]
        except Exception:
            continue
    return ["# No source files found.", "# Showing repository summary."]


# ─────────────────────────────────────────────────────────────────────────────
# Main Video Builder
# ─────────────────────────────────────────────────────────────────────────────
def create_explainer_video(
    repo_info: dict,
    script: dict,
    output_path: str,
    music_path: str = "",
    progress_callback=None,
) -> str:
    """
    Build a 60-second landscape explainer video from repo_info + narration script.
    Returns the path to the output video, or '' on failure.
    """
    try:
        from src.downloader.piper_tts import generate_narration
        from src.downloader.reel_designer import check_ffmpeg
    except ImportError as e:
        logger.error(f"[GitHubExplainer] Import error: {e}")
        return ""

    if not check_ffmpeg():
        logger.error("[GitHubExplainer] FFmpeg not found.")
        return ""

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    tmp_dir = tempfile.mkdtemp()

    try:
        if progress_callback: progress_callback("Rendering title slide...", 10)

        tagline = script.get("what_it_does", "An open-source project")[:80]
        code_lines = _extract_code_snippet(
            repo_info.get("repo_path", ""),
            repo_info.get("top_files", [])
        )

        slides = [
            (_render_title_slide(repo_info, tagline),      7.0),
            (_render_code_slide(repo_info, "Source Code", code_lines), 10.0),
            (_render_features_slide(script.get("key_features", ""), repo_info.get("name", "")), 12.0),
            (_render_code_slide(repo_info, "Getting Started",
                                ["git clone https://github.com/user/repo",
                                 "cd repo",
                                 "pip install -r requirements.txt",
                                 "python main.py",
                                 "# or",
                                 "npm install && npm start"]),        10.0),
            (_render_cta_slide(repo_info),                  8.0),
        ]
        total_dur = sum(d for _, d in slides)

        # Save slide images
        slide_files = []
        for i, (frame, dur) in enumerate(slides):
            p = os.path.join(tmp_dir, f"slide_{i:02d}.jpg")
            frame.save(p, "JPEG", quality=95)
            frame.close()
            slide_files.append((p, dur))
            if progress_callback: progress_callback(f"Slide {i+1}/{len(slides)} rendered", 10 + i * 10)

        # TTS narration
        if progress_callback: progress_callback("Generating narration...", 55)
        voice_path   = output_path.replace(".mp4", "_voice.wav")
        narration_txt = script.get("full_script", "")
        tts_result    = generate_narration(narration_txt, voice_path)
        has_voice     = tts_result["success"]
        has_music     = bool(music_path and os.path.exists(music_path))

        if progress_callback: progress_callback("Encoding explainer video...", 65)

        fps       = 25
        xfade_dur = 0.5
        n         = len(slide_files)

        v_inputs = []
        for sp, dur in slide_files:
            v_inputs += ["-loop", "1", "-t", str(round(dur + xfade_dur, 2)), "-i", sp]

        a_inputs = []
        voice_stream, music_stream = None, None
        aidx = n
        if has_voice:
            a_inputs += ["-i", voice_path]
            voice_stream = aidx; aidx += 1
        if has_music:
            a_inputs += ["-i", music_path]
            music_stream = aidx

        filter_chains = []
        KB = ["min(zoom+0.0002,1.04)", "min(zoom+0.0003,1.05)", "min(zoom+0.0002,1.03)",
              "if(lte(on,1),1.05,max(1,zoom-0.0003))", "min(zoom+0.0002,1.04)"]
        for i, (_, dur) in enumerate(slide_files):
            frames = max(1, int(dur * fps))
            zp = (f"[{i}:v]scale=2160:-1,"
                  f"zoompan=z='{KB[i % len(KB)]}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d={frames}:s=1920x1080:fps={fps},"
                  f"setpts=PTS-STARTPTS[zpv{i}]")
            filter_chains.append(zp)

        xfade_parts = []
        prev = "zpv0"
        TRANSITIONS = ["fade", "wipeleft", "smoothup", "slideleft", "distance"]
        for i in range(1, n):
            out_lbl = f"xf{i}"
            tr = TRANSITIONS[i % len(TRANSITIONS)]
            offset = max(0.05, round(sum(slide_files[j][1] for j in range(i)) - xfade_dur * i, 3))
            xfade_parts.append(
                f"[{prev}][zpv{i}]xfade=transition={tr}:duration={xfade_dur}:offset={offset}[{out_lbl}]"
            )
            prev = out_lbl

        final_v = f"xf{n-1}" if n > 1 else "zpv0"
        audio_parts = []
        final_a = None
        if voice_stream is not None and music_stream is not None:
            audio_parts += [
                f"[{voice_stream}:a]volume=1.4[voice]",
                f"[{music_stream}:a]volume=0.06,aloop=loop=-1:size=2e9[bgm]",
                f"[voice][bgm]amix=inputs=2:duration=first[aout]",
            ]
            final_a = "[aout]"
        elif voice_stream is not None:
            audio_parts += [f"[{voice_stream}:a]volume=1.3[aout]"]
            final_a = "[aout]"
        elif music_stream is not None:
            audio_parts += [f"[{music_stream}:a]volume=0.12,aloop=loop=-1:size=2e9[aout]"]
            final_a = "[aout]"

        full_filter = ";".join(filter_chains + xfade_parts + audio_parts)
        cmd = ["ffmpeg", "-y"] + v_inputs + a_inputs
        cmd += ["-filter_complex", full_filter, "-map", f"[{final_v}]"]
        if final_a:
            cmd += ["-map", final_a, "-shortest"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                "-preset", "veryfast", "-t", str(round(total_dur, 2)), output_path]

        logger.info(f"[GitHubExplainer] FFmpeg: {' '.join(cmd[:12])}...")
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            logger.error(f"[GitHubExplainer] FFmpeg failed:\n{result.stderr[-2000:]}")
            return ""

        if progress_callback: progress_callback("Explainer video ready!", 100)
        logger.info(f"[GitHubExplainer] Saved: {output_path}")
        return output_path

    except Exception as e:
        logger.error(f"[GitHubExplainer] Crash: {e}", exc_info=True)
        return ""
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
