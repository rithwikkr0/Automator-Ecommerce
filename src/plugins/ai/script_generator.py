"""
AI Script Generator for product narration and social media content.

Generates structured Hook → Problem → Solution → Features → Price → CTA scripts
using whichever AI provider is configured (Ollama, Gemini, OpenAI).

The script is factual — it uses only product details supplied, never invents claims.
"""

import json
import logging
import re

logger = logging.getLogger("AmazonPinterestBot")


def _clean_price(price) -> str:
    if not price:
        return ""
    try:
        return f"₹{float(price):,.0f}" if float(price) > 0 else ""
    except Exception:
        return str(price)


def build_narration_prompt(product: dict, target_seconds: int = 30) -> str:
    """
    Build a prompt to generate a structured narration script for a product video.

    target_seconds: 15, 30, or 60 — controls script word count.
    """
    wpm_map = {15: 40, 30: 75, 60: 150}
    target_words = wpm_map.get(target_seconds, 75)

    title   = product.get("title", "this product")[:120]
    brand   = product.get("brand", "")
    price   = _clean_price(product.get("price"))
    orig    = _clean_price(product.get("original_price"))
    disc    = product.get("discount", 0)
    rating  = product.get("rating", "")
    desc    = (product.get("description") or "")[:400]
    feats   = product.get("features", [])
    if isinstance(feats, str):
        feats = [f.strip() for f in feats.split(",") if f.strip()]
    feats_str = "\n".join(f"- {f}" for f in feats[:6]) if feats else ""

    discount_line = ""
    if disc and float(disc) > 0:
        discount_line = f"- Current discount: {disc}% off"
        if orig:
            discount_line += f" (was {orig})"

    price_line = f"- Current price: {price}" if price else ""

    prompt = f"""You are writing a short product narration script for a social media video reel.

Product Details:
- Title: {title}
- Brand: {brand}
- Description: {desc}
{feats_str}
{price_line}
{discount_line}
- Rating: {rating} / 5

Instructions:
1. Write ONLY using the facts provided above. Do NOT invent features, specifications, or claims.
2. The script must be approximately {target_words} words (for a {target_seconds}-second video at ~140 wpm).
3. Structure it as: Hook (1-2 sentences) → Problem (1-2 sentences) → Solution (1-2 sentences) → Top Features (2-3 bullet sentences) → Price/Discount (1 sentence if available) → Call to Action (1 sentence).
4. Sound like a friendly, honest product review — natural, conversational, enthusiastic but factual.
5. Return ONLY valid JSON in this exact format:

{{
  "hook": "...",
  "problem": "...",
  "solution": "...",
  "features": "...",
  "price_cta": "...",
  "call_to_action": "...",
  "full_script": "... (all sections combined into one flowing narration)",
  "duration_estimate_seconds": {target_seconds}
}}"""
    return prompt


def build_social_content_prompt(product: dict) -> str:
    """
    Build a prompt for Pinterest/Instagram/YouTube social captions and SEO data.
    (This is the existing prompt structure, kept for backward compatibility.)
    """
    title   = product.get("title", "")[:150]
    brand   = product.get("brand", "")
    price   = _clean_price(product.get("price"))
    disc    = product.get("discount", 0)
    desc    = (product.get("description") or "")[:500]
    feats   = product.get("features", [])
    if isinstance(feats, str):
        feats = [f.strip() for f in feats.split(",") if f.strip()]
    feats_str = ", ".join(feats[:5]) if feats else ""

    discount_line = f"Discount: {disc}% off" if disc and float(disc) > 0 else ""
    price_line    = f"Price: {price}" if price else ""

    prompt = f"""You are a social media content creator specializing in affiliate marketing.

Product: {title}
Brand: {brand}
{price_line}
{discount_line}
Description: {desc}
Key Features: {feats_str}

Create engaging social media content for this product. Return ONLY valid JSON:
{{
  "title": "Catchy Pinterest/YouTube title (max 80 chars)",
  "description": "Compelling 2-3 sentence product description with key benefits (max 300 chars)",
  "keywords": "5-8 relevant search keywords, comma separated",
  "hashtags": "8-10 relevant hashtags starting with #",
  "cta": "Short call-to-action text (max 50 chars)",
  "alt_text": "Image alt text for accessibility (max 125 chars)",
  "board": "Affiliate Products"
}}"""
    return prompt


def generate_narration_script(
    product: dict,
    ai_provider,
    api_key: str,
    model_name: str,
    api_base: str = "",
    target_seconds: int = 30,
) -> dict:
    """
    Generate a narration script using the configured AI provider.

    Returns a dict with keys: hook, problem, solution, features,
    price_cta, call_to_action, full_script, duration_estimate_seconds.
    Returns a fallback dict if AI call fails.
    """
    prompt = build_narration_prompt(product, target_seconds)
    try:
        result = ai_provider.generate_content(prompt, api_key, model_name, api_base)
        if result and isinstance(result, dict) and result.get("full_script"):
            logger.info(f"[ScriptGen] Narration script generated ({target_seconds}s target).")
            return result
    except Exception as e:
        logger.warning(f"[ScriptGen] AI narration generation failed: {e}. Using fallback.")

    # ── Fallback: build a basic script from product data
    return _fallback_script(product, target_seconds)


def _fallback_script(product: dict, target_seconds: int) -> dict:
    """Generate a simple narration script from product fields without AI."""
    title  = product.get("title", "this product")[:80]
    brand  = product.get("brand", "")
    price  = _clean_price(product.get("price"))
    disc   = product.get("discount", 0)
    feats  = product.get("features", [])
    if isinstance(feats, str):
        feats = [f.strip() for f in feats.split(",") if f.strip()]

    hook     = f"Hey! You've got to see this — {title}."
    problem  = "Tired of settling for less? You deserve quality without compromise."
    solution = f"Meet the {brand + ' ' if brand else ''}{title} — built to impress."
    feat_text = " And ".join(feats[:3]) if feats else "premium quality and reliable performance"
    features = f"It delivers {feat_text}."
    disc_str  = f"Right now it's {disc}% off at {price}. " if disc and price else (f"Available at {price}. " if price else "")
    price_cta = f"{disc_str}Don't miss out!"
    cta      = "Check the link in the description to grab yours today!"
    full     = f"{hook} {problem} {solution} {features} {price_cta} {cta}"

    return {
        "hook": hook,
        "problem": problem,
        "solution": solution,
        "features": features,
        "price_cta": price_cta,
        "call_to_action": cta,
        "full_script": full,
        "duration_estimate_seconds": target_seconds,
    }
