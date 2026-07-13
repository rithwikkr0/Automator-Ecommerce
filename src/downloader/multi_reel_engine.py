"""
Multi-Duration Reel Engine — AI Content Studio

Generates 3 distinct product reels for each processed item:
  • reel15.mp4  — 15-second short hook
  • reel30.mp4  — 30-second standard reel (existing format)
  • reel60.mp4  — 60-second long-form deep-dive

Each reel has:
  ✔ Unique slide structure tuned to its duration
  ✔ AI-generated narration script via script_generator
  ✔ Local TTS voice (Piper → gTTS → pyttsx3 fallback)
  ✔ Ken Burns zoom/pan effects per slide
  ✔ xfade transitions (fade / wipeleft / slideleft randomly)
  ✔ Background music mix
  ✔ Animated price, discount, and feature overlays
  ✔ No consecutive duplicate images
"""

import os
import json
import random
import logging
import shutil
import subprocess
import tempfile
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from src.downloader.reel_designer import (
    TEMPLATE_THEMES,
    CTA_VARIATIONS,
    FEATURE_ICONS,
    W, H,
    check_ffmpeg,
    load_font,
    wrap_text,
    draw_rounded_rect,
    render_intro_slide,
    render_feature_slide,
    render_price_slide,
    render_cta_slide,
)
from src.downloader.piper_tts import generate_narration, estimate_script_duration
from src.plugins.ai.script_generator import generate_narration_script, _fallback_script

logger = logging.getLogger("AmazonPinterestBot")

# ─────────────────────────────────────────────────────────────────────────────
# Ken Burns transition profiles
# ─────────────────────────────────────────────────────────────────────────────
KB_PRESETS = [
    # (zoom_expr, x_expr, y_expr)  — all FFmpeg zoompan expressions
    (
        "min(zoom+0.0003,1.06)",
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    ),  # subtle center zoom
    (
        "min(zoom+0.0005,1.08)",
        "trunc(iw/2-(iw/zoom/2)+iw*0.03*on/nb_frames)",
        "ih/2-(ih/zoom/2)",
    ),  # pan right
    (
        "min(zoom+0.0005,1.08)",
        "trunc(iw/2-(iw/zoom/2)-iw*0.03*on/nb_frames)",
        "ih/2-(ih/zoom/2)",
    ),  # pan left
    (
        "if(lte(on,1),1.08,max(1,zoom-0.0004))",
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    ),  # slow zoom-out
    (
        "min(zoom+0.0004,1.07)",
        "iw/2-(iw/zoom/2)",
        "trunc(ih/2-(ih/zoom/2)+ih*0.02*on/nb_frames)",
    ),  # tilt down
]

XFADE_TRANSITIONS = ["fade", "wipeleft", "slideleft", "smoothup", "distance"]


# ─────────────────────────────────────────────────────────────────────────────
# Slide structure templates for each duration
# ─────────────────────────────────────────────────────────────────────────────
def _slide_plan_15(prod_imgs) -> list:
    """3-slide compact hook: Intro → Price badge → CTA."""
    n = len(prod_imgs)
    def img(i): return prod_imgs[i % n]
    return [
        ("intro",   img(0), 5.0),
        ("price",   img(1 % n), 5.5),
        ("cta",     None,   4.5),
    ]


def _slide_plan_30(prod_imgs) -> list:
    """5-slide standard reel (mirrors existing pipeline, extended with extra feature slide if 5+ images)."""
    n = len(prod_imgs)
    def img(i): return prod_imgs[i % n]
    if n >= 4:
        return [
            ("intro",    img(0), 4.0),
            ("feature1", img(1), 5.0),
            ("feature2", img(2), 5.0),
            ("price",    img(3), 5.5),
            ("cta",      None,   3.5),
        ]
    elif n == 3:
        return [
            ("intro",    img(0), 5.0),
            ("feature1", img(1), 7.0),
            ("price",    img(2), 8.0),
            ("cta",      None,   4.0),
        ]
    else:
        return [
            ("intro",   img(0), 10.0),
            ("price",   img(1 % n), 10.0),
            ("cta",     None,   5.0),
        ]


