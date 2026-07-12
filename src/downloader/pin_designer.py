import os
import logging
import random
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
from pathlib import Path
from src.downloader.image_downloader import autocrop_white_borders, resize_and_pad

logger = logging.getLogger("AmazonPinterestBot")

CATEGORY_STYLES = {
    "Electronics": {"bg": (18, 18, 26, 255), "card": (23, 23, 33, 255), "accent": (0, 229, 255), "text": (226, 226, 233), "text_inv": (20, 20, 30)},
    "Kitchen": {"bg": (245, 245, 245, 255), "card": (255, 255, 255, 255), "accent": (255, 152, 0), "text": (33, 33, 33), "text_inv": (255, 255, 255)},
    "Fashion": {"bg": (250, 240, 245, 255), "card": (255, 255, 255, 255), "accent": (233, 30, 99), "text": (40, 20, 30), "text_inv": (255, 255, 255)},
    "Home": {"bg": (242, 238, 235, 255), "card": (250, 248, 246, 255), "accent": (121, 85, 72), "text": (60, 50, 45), "text_inv": (255, 255, 255)},
    "Beauty": {"bg": (255, 245, 250, 255), "card": (255, 255, 255, 255), "accent": (156, 39, 176), "text": (50, 20, 40), "text_inv": (255, 255, 255)},
    "Fitness": {"bg": (20, 20, 20, 255), "card": (35, 35, 35, 255), "accent": (118, 255, 3), "text": (250, 250, 250), "text_inv": (20, 20, 20)},
    "Office": {"bg": (236, 239, 241, 255), "card": (255, 255, 255, 255), "accent": (3, 169, 244), "text": (38, 50, 56), "text_inv": (255, 255, 255)},
    "Books": {"bg": (250, 250, 250, 255), "card": (255, 255, 255, 255), "accent": (33, 33, 33), "text": (20, 20, 20), "text_inv": (255, 255, 255)},
    "Toys": {"bg": (255, 240, 245, 255), "card": (255, 255, 255, 255), "accent": (255, 82, 82), "text": (25, 25, 25), "text_inv": (255, 255, 255)},
    "General": {"bg": (240, 240, 245, 255), "card": (255, 255, 255, 255), "accent": (98, 0, 234), "text": (30, 30, 40), "text_inv": (255, 255, 255)}
}

def get_currency_prefix(marketplace: str) -> str:
    mp = marketplace.lower() if marketplace else ""
    if ".in" in mp: return "Rs. "
    if ".uk" in mp or "co.uk" in mp: return "GBP "
    if ".de" in mp or ".fr" in mp or ".it" in mp or ".es" in mp: return "EUR "
    if ".ca" in mp: return "CA$"
    if ".mx" in mp: return "MX$"
    if ".jp" in mp: return "JPY "
    return "$"

def get_category_style(category: str) -> dict:
    cat = category.lower() if category else ""
    for k, v in CATEGORY_STYLES.items():
        if k.lower() in cat:
            return v
    return CATEGORY_STYLES["General"]

def wrap_text(text: str, draw: ImageDraw.ImageDraw, font: ImageFont.ImageFont, max_width: int) -> list:
    words = text.split()
    lines = []
    current_line = []
    for word in words:
        test_line = " ".join(current_line + [word])
        bbox = draw.textbbox((0, 0), test_line, font=font)
        w = bbox[2] - bbox[0]
        if w <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [word]
    if current_line:
        lines.append(" ".join(current_line))
    return lines

def create_modern_collage(img_paths: list, target_w: int, target_h: int, bg_color) -> Image.Image:
    """Combines 2-4 product images into a clean, modern vertical collage layout."""
    canvas = Image.new("RGB", (target_w, target_h), bg_color)
    valid_paths = [p for p in img_paths if p and os.path.exists(p)]
    
    if len(valid_paths) == 0:
        return canvas
    elif len(valid_paths) == 1:
        with Image.open(valid_paths[0]) as img:
            return resize_and_pad(img, target_w, target_h, bg_color)
            
    def get_cropped_img(path, w, h):
        with Image.open(path) as img:
            img = autocrop_white_borders(img)
            return resize_and_pad(img, w, h, bg_color)

    if len(valid_paths) == 2:
        # Horizontal split: 2 vertical halves
        h_seg = (target_h - 20) // 2
        img1 = get_cropped_img(valid_paths[0], target_w, h_seg)
        img2 = get_cropped_img(valid_paths[1], target_w, h_seg)
        canvas.paste(img1, (0, 0))
        canvas.paste(img2, (0, h_seg + 20))
        
    elif len(valid_paths) == 3:
        # 1 large top image, 2 smaller bottom images side-by-side
        h_top = (target_h - 20) // 2
        img_top = get_cropped_img(valid_paths[0], target_w, h_top)
        
        w_bot = (target_w - 20) // 2
        img_b1 = get_cropped_img(valid_paths[1], w_bot, h_top)
        img_b2 = get_cropped_img(valid_paths[2], w_bot, h_top)
        
        canvas.paste(img_top, (0, 0))
        canvas.paste(img_b1, (0, h_top + 20))
        canvas.paste(img_b2, (w_bot + 20, h_top + 20))
        
    else:
        # 4 images: 1 large top image, 3 smaller bottom images side-by-side
        h_top = (target_h - 20) // 2
        img_top = get_cropped_img(valid_paths[0], target_w, h_top)
        
        w_bot = (target_w - 40) // 3
        img_b1 = get_cropped_img(valid_paths[1], w_bot, h_top)
        img_b2 = get_cropped_img(valid_paths[2], w_bot, h_top)
        img_b3 = get_cropped_img(valid_paths[3], w_bot, h_top)
        
        canvas.paste(img_top, (0, 0))
        canvas.paste(img_b1, (0, h_top + 20))
        canvas.paste(img_b2, (w_bot + 20, h_top + 20))
        canvas.paste(img_b3, ((w_bot + 20) * 2, h_top + 20))
        
    return canvas

