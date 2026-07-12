import os
import subprocess
import tempfile
import shutil
import logging
import random
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from src.downloader.pin_designer import get_currency_prefix

logger = logging.getLogger("AmazonPinterestBot")

# ─────────────────────────────────────────────
# TEMPLATE THEMES
# ─────────────────────────────────────────────
TEMPLATE_THEMES = {
    "Modern Tech":  {"bg": (15,15,25),    "card": (25,25,45),    "text": (230,230,250), "accent": (0,229,255),   "tag": (0,180,200)},
    "Luxury":       {"bg": (20,15,10),    "card": (40,30,15),    "text": (255,245,220), "accent": (212,175,55),  "tag": (180,140,30)},
    "Dark Mode":    {"bg": (18,18,24),    "card": (30,30,44),    "text": (240,240,240), "accent": (255,64,129),  "tag": (200,30,100)},
    "Bright":       {"bg": (255,253,245), "card": (255,255,255), "text": (33,33,33),    "accent": (255,109,0),   "tag": (200,80,0)},
    "Premium":      {"bg": (10,10,10),    "card": (25,20,10),    "text": (255,255,255), "accent": (212,175,55),  "tag": (160,130,30)},
    "Lifestyle":    {"bg": (30,38,28),    "card": (45,55,40),    "text": (230,240,225), "accent": (120,200,80),  "tag": (80,160,40)},
    "Clean White":  {"bg": (245,245,250), "card": (255,255,255), "text": (17,17,17),    "accent": (0,122,255),   "tag": (0,90,200)},
    "Minimal":      {"bg": (250,250,250), "card": (235,235,240), "text": (30,30,30),    "accent": (50,50,50),    "tag": (20,20,20)},
}

CTA_VARIATIONS = [
    ("DON'T MISS OUT!", "Upgrade Your Experience Today"),
    ("LIMITED TIME DEAL!", "Get Yours Before It's Gone"),
    ("SHOP NOW!", "Exclusive Online Offer"),
    ("CHECK IT OUT!", "Link in Description Below"),
    ("GRAB THE DEAL!", "Best Price Available Today"),
]

FEATURE_ICONS = ["⚡", "✨", "🔋", "📦", "🛡️", "🎯", "💎", "🔥", "🌟", "✅"]

W, H = 1080, 1920

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────
def check_ffmpeg() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        return False

def generate_voice_narration(text: str, output_path: str) -> bool:
    try:
        from gtts import gTTS
        gTTS(text=text, lang="en").save(output_path)
        logger.info(f"TTS saved: {output_path}")
        return True
    except Exception as e:
        logger.error(f"TTS failed: {e}")
        return False

