import re
import json
import logging
from typing import List, Dict, Any
from src.plugins.base import BaseSourcePlugin

logger = logging.getLogger("AmazonPinterestBot")

class AmazonSourcePlugin(BaseSourcePlugin):
    def __init__(self, marketplace: str = "amazon.in"):
        self.marketplace = marketplace if marketplace else "amazon.in"

    def _get_cart_url(self) -> str:
        return f"https://www.{self.marketplace}/gp/cart/view.html"

    async def extract_cart_items(self, page: Any) -> List[Dict[str, Any]]:
        """Scrapes the Amazon cart page for items, extracting title, product url, and ASIN."""
        cart_url = self._get_cart_url()
        logger.info(f"Navigating to Amazon Cart: {cart_url}")
        
        try:
            await page.goto(cart_url, wait_until="load", timeout=30000)
        except Exception as e:
            logger.error(f"Failed to load Amazon cart: {e}")
            return []
        
        # Wait for cart items to load or manual login
        logger.info("Waiting for items to appear in the Amazon cart (Please log in or add items if necessary)...")
        cart_item_selector = ".sc-list-item, div[data-name='Active Items'] div[data-asin], div[data-itemid][data-asin]"
        
        items = []
        item_locators = None
        target_page = page
        
        for _ in range(120):
            # Check all open pages in the browser context (in case user opens a new tab)
            for p in page.context.pages:
                try:
                    if await p.locator(cart_item_selector).count() > 0:
                        target_page = p
                        item_locators = p.locator(cart_item_selector)
                        break
                except Exception:
                    pass
            if item_locators:
                break
            await asyncio.sleep(1)
            
        if not item_locators:
            logger.error("Timed out waiting for items in the Amazon cart. Ensure you are logged in and have added products.")
            return []
            
        logger.info("Amazon Cart loaded with items successfully!")
        
        count = await item_locators.count()
        logger.info(f"Found {count} elements in Amazon Cart list.")

        for i in range(count):
            item = item_locators.nth(i)
            asin = await item.get_attribute("data-asin")
            if not asin:
                # Fallback check
                asin = await item.get_attribute("data-itemid")
            
            if not asin:
                continue
                
            # Find the title
            title_text = f"Product {asin}"
            title_el = item.locator(".sc-product-title, .sc-product-link, span.a-truncate-cut, .a-truncate-cut")
            if await title_el.count() > 0:
                text = await title_el.first.text_content()
                if text:
                    title_text = text.strip()
            
            product_url = f"https://www.{self.marketplace}/dp/{asin}"
            
            items.append({
                "asin": asin,
                "title": title_text,
                "original_url": product_url,
                "marketplace": self.marketplace
            })
            logger.info(f"Extracted cart item: ASIN={asin}, Title={title_text[:30]}...")
            
        return items

    async def scrape_product_details(self, page: Any, url_or_asin: str) -> Dict[str, Any]:
        """Scrapes full metadata details from a product page."""
        url = url_or_asin
        asin = ""
        
        if not url_or_asin.startswith("http"):
            asin = url_or_asin
            url = f"https://www.{self.marketplace}/dp/{asin}"
        else:
            asin_match = re.search(r'/(?:dp|gp/product|d)/([A-Z0-9]{10})', url_or_asin)
            if asin_match:
                asin = asin_match.group(1)
        
        logger.info(f"Scraping product page: {url}")
        
        try:
            await page.goto(url, wait_until="load", timeout=30000)
        except Exception as e:
            logger.error(f"Failed to navigate to product page: {e}")
            return {}

        # Fallback if ASIN wasn't parsed from URL
        if not asin:
            asin_el = page.locator("#ASIN, input[name='ASIN'], input[name='asinValue']")
            if await asin_el.count() > 0:
                asin = await asin_el.first.input_value()
                
        # Base scraped metadata structure
        details = {
            "asin": asin or "UNKNOWN",
            "marketplace": self.marketplace,
            "title": "",
            "brand": "Amazon",
            "price": 0.0,
            "discount": 0.0,
            "rating": 4.5,
            "reviews_count": 0,
            "availability": "In Stock",
            "category": "General",
            "original_url": url,
            "image_url": "",
            "other_images": []
        }

        # 1. Scrape Title
        title_selectors = ["#productTitle", "#title", ".qa-title-text"]
        for sel in title_selectors:
            title_el = page.locator(sel)
            if await title_el.count() > 0:
                details["title"] = (await title_el.first.text_content() or "").strip()
                break

        # 2. Scrape Brand
        brand_selectors = ["#bylineInfo", "#brand", "a#bylineInfo"]
        for sel in brand_selectors:
            brand_el = page.locator(sel)
            if await brand_el.count() > 0:
                raw_brand = (await brand_el.first.text_content() or "").strip()
                details["brand"] = re.sub(r'Visit the\s+|Brand:\s+', '', raw_brand, flags=re.IGNORECASE).strip()
                break

        # 3. Scrape Price
        price_selectors = [
            ".a-price .a-offscreen",
            "#price_inside_buybox",
            "#newBuyBoxPrice",
            "#priceblock_ourprice",
            "#priceblock_dealprice",
            ".a-price-whole"
        ]
        price_found = False
        for sel in price_selectors:
            price_el = page.locator(sel)
            if await price_el.count() > 0:
                price_str = await price_el.first.text_content() or ""
                # Strip non-digits and decimal point
                price_clean = re.sub(r'[^\d\.,]', '', price_str)
                # Replace commas for standard localized floats
                price_clean = price_clean.replace(",", "")
                try:
                    details["price"] = float(price_clean)
                    price_found = True
                    break
                except ValueError:
                    pass

        # 4. Scrape Discount
        discount_el = page.locator(".savingsPercentage, .priceBlockSavingsString, .a-size-large.a-color-price")
        if await discount_el.count() > 0:
            disc_str = await discount_el.first.text_content() or ""
            disc_match = re.search(r'(\d+)%', disc_str)
            if disc_match:
                details["discount"] = float(disc_match.group(1))

        # 5. Scrape Rating & Review count
        rating_el = page.locator("#acrPopover, .a-icon-star, #averageCustomerReviews .a-icon-alt")
        if await rating_el.count() > 0:
            rating_text = await rating_el.first.get_attribute("title") or await rating_el.first.text_content() or ""
            rating_match = re.search(r'([0-9\.]+)\s+out of', rating_text)
            if rating_match:
                try:
                    details["rating"] = float(rating_match.group(1))
                except ValueError:
                    pass

        reviews_el = page.locator("#acrCustomerReviewText, #averageCustomerReviews .a-size-base")
        if await reviews_el.count() > 0:
            reviews_text = await reviews_el.first.text_content() or ""
            reviews_clean = re.sub(r'[^\d]', '', reviews_text)
            try:
                details["reviews_count"] = int(reviews_clean)
            except ValueError:
                pass

        # 6. Scrape Category (via Wayfinding Breadcrumbs)
        cat_el = page.locator("#wayfinding-breadcrumbs_container, #showing-breadcrumbs_div")
        if await cat_el.count() > 0:
            cat_text = await cat_el.first.text_content() or ""
            cat_list = [c.strip() for c in cat_text.replace("\n", "").split(">") if c.strip()]
            if cat_list:
                details["category"] = cat_list[0]

        # 7. Scrape Images
        img_selectors = ["#landingImage", "#imgBlkFront", "#main-image", "#main-image-non-js"]
        for sel in img_selectors:
            img_el = page.locator(sel)
            if await img_el.count() > 0:
                dyn_img_attr = await img_el.first.get_attribute("data-a-dynamic-image")
                if dyn_img_attr:
                    try:
                        images_dict = json.loads(dyn_img_attr)
                        sorted_images = sorted(images_dict.items(), key=lambda k: k[1][0]*k[1][1], reverse=True)
                        details["image_url"] = sorted_images[0][0]
                        details["other_images"] = [url for url, size in sorted_images[1:4]]
                    except Exception:
                        pass
                
                if not details["image_url"]:
                    details["image_url"] = await img_el.first.get_attribute("src") or ""
                break

        # Fallback to get additional images from thumbs
        if not details.get("other_images") or len(details.get("other_images")) < 3:
            try:
                thumbs = page.locator("#altImages img, li.imageThumbnail img, li.aplus-image-carousel-image img")
                count = await thumbs.count()
                other_imgs = list(details.get("other_images", []))
                for idx in range(count):
                    thumb_src = await thumbs.nth(idx).get_attribute("src")
                    if thumb_src:
                        high_res = re.sub(r'\._[A-Z0-9_]+\.', '.', thumb_src)
                        if high_res != details["image_url"] and high_res not in other_imgs:
                            other_imgs.append(high_res)
                details["other_images"] = other_imgs[:3]
            except Exception:
                pass

        # 8. Scrape Availability
        avail_el = page.locator("#availability")
        if await avail_el.count() > 0:
            avail_text = (await avail_el.first.text_content() or "").strip()
            details["availability"] = avail_text
            if "currently unavailable" in avail_text.lower() or "out of stock" in avail_text.lower():
                details["availability"] = "Out of Stock"

        return details