def draw_badges(img: Image.Image, price: float, rating: float, discount: float, marketplace: str, badge_style: str, style: dict) -> Image.Image:
    """Overlays high contrast Price Badge and urgency Discount Badges on the image canvas."""
    canvas = img.convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    width, height = canvas.size

    curr = get_currency_prefix(marketplace)
    price_str = f"{curr}{price:.2f}" if price > 0 else ""
    rating_str = f"⭐ {rating:.1f}" if rating > 0 else ""

    badge_text = ""
    if price_str and rating_str:
        badge_text = f"{price_str}  {rating_str}"
    elif price_str:
        badge_text = price_str
    elif rating_str:
        badge_text = rating_str

    if badge_text:
        font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), badge_text, font=font)
        # Cast to int — newer Pillow returns floats from textbbox
        tw = int(bbox[2] - bbox[0])
        th = int(bbox[3] - bbox[1])

        pad_x, pad_y = 25, 18
        bw = tw + pad_x * 2
        bh = th + pad_y * 2

        bg_color = (255, 64, 129, 255)   # Accent Pink
        text_color = (255, 255, 255, 255)
        if badge_style == "Premium":
            bg_color = (18, 18, 26, 255)
            text_color = (0, 229, 255, 255)
        elif badge_style == "Sticker":
            bg_color = (255, 152, 0, 255)
        elif badge_style == "Ribbon":
            bg_color = (124, 77, 255, 255)

        bx1 = int(width - bw - 40)
        by1 = 40
        bx2 = int(width - 40)
        by2 = int(40 + bh)

        # Soft shadow
        draw.rounded_rectangle([bx1 + 4, by1 + 4, bx2 + 4, by2 + 4], radius=15, fill=(0, 0, 0, 60))
        # Main rounded badge
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=15, fill=bg_color, outline=(255, 255, 255, 180), width=2)
        draw.text((bx1 + pad_x, by1 + pad_y), badge_text, fill=text_color, font=font)

    # 2. Urgent Discount Badge
    if discount > 0:
        phrases = [f"{int(discount)}% OFF", f"Save {int(discount)}%", "Deal"]
        disc_text = random.choice(phrases)

        font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), disc_text, font=font)
        # Cast to int — newer Pillow returns floats from textbbox
        tw = int(bbox[2] - bbox[0])
        th = int(bbox[3] - bbox[1])

        pad_x, pad_y = 18, 12
        bw = tw + pad_x * 2
        bh = th + pad_y * 2

        bx1, by1 = 40, 40
        bx2 = int(40 + bw)
        by2 = int(40 + bh)

        draw.rounded_rectangle([bx1 + 3, by1 + 3, bx2 + 3, by2 + 3], radius=12, fill=(0, 0, 0, 50))
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=12, fill=(255, 59, 48, 255), outline=(255, 255, 255, 200), width=2)
        draw.text((bx1 + pad_x, by1 + pad_y), disc_text, fill=(255, 255, 255), font=font)

    return canvas.convert("RGB")




def create_lifestyle_overlay_pin(img_path: str, title: str, price: float, cta: str, style: dict, save_path: str) -> str:
    try:
        with Image.open(img_path) as img:
            canvas = img.convert("RGBA")
            width, height = canvas.size
            
            overlay_h = 320
            r, g, b = style["bg"][:3]
            overlay = Image.new("RGBA", (width, overlay_h), (r, g, b, 210))
            canvas.alpha_composite(overlay, (0, height - overlay_h))
            
            draw = ImageDraw.Draw(canvas)
            font_title = ImageFont.load_default()
            font_badge = ImageFont.load_default()
            
            lines = wrap_text(title, draw, font_title, width - 80)
            y = height - overlay_h + 30
            for line in lines[:2]:
                draw.text((40, y), line, fill=style["text"], font=font_title)
                y += 28
                
            price_text = f"Price: ${price:.2f}" if price > 0 else "Special Offer"
            badge_x = 40
            badge_y = height - 85
            badge_w = 180
            badge_h = 45
            
            draw.rounded_rectangle([badge_x, badge_y, badge_x + badge_w, badge_y + badge_h], radius=10, fill=style["accent"])
            draw.text((badge_x + 15, badge_y + 12), price_text, fill=style["text_inv"], font=font_badge)
            
            cta_text = cta or "Shop Now"
            draw.text((width - 200, badge_y + 12), cta_text, fill=style["accent"], font=font_badge)
            
            final_img = canvas.convert("RGB")
            final_img.save(save_path, "JPEG", quality=90)
            return save_path
    except Exception as e:
        logger.error(f"Lifestyle Overlay Pin failed: {e}")
        return img_path