def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Tries system fonts; falls back to PIL default."""
    candidates = []
    if bold:
        candidates = [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/calibrib.ttf",
            "C:/Windows/Fonts/verdanab.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
            "C:/Windows/Fonts/verdana.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()

def wrap_text(text: str, font: ImageFont.ImageFont, max_width: int, draw: ImageDraw.ImageDraw) -> list:
    words = text.split()
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        tw = draw.textbbox((0,0), test, font=font)[2]
        if tw <= max_width:
            cur.append(w)
        else:
            if cur: lines.append(" ".join(cur))
            cur = [w]
    if cur: lines.append(" ".join(cur))
    return lines

def draw_rounded_rect(draw: ImageDraw.ImageDraw, xy, radius: int, fill, outline=None, outline_width=0):
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill,
                           outline=outline, width=outline_width)

def fit_image_to_box(img: Image.Image, box_w: int, box_h: int, bg=(0,0,0)) -> Image.Image:
    """Resize image to fill box while preserving aspect ratio, center-crop."""
    iw, ih = img.size
    scale = max(box_w / iw, box_h / ih)
    nw, nh = int(iw * scale), int(ih * scale)
    img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    x = (nw - box_w) // 2
    y = (nh - box_h) // 2
    return img.crop((x, y, x + box_w, y + box_h))

def add_gradient_overlay(canvas: Image.Image, from_y: int, to_y: int, color: tuple, direction="bottom"):
    """Adds a smooth vertical gradient overlay strip."""
    grad = Image.new("RGBA", (W, abs(to_y - from_y)), (0,0,0,0))
    draw = ImageDraw.Draw(grad)
    height = abs(to_y - from_y)
    for i in range(height):
        progress = i / height
        alpha = int(color[3] * (progress if direction == "bottom" else 1 - progress))
        draw.line([(0, i), (W, i)], fill=color[:3] + (alpha,))
    canvas.alpha_composite(grad, (0, min(from_y, to_y)))

# ─────────────────────────────────────────────
# SLIDE RENDERERS
# ─────────────────────────────────────────────

def render_intro_slide(product_img: Image.Image, title: str, brand: str,
                       tagline: str, theme: dict, price: float, discount: float,
                       marketplace: str, badge_style: str) -> Image.Image:
    """Slide 1: Product Intro — large image, brand, title, price badge."""
    canvas = Image.new("RGBA", (W, H), theme["bg"] + (255,))
    
    # Fill upper ~60% with product image
    img_h = 1150
    try:
        img_fitted = fit_image_to_box(product_img.convert("RGBA"), W, img_h)
        canvas.paste(img_fitted, (0, 0), img_fitted if img_fitted.mode == "RGBA" else None)
    except Exception:
        canvas.paste(product_img.convert("RGB").resize((W, img_h)), (0, 0))

    # Gradient fade from image into card
    add_gradient_overlay(canvas, img_h - 250, img_h + 50, theme["bg"] + (255,), "bottom")

    draw = ImageDraw.Draw(canvas)

    # Bottom card panel
    card_y = img_h - 80
    draw_rounded_rect(draw, (30, card_y, W-30, H-30), 30, fill=theme["card"] + (240,))

    # Brand name
    font_brand = load_font(42, bold=True)
    brand_text = brand.upper() if brand else "BRAND"
    draw.text((80, card_y + 35), brand_text, fill=theme["accent"], font=font_brand)

    # Product title
    font_title = load_font(52, bold=True)
    words = title.split()
    mid = max(1, len(words) // 2)
    line1 = " ".join(words[:mid])
    line2 = " ".join(words[mid:])
    draw.text((80, card_y + 95), line1, fill=theme["text"], font=font_title)
    draw.text((80, card_y + 155), line2[:35], fill=theme["text"], font=font_title)

    # Tagline
    if tagline:
        font_tag = load_font(34)
        draw.text((80, card_y + 230), tagline[:50], fill=theme["accent"], font=font_tag)

    # Bottom separator bar
    bar_y = H - 120
    draw_rounded_rect(draw, (60, bar_y, W-60, bar_y+60), 15, fill=theme["accent"] + (40,))

    # Price + Discount badges (top overlay)
    _draw_price_badge(draw, price, discount, marketplace, badge_style, theme)

    return canvas.convert("RGB")


def render_feature_slide(product_img: Image.Image, slide_title: str, features: list,
                         theme: dict, slide_num: int) -> Image.Image:
    """Slides 2–4: Feature highlight with product image background."""
    canvas = Image.new("RGBA", (W, H), theme["bg"] + (255,))

    # Full bleed background image (blurred slightly)
    try:
        bg_img = product_img.convert("RGB").resize((W, H))
        bg_img = bg_img.filter(ImageFilter.GaussianBlur(8))
        canvas.paste(bg_img.convert("RGBA"), (0, 0))
    except Exception:
        pass

    # Dark overlay
    overlay = Image.new("RGBA", (W, H), theme["bg"] + (190,))
    canvas.alpha_composite(overlay)

    # Clear product image inset (center of frame)
    try:
        img_box_w, img_box_h = 820, 820
        img_clean = fit_image_to_box(product_img.convert("RGBA"), img_box_w, img_box_h)
        img_x = (W - img_box_w) // 2
        img_y = 120
        # white card behind image
        draw_temp = ImageDraw.Draw(canvas)
        draw_rounded_rect(draw_temp, (img_x - 20, img_y - 20, img_x + img_box_w + 20, img_y + img_box_h + 20),
                         24, fill=theme["card"] + (220,), outline=theme["accent"], outline_width=3)
        canvas.alpha_composite(img_clean, (img_x, img_y))
    except Exception:
        pass

    draw = ImageDraw.Draw(canvas)

    # Slide title
    font_stitle = load_font(50, bold=True)
    draw.text((60, 980), slide_title.upper(), fill=theme["accent"], font=font_stitle)

    # Accent line
    draw.rectangle([60, 1040, 400, 1046], fill=theme["accent"])

    # Feature list
    font_feat = load_font(38)
    icons = random.sample(FEATURE_ICONS, min(len(features), len(FEATURE_ICONS)))
    y = 1070
    for i, feat in enumerate(features[:4]):
        icon = icons[i] if i < len(icons) else "✅"
        # bullet background
        draw_rounded_rect(draw, (50, y, W - 50, y + 72), 16,
                         fill=theme["card"] + (200,), outline=theme["accent"] + (80,), outline_width=2)
        draw.text((80, y + 16), icon, fill=theme["accent"], font=font_feat)
        draw.text((145, y + 16), feat[:40], fill=theme["text"], font=font_feat)
        y += 90

    return canvas.convert("RGB")


def render_price_slide(product_img: Image.Image, title: str, price: float, discount: float,
                       rating: float, marketplace: str, badge_style: str, theme: dict) -> Image.Image:
    """Slide 5: Price & Offer — big price badge, product image, urgency."""
    canvas = Image.new("RGBA", (W, H), theme["bg"] + (255,))

    # Product image (center large)
    try:
        img_box_w, img_box_h = 900, 950
        img_fitted = fit_image_to_box(product_img.convert("RGBA"), img_box_w, img_box_h)
        img_x = (W - img_box_w) // 2
        img_y = 80
        canvas.alpha_composite(img_fitted, (img_x, img_y))
    except Exception:
        pass

    draw = ImageDraw.Draw(canvas)

    # Bottom dark panel
    panel_y = 1090
    draw_rounded_rect(draw, (0, panel_y, W, H), 0, fill=theme["card"] + (245,))

    currency = get_currency_prefix(marketplace)
    price_text = f"{currency}{price:.2f}" if price > 0 else "Best Deal"

    # Big price display
    font_price_lg = load_font(110, bold=True)
    font_price_sm = load_font(44)

    # "PRICE" label
    draw.text((80, panel_y + 30), "SPECIAL OFFER", fill=theme["accent"], font=load_font(38, bold=True))

    # Large price
    draw.text((80, panel_y + 80), price_text, fill=theme["text"], font=font_price_lg)

    # Rating
    if rating > 0:
        rat_text = f"⭐ {rating:.1f}  Customer Rating"
        draw.text((80, panel_y + 200), rat_text, fill=theme["accent"], font=font_price_sm)

    # Discount big badge
    if discount > 0:
        disc_text = f"{int(discount)}% OFF"
        draw_rounded_rect(draw, (W - 280, panel_y + 30, W - 40, panel_y + 130),
                         30, fill=(255, 59, 48), outline=(255,255,255), outline_width=3)
        font_disc = load_font(54, bold=True)
        bbox = draw.textbbox((0, 0), disc_text, font=font_disc)
        tw = bbox[2] - bbox[0]
        bx = W - 280 + (240 - tw) // 2
        draw.text((bx, panel_y + 45), disc_text, fill=(255, 255, 255), font=font_disc)

    # Product short title
    font_ptitle = load_font(36)
    lines = []
    words = title.split()
    cur = []
    for w in words:
        test = " ".join(cur + [w])
        if draw.textbbox((0, 0), test, font=font_ptitle)[2] <= W - 160:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur: lines.append(" ".join(cur))
    y = panel_y + 270
    for line in lines[:2]:
        draw.text((80, y), line, fill=(180, 180, 200), font=font_ptitle)
        y += 50

    # Urgency strip
    draw_rounded_rect(draw, (50, H - 140, W - 50, H - 60), 20,
                     fill=theme["accent"], outline=None)
    font_urg = load_font(40, bold=True)
    urg_text = "✔  Limited Time Offer — Don't Miss Out!"
    bbox = draw.textbbox((0, 0), urg_text, font=font_urg)
    tx = (W - (bbox[2] - bbox[0])) // 2
    draw.text((tx, H - 128), urg_text, fill=theme["bg"], font=font_urg)

    return canvas.convert("RGB")


def render_cta_slide(title: str, theme: dict, aff_url: str = "") -> Image.Image:
    """Slide 6: Fullscreen CTA screen — bold, high contrast."""
    cta_headline, cta_sub = random.choice(CTA_VARIATIONS)
    canvas = Image.new("RGBA", (W, H), theme["accent"] + (255,))

    draw = ImageDraw.Draw(canvas)

    # Background accent circles (decorative)
    draw.ellipse([-200, -200, 600, 600], fill=theme["card"] + (40,))
    draw.ellipse([500, 1400, 1300, 2100], fill=theme["card"] + (30,))

    # Big headline
    font_h1 = load_font(90, bold=True)
    font_h2 = load_font(52)
    font_btn = load_font(44, bold=True)
    font_link = load_font(36)

    # Center vertical
    h1_bbox = draw.textbbox((0, 0), cta_headline, font=font_h1)
    h1_w = h1_bbox[2] - h1_bbox[0]
    draw.text(((W - h1_w) // 2, 680), cta_headline, fill=theme["bg"], font=font_h1)

    h2_bbox = draw.textbbox((0, 0), cta_sub, font=font_h2)
    h2_w = h2_bbox[2] - h2_bbox[0]
    draw.text(((W - h2_w) // 2, 800), cta_sub, fill=theme["bg"] + "CC" if isinstance(theme["bg"], str) else theme["bg"], font=font_h2)

    # Product short name
    font_prod = load_font(40)
    prod_lines = []
    words = title.split()
    cur = []
    for w in words:
        test = " ".join(cur + [w])
        if draw.textbbox((0, 0), test, font=font_prod)[2] <= W - 160:
            cur.append(w)
        else:
            prod_lines.append(" ".join(cur))
            cur = [w]
    if cur: prod_lines.append(" ".join(cur))
    y = 920
    for line in prod_lines[:2]:
        lw = draw.textbbox((0, 0), line, font=font_prod)[2]
        draw.text(((W - lw) // 2, y), line, fill=theme["bg"], font=font_prod)
        y += 54

    # CTA Button
    btn_y = 1060
    draw_rounded_rect(draw, (100, btn_y, W - 100, btn_y + 100), 30,
                     fill=theme["bg"] + (230,))
    btn_text = "Check the link in description ↓"
    btn_bbox = draw.textbbox((0, 0), btn_text, font=font_btn)
    bw = btn_bbox[2] - btn_bbox[0]
    draw.text(((W - bw) // 2, btn_y + 22), btn_text, fill=theme["accent"], font=font_btn)

    # Bottom note
    note = "Link in bio / description"
    note_bbox = draw.textbbox((0, 0), note, font=font_link)
    nw = note_bbox[2] - note_bbox[0]
    draw.text(((W - nw) // 2, H - 120), note, fill=theme["bg"], font=font_link)

    return canvas.convert("RGB")


def _draw_price_badge(draw: ImageDraw.ImageDraw, price: float, discount: float,
                      marketplace: str, badge_style: str, theme: dict):
    """Draws price and discount badges on any slide's draw context (top corners)."""
    currency = get_currency_prefix(marketplace)
    font_badge = load_font(38, bold=True)
    font_disc  = load_font(32, bold=True)

    # Price badge — top right
    if price > 0:
        price_text = f"{currency}{price:.2f}"
        bbox = draw.textbbox((0, 0), price_text, font=font_badge)
        bw = (bbox[2] - bbox[0]) + 50
        bh = (bbox[3] - bbox[1]) + 28

        bx1, by1 = W - bw - 40, 50
        bx2, by2 = W - 40, 50 + bh

        # Shadow
        draw_rounded_rect(draw, (bx1+4, by1+4, bx2+4, by2+4), 16, fill=(0,0,0,80))
        # Badge fill
        draw_rounded_rect(draw, (bx1, by1, bx2, by2), 16,
                         fill=theme["accent"], outline=(255,255,255), outline_width=2)
        draw.text((bx1 + 25, by1 + 14), price_text, fill=theme["bg"], font=font_badge)

    # Discount badge — top left
    if discount > 0:
        disc_text = f"{int(discount)}% OFF"
        bbox = draw.textbbox((0, 0), disc_text, font=font_disc)
        bw = (bbox[2] - bbox[0]) + 36
        bh = (bbox[3] - bbox[1]) + 24

        bx1, by1 = 40, 50
        bx2, by2 = 40 + bw, 50 + bh

        draw_rounded_rect(draw, (bx1+3, by1+3, bx2+3, by2+3), 14, fill=(0,0,0,70))
        draw_rounded_rect(draw, (bx1, by1, bx2, by2), 14,
                         fill=(255, 59, 48), outline=(255,255,255), outline_width=2)
        draw.text((bx1 + 18, by1 + 12), disc_text, fill=(255,255,255), font=font_disc)