def _slide_plan_60(prod_imgs) -> list:
    """7–9 slide deep-dive: Intro → multiple features → comparison → price → social proof → CTA."""
    n = len(prod_imgs)
    def img(i): return prod_imgs[i % n]

    # Shuffle images for variety (no consecutive duplicates)
    indices = list(range(n)) * 3
    random.shuffle(indices)
    dedup = []
    for idx in indices:
        if not dedup or dedup[-1] != idx:
            dedup.append(idx)

    def shuffled_img(pos):
        if pos < len(dedup):
            return prod_imgs[dedup[pos]]
        return prod_imgs[pos % n]

    return [
        ("intro",    shuffled_img(0),  5.0),
        ("feature1", shuffled_img(1),  7.0),
        ("feature2", shuffled_img(2),  7.0),
        ("feature3", shuffled_img(3),  7.0),
        ("feature4", shuffled_img(4),  7.0),
        ("price",    shuffled_img(5),  8.0),
        ("social",   shuffled_img(6),  7.0),
        ("cta",      None,             6.0),
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Social proof slide renderer
# ─────────────────────────────────────────────────────────────────────────────
def render_social_proof_slide(src_img, rating: float, review_count: int, theme: dict) -> Image.Image:
    """Renders a star rating + review count social proof slide."""
    canvas = Image.new("RGB", (W, H), theme["bg"])
    if src_img:
        bg = src_img.copy().convert("RGB").resize((W, H))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=22))
        canvas.paste(bg, (0, 0))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 160))
        canvas.paste(overlay, (0, 0), overlay)

    draw = ImageDraw.Draw(canvas)
    font_title = load_font(58, bold=True)
    font_stars = load_font(90)
    font_body  = load_font(46)

    # Stars
    filled = int(rating)
    half   = 1 if (rating - filled) >= 0.5 else 0
    stars  = "★" * filled + ("½" if half else "") + "☆" * (5 - filled - half)

    draw.text((W//2, 680), "Customers Love It!", fill=theme["text"], font=font_title, anchor="mm")
    draw.text((W//2, 820), stars, fill=theme["accent"], font=font_stars, anchor="mm")
    draw.text((W//2, 940), f"{rating:.1f} / 5.0 Stars", fill=theme["text"], font=font_body, anchor="mm")

    if review_count > 0:
        draw.text((W//2, 1010), f"{review_count:,} verified ratings", fill=theme["tag"], font=font_body, anchor="mm")

    return canvas


# ─────────────────────────────────────────────────────────────────────────────
# Core reel builder
# ─────────────────────────────────────────────────────────────────────────────
def _build_reel(
    img_paths: list,
    title: str,
    brand: str,
    price: float,
    rating: float,
    discount: float,
    category: str,
    marketplace: str,
    badge_style: str,
    music_path: str,
    save_path: str,
    features: list,
    duration: int,
    narration_text: str,
    progress_callback=None,
    review_count: int = 0,
) -> str:
    """
    Internal reel builder.

    duration: 15, 30, or 60 seconds.
    narration_text: pre-generated script (from AI or fallback).
    """
    if not check_ffmpeg():
        logger.error("FFmpeg not found — cannot generate reel.")
        return ""

    valid_paths = [p for p in (img_paths or []) if p and os.path.exists(p)]
    if not valid_paths:
        logger.warning("No valid images for reel — skipping.")
        return ""

    # Load images (up to 10)
    prod_imgs = []
    for p in valid_paths[:10]:
        try:
            prod_imgs.append(Image.open(p).convert("RGB"))
        except Exception as e:
            logger.warning(f"Could not open image {p}: {e}")

    if not prod_imgs:
        logger.error("All images failed to open — skipping reel.")
        return ""

    theme_name = random.choice(list(TEMPLATE_THEMES.keys()))
    theme = TEMPLATE_THEMES[theme_name]
    logger.info(f"[Reel{duration}s] theme={theme_name}  images={len(prod_imgs)}")

    product_folder = os.path.dirname(save_path)
    os.makedirs(product_folder, exist_ok=True)

    # ── Voice narration via piper_tts module ────────────────────────────────
    if progress_callback: progress_callback(f"Generating Voice ({duration}s)...", 5)

    voice_path  = os.path.join(product_folder, f"voice_{duration}s.wav")
    tts_result  = generate_narration(narration_text, voice_path)
    has_voice   = tts_result["success"]
    if has_voice:
        logger.info(f"[Reel{duration}s] TTS OK via {tts_result['engine']} ({tts_result['duration']:.1f}s)")

    has_music = bool(music_path and os.path.exists(music_path))
    tmp_dir   = tempfile.mkdtemp()

    try:
        # ── Build slide plan ─────────────────────────────────────────────────
        if duration == 15:
            slides_data = _slide_plan_15(prod_imgs)
        elif duration == 60:
            slides_data = _slide_plan_60(prod_imgs)
        else:
            slides_data = _slide_plan_30(prod_imgs)

        total_dur = sum(d for _, _, d in slides_data)

        feat_list_full = list(features or [])
        defaults = ["Premium Quality", "Top Rated", "Best Seller", "Fast Delivery",
                    "Trusted Brand", "Great Value", "Durable Build", "Customer Favourite",
                    "Industry Leading", "Award Winning"]
        while len(feat_list_full) < 10:
            feat_list_full.append(defaults[len(feat_list_full) % len(defaults)])

        taglines = [
            "Ultimate Quality. Unmatched Value.",
            "Premium at Its Best.",
            "Engineered for Excellence.",
            "Your Lifestyle. Upgraded.",
            "Built to Perform. Designed to Impress.",
            "The Future of Quality.",
        ]
        tagline = random.choice(taglines)
        kb_idx  = 0

        # ── Render slides ────────────────────────────────────────────────────
        if progress_callback: progress_callback(f"Rendering Slides ({duration}s)...", 20)

        for i, (slide_type, src_img, dur) in enumerate(slides_data):
            try:
                if slide_type == "intro":
                    frame = render_intro_slide(src_img, title, brand, tagline, theme,
                                               price, discount, marketplace, badge_style)
                elif slide_type.startswith("feature"):
                    fidx = int(slide_type[-1]) - 1 if slide_type[-1].isdigit() else 0
                    titles_map = {
                        0: "Premium Design",
                        1: "Powerful Features",
                        2: "Built to Last",
                        3: "Smart Innovation",
                    }
                    frame = render_feature_slide(
                        src_img,
                        titles_map.get(fidx, f"Key Highlights"),
                        feat_list_full[fidx * 2: fidx * 2 + 2],
                        theme, i
                    )
                elif slide_type == "price":
                    frame = render_price_slide(src_img, title, price, discount, rating,
                                               marketplace, badge_style, theme)
                elif slide_type == "social":
                    frame = render_social_proof_slide(src_img, rating, review_count, theme)
                elif slide_type == "cta":
                    frame = render_cta_slide(title, theme)
                else:
                    frame = Image.new("RGB", (W, H), theme["bg"])
            except Exception as e:
                logger.warning(f"[Reel{duration}s] Slide {slide_type} render failed: {e} — blank")
                frame = Image.new("RGB", (W, H), theme["bg"])

            out_path = os.path.join(tmp_dir, f"slide_{i:02d}.jpg")
            frame.save(out_path, "JPEG", quality=95)
            frame.close()
            slides_data[i] = (slide_type, src_img, dur)

        slide_files = [
            (os.path.join(tmp_dir, f"slide_{i:02d}.jpg"), dur)
            for i, (_, _, dur) in enumerate(slides_data)
        ]

        # ── FFmpeg filter graph ───────────────────────────────────────────────
        if progress_callback: progress_callback(f"Encoding Video ({duration}s)...", 60)

        fps       = 25
        xfade_dur = 0.40
        n         = len(slide_files)

        v_inputs = []
        for slide_path, dur in slide_files:
            v_inputs += ["-loop", "1", "-t", str(round(dur + xfade_dur, 2)), "-i", slide_path]

        a_inputs         = []
        voice_stream     = None
        music_stream     = None
        audio_input_idx  = n

        if has_voice:
            a_inputs += ["-i", voice_path]
            voice_stream = audio_input_idx
            audio_input_idx += 1

        if has_music:
            a_inputs += ["-i", music_path]
            music_stream = audio_input_idx

        # Per-slide Ken Burns zoompan
        filter_chains = []
        for i, (_, dur) in enumerate(slide_files):
            frames  = max(1, int(dur * fps))
            kb      = KB_PRESETS[i % len(KB_PRESETS)]
            zp = (
                f"[{i}:v]scale=1440:-1,"
                f"zoompan=z='{kb[0]}'"
                f":x='{kb[1]}':y='{kb[2]}'"
                f":d={frames}:s=1080x1920:fps={fps},"
                f"setpts=PTS-STARTPTS[zpv{i}]"
            )
            filter_chains.append(zp)

        # Crossfade chain (unique transition per cut)
        xfade_parts = []
        prev_label  = "zpv0"
        for i in range(1, n):
            out_label  = f"xf{i}"
            transition = XFADE_TRANSITIONS[i % len(XFADE_TRANSITIONS)]
            offset     = round(sum(slide_files[j][1] for j in range(i)) - xfade_dur * i, 3)
            offset     = max(0.05, offset)
            xfade_parts.append(
                f"[{prev_label}][zpv{i}]xfade=transition={transition}:"
                f"duration={xfade_dur}:offset={offset}[{out_label}]"
            )
            prev_label = out_label

        final_video_label = f"xf{n-1}" if n > 1 else "zpv0"

        # Audio filter chain
        audio_filter_parts = []
        final_audio_label  = None

        if voice_stream is not None and music_stream is not None:
            audio_filter_parts += [
                f"[{voice_stream}:a]volume=1.4[voice]",
                f"[{music_stream}:a]volume=0.07,aloop=loop=-1:size=2e9[bgm]",
                f"[voice][bgm]amix=inputs=2:duration=first[aout]",
            ]
            final_audio_label = "[aout]"
        elif voice_stream is not None:
            audio_filter_parts += [f"[{voice_stream}:a]volume=1.3[aout]"]
            final_audio_label  = "[aout]"
        elif music_stream is not None:
            audio_filter_parts += [f"[{music_stream}:a]volume=0.15,aloop=loop=-1:size=2e9[aout]"]
            final_audio_label  = "[aout]"

        all_filters  = filter_chains + xfade_parts + audio_filter_parts
        full_filter  = ";".join(all_filters)

        ffmpeg_cmd = ["ffmpeg", "-y"]
        ffmpeg_cmd += v_inputs
        ffmpeg_cmd += a_inputs
        ffmpeg_cmd += ["-filter_complex", full_filter]
        ffmpeg_cmd += ["-map", f"[{final_video_label}]"]
        if final_audio_label:
            ffmpeg_cmd += ["-map", final_audio_label, "-shortest"]
        ffmpeg_cmd += [
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-crf", "22",
            "-preset", "veryfast",
            "-t", str(round(total_dur, 2)),
            save_path,
        ]

        logger.info(f"[Reel{duration}s] FFmpeg: {' '.join(ffmpeg_cmd[:14])}...")
        result = subprocess.run(ffmpeg_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        if result.returncode != 0:
            logger.error(f"[Reel{duration}s] FFmpeg failed:\n{result.stderr[-3000:]}")
            return ""

        if progress_callback: progress_callback(f"Reel {duration}s Ready ✅", 100)
        logger.info(f"[Reel{duration}s] Saved: {save_path}")
        return save_path

    except Exception as e:
        logger.error(f"[Reel{duration}s] Crash: {e}", exc_info=True)
        return ""
    finally:
        for im in prod_imgs:
            try: im.close()
            except: pass
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────
def create_all_reels(
    img_paths: list,
    product: dict,
    music_path: str,
    output_folder: str,
    ai_provider=None,
    api_key: str = "",
    model_name: str = "",
    api_base: str = "",
    badge_style: str = "Rounded",
    marketplace: str = "amazon.in",
    progress_callback=None,
) -> dict:
    """
    Generate reel15.mp4, reel30.mp4, reel60.mp4 for a product.

    Returns:
        {
            "reel15": "/path/to/reel15.mp4",
            "reel30": "/path/to/reel30.mp4",
            "reel60": "/path/to/reel60.mp4",
            "scripts": { "15": {...}, "30": {...}, "60": {...} }
        }
    """
    title    = product.get("title", "Product")[:100]
    brand    = product.get("brand", "")
    price    = float(product.get("price", 0) or 0)
    rating   = float(product.get("rating", 4.5) or 4.5)
    discount = float(product.get("discount", 0) or 0)
    category = product.get("category", "General") or "General"
    features = product.get("features", [])
    if isinstance(features, str):
        features = [f.strip() for f in features.split(",") if f.strip()]

    review_count = int(product.get("review_count", 0) or 0)
    results = {"reel15": "", "reel30": "", "reel60": "", "scripts": {}}

    for dur in [15, 30, 60]:
        # Generate narration script
        if ai_provider and api_key and model_name:
            script = generate_narration_script(
                product, ai_provider, api_key, model_name, api_base, target_seconds=dur
            )
        else:
            script = _fallback_script(product, dur)

        results["scripts"][str(dur)] = script
        narration_text = script.get("full_script", "")

        # Save script to disk
        script_path = os.path.join(output_folder, f"script_{dur}s.txt")
        try:
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(narration_text)
        except Exception:
            pass

        save_path = os.path.join(output_folder, f"reel{dur}.mp4")

        if progress_callback:
            progress_callback(f"Building {dur}s Reel...", {15: 0, 30: 33, 60: 66}[dur])

        path = _build_reel(
            img_paths=img_paths,
            title=title,
            brand=brand,
            price=price,
            rating=rating,
            discount=discount,
            category=category,
            marketplace=marketplace,
            badge_style=badge_style,
            music_path=music_path,
            save_path=save_path,
            features=features,
            duration=dur,
            narration_text=narration_text,
            progress_callback=None,  # don't nest sub-progress
            review_count=review_count,
        )
        results[f"reel{dur}"] = path

    return results