def create_text_banner_pin(img_path: str, title: str, price: float, category: str, style: dict, save_path: str) -> str:
    try:
        with Image.open(img_path) as img:
            canvas = Image.new("RGBA", (1000, 1500), style["card"])
            img_resized = img.copy()
            img_resized.thumbnail((800, 800), Image.Resampling.LANCZOS)
            
            offset_x = (1000 - img_resized.width) // 2
            offset_y = (1500 - img_resized.height) // 2
            canvas.paste(img_resized, (offset_x, offset_y))
            
            draw = ImageDraw.Draw(canvas)
            font = ImageFont.load_default()
            
            draw.rectangle([0, 0, 1000, 250], fill=style["bg"])
            draw.text((50, 30), category.upper(), fill=style["accent"], font=font)
            lines = wrap_text(title, draw, font, 900)
            y = 75
            for line in lines[:2]:
                draw.text((50, y), line, fill=style["text"], font=font)
                y += 30
                
            draw.rectangle([0, 1300, 1000, 1500], fill=style["bg"])
            price_text = f"ONLY ${price:.2f}" if price > 0 else "CHECK BEST DEAL"
            draw.text((50, 1370), price_text, fill=style["text"], font=font)
            draw.text((800, 1370), "BUY NOW", fill=style["accent"], font=font)
            
            final_img = canvas.convert("RGB")
            final_img.save(save_path, "JPEG", quality=90)
            return save_path
    except Exception as e:
        logger.error(f"Text Banner Pin failed: {e}")
        return img_path

def create_minimal_card_pin(img_path: str, title: str, price: float, category: str, style: dict, save_path: str) -> str:
    try:
        with Image.open(img_path) as img:
            canvas = Image.new("RGBA", (1000, 1500), style["bg"])
            img_resized = img.copy()
            img_resized.thumbnail((900, 1100), Image.Resampling.LANCZOS)
            
            offset_x = (1000 - img_resized.width) // 2
            offset_y = 50
            
            draw = ImageDraw.Draw(canvas)
            draw.rectangle([offset_x-10, offset_y-10, offset_x+img_resized.width+10, offset_y+img_resized.height+10], fill=style["card"], outline=style["accent"], width=5)
            canvas.paste(img_resized, (offset_x, offset_y))
            
            font = ImageFont.load_default()
            y = offset_y + img_resized.height + 60
            lines = wrap_text(title, draw, font, 900)
            for line in lines[:2]:
                draw.text((50, y), line, fill=style["text"], font=font)
                y += 40
            
            price_text = f"${price:.2f}" if price > 0 else "Best Deal"
            draw.rounded_rectangle([50, y+20, 300, y+80], radius=15, fill=style["accent"])
            draw.text((120, y+45), price_text, fill=style["text_inv"], font=font)
            
            final_img = canvas.convert("RGB")
            final_img.save(save_path, "JPEG", quality=90)
            return save_path
    except Exception as e:
        logger.error(f"Minimal Card Pin failed: {e}")
        return img_path

def generate_dynamic_pin(img_paths: list, title: str, price: float, rating: float, discount: float, category: str, marketplace: str, badge_style: str, save_path: str) -> str:
    """Selects layout and compiles single premium image or multi-image modern collage."""
    style = get_category_style(category)
    cta = "Check Details Now!"
    
    if isinstance(img_paths, str):
        img_paths = [img_paths]
        
    valid_paths = [p for p in img_paths if p and os.path.exists(p)]
    if not valid_paths:
        return ""
        
    if len(valid_paths) > 1:
        collage_img = create_modern_collage(valid_paths, 1000, 1500, style["bg"])
        temp_path = save_path
        collage_img.save(temp_path, "JPEG", quality=90)
    else:
        img_path = valid_paths[0]
        templates = [
            lambda: create_lifestyle_overlay_pin(img_path, title, price, cta, style, save_path),
            lambda: create_text_banner_pin(img_path, title, price, category, style, save_path),
            lambda: create_minimal_card_pin(img_path, title, price, category, style, save_path)
        ]
        chosen_template = random.choice(templates)
        temp_path = chosen_template()
    
    if os.path.exists(temp_path):
        with Image.open(temp_path) as pin_img:
            badged_img = draw_badges(pin_img, price, rating, discount, marketplace, badge_style, style)
            badged_img.save(temp_path, "JPEG", quality=95)
            
    return temp_path
