import os
import requests
import logging
from PIL import Image, ImageChops, ImageFilter, ImageDraw, ImageFont
from pathlib import Path

logger = logging.getLogger("AmazonPinterestBot")

def download_raw_image(url: str, save_dir: str, asin: str) -> str:
    """Downloads image from URL and returns the path to the raw file."""
    if not url:
        return ""
        
    try:
        Path(save_dir).mkdir(parents=True, exist_ok=True)
        # Handle file extension
        ext = "jpg"
        if ".png" in url.lower():
            ext = "png"
        elif ".webp" in url.lower():
            ext = "webp"
            
        save_path = os.path.join(save_dir, f"{asin}_raw.{ext}")
        
        logger.info(f"Downloading image: {url} -> {save_path}")
        response = requests.get(url, timeout=15)
        if response.status_code == 200:
            with open(save_path, "wb") as f:
                f.write(response.content)
            return save_path
            
    except Exception as e:
        logger.error(f"Image download failed: {e}")
        
    return ""

def autocrop_white_borders(image: Image.Image, tolerance: int = 240) -> Image.Image:
    """Crops out white margins using threshold bounding box."""
    try:
        # Ensure image is in RGB
        img_rgb = image.convert("RGB")
        gray = img_rgb.convert("L")
        # Invert gray representation (background white -> black)
        bg = Image.new("L", gray.size, 255)
        diff = ImageChops.difference(gray, bg)
        diff = diff.point(lambda p: 255 if p > (255 - tolerance) else 0)
        bbox = diff.getbbox()
        if bbox:
            cropped = image.crop(bbox)
            logger.info(f"Autocropped image from {image.size} to {cropped.size}")
            return cropped
    except Exception as e:
        logger.error(f"Autocrop failed: {e}")
    return image

def resize_and_pad(image: Image.Image, target_w: int = 1000, target_h: int = 1500, bg_color=(255, 255, 255)) -> Image.Image:
    """Resizes image to target 2:3 vertical canvas, centering it with solid padding."""
    try:
        # Convert transparent images to white background
        if image.mode in ('RGBA', 'LA') or (image.mode == 'P' and 'transparency' in image.info):
            alpha = image.convert('RGBA').split()[-1]
            bg = Image.new("RGBA", image.size, bg_color + (255,))
            bg.paste(image, mask=alpha)
            image = bg.convert("RGB")
        else:
            image = image.convert("RGB")

        aspect_target = target_w / target_h
        aspect_img = image.width / image.height
        
        if aspect_img > aspect_target:
            # Image is wider. Pad top and bottom.
            new_h = int(image.width / aspect_target)
            new_img = Image.new("RGB", (image.width, new_h), bg_color)
            y_offset = (new_h - image.height) // 2
            new_img.paste(image, (0, y_offset))
        else:
            # Image is taller. Pad left and right.
            new_w = int(image.height * aspect_target)
            new_img = Image.new("RGB", (new_w, image.height), bg_color)
            x_offset = (new_w - image.width) // 2
            new_img.paste(image, (x_offset, 0))
            
        resized = new_img.resize((target_w, target_h), Image.Resampling.LANCZOS)
        logger.info(f"Resized and padded image to {resized.size}")
        return resized
    except Exception as e:
        logger.error(f"Resize and pad failed: {e}")
        return image.resize((target_w, target_h), Image.Resampling.LANCZOS)

def apply_sharpen_filter(image: Image.Image) -> Image.Image:
    """Applies mild sharpening to pop product lines."""
    try:
        return image.filter(ImageFilter.SHARPEN)
    except Exception as e:
        logger.error(f"Sharpen filter failed: {e}")
        return image

def add_watermark_text(image: Image.Image, text: str) -> Image.Image:
    """Adds a small watermark text at the bottom right corner of the canvas."""
    if not text:
        return image
    try:
        img_w, img_h = image.size
        draw = ImageDraw.Draw(image)
        # Use default font or simple sizing
        font = ImageFont.load_default()
        
        # Simple text length estimate
        text_w = len(text) * 6
        text_h = 12
        
        x = img_w - text_w - 20
        y = img_h - text_h - 20
        
        # Draw translucent background rectangle or clean text
        draw.text((x, y), text, fill=(150, 150, 150), font=font)
        logger.info(f"Applied watermark text: '{text}'")
        return image
    except Exception as e:
        logger.error(f"Watermark rendering failed: {e}")
        return image

def process_product_image(raw_path: str, save_dir: str, asin: str, options: dict) -> str:
    """Fully processes raw product image and saves it to the processed folder."""
    if not raw_path or not os.path.exists(raw_path):
        return ""
        
    try:
        Path(save_dir).mkdir(parents=True, exist_ok=True)
        processed_path = os.path.join(save_dir, f"{asin}_processed.jpg")
        
        with Image.open(raw_path) as img:
            # 1. Autocrop
            if options.get("autocrop", True):
                img = autocrop_white_borders(img)
                
            # 2. Resize and Pad to Pinterest aspect ratio (1000x1500)
            target_w = options.get("width", 1000)
            target_h = options.get("height", 1500)
            img = resize_and_pad(img, target_w, target_h)
            
            # 3. Sharpen
            if options.get("sharpen", True):
                img = apply_sharpen_filter(img)
                
            # 4. Watermark
            watermark_txt = options.get("watermark_text", "")
            if watermark_txt:
                img = add_watermark_text(img, watermark_txt)
                
            # 5. Compress and Save
            quality = 85 if options.get("compress", True) else 95
            img.save(processed_path, "JPEG", quality=quality)
            logger.info(f"Saved processed image to: {processed_path}")
            return processed_path
            
    except Exception as e:
        logger.error(f"Failed to process product image: {e}")
        
    return raw_path

def download_image_to_path(url: str, save_path: str) -> bool:
    """Downloads an image, converts it to RGB, and saves it directly to save_path."""
    if not url:
        return False
    try:
        response = requests.get(url, timeout=15)
        if response.status_code == 200:
            from io import BytesIO
            img = Image.open(BytesIO(response.content))
            img = img.convert("RGB")
            img.save(save_path, "JPEG")
            logger.info(f"Downloaded and converted image: {url} -> {save_path}")
            return True
    except Exception as e:
        logger.error(f"Image download failed for {url}: {e}")
    return False