# ─────────────────────────────────────────────
# MAIN ENTRY POINT
# ─────────────────────────────────────────────

def create_instagram_reel(img_paths, title: str, brand: str, price: float, rating: float,
                          discount: float, category: str, marketplace: str, badge_style: str,
                          music_path: str, save_path: str, features: list = None,
                          progress_callback=None) -> str:
    """
    Pipeline:
      1. Generate gTTS voice narration (skipped gracefully if offline)
      2. Render PIL slides — adapts to 1–4 images (fewer slides with 1 image)
      3. FFmpeg: zoompan → xfade concat → mix audio (voice + BGM if available)
    Graceful fallbacks:
      - No images → returns ""
      - 1 image → 3-slide reel (Intro, Price, CTA) instead of 6
      - No BGM → voice-only audio (or silent if TTS also fails)
      - No TTS → BGM-only audio (or silent if no BGM either)
      - Silent → renders video-only, no -map audio
    """
    if isinstance(img_paths, str):
        img_paths = [img_paths]

    valid_paths = [p for p in (img_paths or []) if p and os.path.exists(p)]
    if not valid_paths:
        logger.warning("No valid product images — skipping reel generation.")
        return ""

    if not check_ffmpeg():
        logger.error("FFmpeg not found on PATH — cannot generate reel.")
        return ""

    theme_name = random.choice(list(TEMPLATE_THEMES.keys()))
    theme = TEMPLATE_THEMES[theme_name]
    logger.info(f"Reel theme: {theme_name}  |  Images available: {len(valid_paths)}")

    product_folder = os.path.dirname(save_path)
    os.makedirs(product_folder, exist_ok=True)

    # ── 1. TTS Narration (best-effort; silent reel if offline)
    if progress_callback: progress_callback("Generating Voice...", 5)
    narration_path = os.path.join(product_folder, "narration.mp3")
    has_voice = False
    try:
        currency = get_currency_prefix(marketplace)
        price_str = f"{currency}{price:.2f}" if price > 0 else "a special price"
        feat_speech = (features or ["premium quality", "top rated"])[:2]
        narration_text = (
            f"Introducing the {brand} {title[:55]}. "
            f"Now available for just {price_str}. "
            f"Featuring {feat_speech[0]}"
            f"{', and ' + feat_speech[1] if len(feat_speech) > 1 else ''}. "
            f"{'Rated ' + str(round(rating, 1)) + ' stars. ' if rating > 0 else ''}"
            f"Check the link in the description to shop today!"
        )
        has_voice = generate_voice_narration(narration_text, narration_path)
    except Exception as e:
        logger.warning(f"TTS skipped: {e}")

    # ── 2. Confirm BGM
    has_music = bool(music_path and os.path.exists(music_path))
    if not has_music:
        logger.info("No background music configured — audio will be voice-only or silent.")

    tmp_dir = tempfile.mkdtemp()
    prod_imgs = []

    try:
        # ── Load product images
        if progress_callback: progress_callback("Rendering Slides...", 15)
        for p in valid_paths[:4]:
            try:
                prod_imgs.append(Image.open(p).convert("RGB"))
            except Exception as e:
                logger.warning(f"Could not open image {p}: {e}")

        if not prod_imgs:
            logger.error("All image files failed to open — skipping reel.")
            return ""

        # Helper: get image by index, fallback to first
        def img(i): return prod_imgs[i] if i < len(prod_imgs) else prod_imgs[0]

        # Feature list (pad to 8 items)
        feat_list_full = list(features or [])
        defaults = ["Premium Quality", "Top Rated", "Best Seller", "Fast Delivery",
                    "Trusted Brand", "Great Value", "Durable Build", "Customer Favourite"]
        while len(feat_list_full) < 8:
            feat_list_full.append(defaults[len(feat_list_full) % len(defaults)])

        taglines = [
            "Ultimate Quality. Unmatched Value.",
            "Premium at Its Best.",
            "Engineered for Excellence.",
            "Your Lifestyle. Upgraded.",
            "Built to Perform. Designed to Impress.",
        ]
        tagline = random.choice(taglines)

        # ── Build slide list based on image count
        num_imgs = len(prod_imgs)
        if num_imgs == 1:
            # Compact 3-slide reel: Intro → Price → CTA
            slides_data = [
                ("intro",   img(0), 4.0),
                ("price",   img(0), 4.0),
                ("cta",     None,   2.5),
            ]
        elif num_imgs == 2:
            # 4-slide: Intro → Feature → Price → CTA
            slides_data = [
                ("intro",    img(0), 3.0),
                ("feature1", img(1), 3.0),
                ("price",    img(0), 3.0),
                ("cta",      None,   2.0),
            ]
        elif num_imgs == 3:
            # 5-slide: Intro → Feature → Feature → Price → CTA
            slides_data = [
                ("intro",    img(0), 2.5),
                ("feature1", img(1), 3.0),
                ("feature2", img(2), 3.0),
                ("price",    img(0), 2.5),
                ("cta",      None,   2.0),
            ]
        else:
            # Full 6-slide with all 4 images
            slides_data = [
                ("intro",    img(0), 2.5),
                ("feature1", img(1), 3.0),
                ("feature2", img(2), 3.0),
                ("feature3", img(3), 2.5),
                ("price",    img(0), 2.5),
                ("cta",      None,   2.0),
            ]

        total_dur = sum(d for _, _, d in slides_data)

        # ── Render each slide as a PIL image
        for i, (slide_type, src_img, dur) in enumerate(slides_data):
            try:
                if slide_type == "intro":
                    frame = render_intro_slide(src_img, title, brand, tagline, theme,
                                               price, discount, marketplace, badge_style)
                elif slide_type == "feature1":
                    frame = render_feature_slide(src_img, "Premium Design",
                                                 feat_list_full[0:2], theme, i)
                elif slide_type == "feature2":
                    frame = render_feature_slide(src_img, "Powerful Features",
                                                 feat_list_full[2:4], theme, i)
                elif slide_type == "feature3":
                    frame = render_feature_slide(src_img, "Built to Last",
                                                 feat_list_full[4:6], theme, i)
                elif slide_type == "price":
                    frame = render_price_slide(src_img, title, price, discount, rating,
                                               marketplace, badge_style, theme)
                else:  # cta
                    frame = render_cta_slide(title, theme)
            except Exception as e:
                logger.warning(f"Slide {slide_type} render failed: {e} — using blank.")
                frame = Image.new("RGB", (W, H), theme["bg"])

            out_path = os.path.join(tmp_dir, f"slide_{i:02d}.jpg")
            frame.save(out_path, "JPEG", quality=95)
            slides_data[i] = (slide_type, src_img, dur)  # keep structure intact
            logger.info(f"  Slide {i+1}/{len(slides_data)}: {slide_type}")

        # ── Collect rendered slide file paths
        slide_files = [
            (os.path.join(tmp_dir, f"slide_{i:02d}.jpg"), dur)
            for i, (_, _, dur) in enumerate(slides_data)
        ]

        if progress_callback: progress_callback("Encoding Video...", 60)

        # ── Build FFmpeg filter graph
        fps = 25
        xfade_dur = 0.35
        n = len(slide_files)

        # Video inputs (looped stills)
        v_inputs = []
        for slide_path, dur in slide_files:
            v_inputs += ["-loop", "1", "-t", str(round(dur + xfade_dur, 2)), "-i", slide_path]

        # Audio inputs (appended after video inputs)
        a_inputs = []
        voice_stream = None
        music_stream = None
        audio_input_idx = n  # first index after n video inputs

        if has_voice:
            a_inputs += ["-i", narration_path]
            voice_stream = audio_input_idx
            audio_input_idx += 1

        if has_music:
            a_inputs += ["-i", music_path]
            music_stream = audio_input_idx

        # Video filter chains
        filter_chains = []
        for i, (_, dur) in enumerate(slide_files):
            frames = max(1, int(dur * fps))
            zp = (
                f"[{i}:v]scale=1280:-1,"
                f"zoompan=z='min(zoom+0.0004,1.05)'"
                f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d={frames}:s=1080x1920:fps={fps},"
                f"setpts=PTS-STARTPTS[zpv{i}]"
            )
            filter_chains.append(zp)

        # Crossfade chain
        xfade_parts = []
        prev_label = "zpv0"
        for i in range(1, n):
            out_label = f"xf{i}"
            offset = round(sum(slide_files[j][1] for j in range(i)) - xfade_dur * i, 3)
            offset = max(0.05, offset)
            xfade_parts.append(
                f"[{prev_label}][zpv{i}]xfade=transition=fade:"
                f"duration={xfade_dur}:offset={offset}[{out_label}]"
            )
            prev_label = out_label

        final_video_label = f"xf{n-1}" if n > 1 else "zpv0"

        # Audio filter chain
        audio_filter_parts = []
        final_audio_label = None

        if voice_stream is not None and music_stream is not None:
            audio_filter_parts += [
                f"[{voice_stream}:a]volume=1.4[voice]",
                f"[{music_stream}:a]volume=0.08,aloop=loop=-1:size=2e9[bgm]",
                f"[voice][bgm]amix=inputs=2:duration=first[aout]",
            ]
            final_audio_label = "[aout]"
        elif voice_stream is not None:
            audio_filter_parts += [
                f"[{voice_stream}:a]volume=1.3[aout]",
            ]
            final_audio_label = "[aout]"
        elif music_stream is not None:
            audio_filter_parts += [
                f"[{music_stream}:a]volume=0.15,aloop=loop=-1:size=2e9[aout]",
            ]
            final_audio_label = "[aout]"
        # else: no audio → video-only, final_audio_label stays None

        # Combine full filter_complex
        all_filters = filter_chains + xfade_parts + audio_filter_parts
        full_filter = ";".join(all_filters)

        # Assemble final FFmpeg command (built once, cleanly)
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
            "-crf", "24",
            "-preset", "veryfast",
            "-t", str(round(total_dur, 2)),
            save_path
        ]


        logger.info(f"FFmpeg encode: {' '.join(ffmpeg_cmd[:12])}...")
        result = subprocess.run(ffmpeg_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        if result.returncode != 0:
            logger.error(f"FFmpeg failed:\n{result.stderr[-3000:]}")
            return ""

        if progress_callback: progress_callback("Reel Ready! ✅", 100)
        logger.info(f"Reel saved: {save_path}")
        return save_path

    except Exception as e:
        logger.error(f"Reel crash: {e}", exc_info=True)
        return ""
    finally:
        for img in prod_imgs if 'prod_imgs' in locals() else []:
            try: img.close()
            except: pass
        shutil.rmtree(tmp_dir, ignore_errors=True)
