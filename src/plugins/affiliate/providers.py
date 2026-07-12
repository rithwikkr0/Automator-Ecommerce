import re
import logging
from src.plugins.base import BaseAffiliateProvider

logger = logging.getLogger("AmazonPinterestBot")

class DirectFormatter(BaseAffiliateProvider):
    def generate_link(self, product_data: dict, tracking_id: str, page=None) -> str:
        """Appends tracking tag parameters directly to clean Amazon URL."""
        url = product_data.get("original_url", "")
        if not url:
            return ""
        
        # Clean URL to DP link
        asin = product_data.get("asin")
        if not asin:
            asin_match = re.search(r'/(dp|gp/product|d)/([A-Z0-9]{10})', url)
            if asin_match:
                asin = asin_match.group(2)
        
        domain_match = re.search(r'https?://(?:www\.)?(amazon\.[a-z\.]+)', url)
        domain = domain_match.group(1) if domain_match else "amazon.in"
        
        if asin:
            cleaned_url = f"https://{domain}/dp/{asin}"
        else:
            cleaned_url = url
            
        separator = "&" if "?" in cleaned_url else "?"
        affiliate_url = f"{cleaned_url}{separator}tag={tracking_id}"
        logger.info(f"Direct link formatted: {affiliate_url}")
        return affiliate_url


class SiteStripeScraper(BaseAffiliateProvider):
    def generate_link(self, product_data: dict, tracking_id: str, page=None) -> str:
        """Attempts to scrape from Amazon Associates SiteStripe bar on current browser page."""
        if page is None:
            logger.warning("SiteStripe requires active Playwright page. Falling back to direct formatting.")
            return DirectFormatter().generate_link(product_data, tracking_id)
        
        try:
            logger.info("Attempting to fetch SiteStripe text link...")
            # Navigate to the product page if not already there
            current_url = page.url
            if product_data.get("original_url") not in current_url:
                page.goto(product_data.get("original_url"), wait_until="load", timeout=20000)
            
            # Check if SiteStripe bar exists
            page.wait_for_selector("#amzn-ss-bar", timeout=5000)
            
            # Click the 'Text' link on SiteStripe
            text_btn = page.locator("#amzn-ss-text-link a, #amzn-ss-text-link")
            text_btn.click()
            
            # Wait for text box containing short link to appear
            box_selector = "#amzn-ss-text-shortlink-textarea"
            page.wait_for_selector(box_selector, timeout=5000)
            
            shortlink = page.locator(box_selector).input_value()
            if shortlink and "amzn.to" in shortlink:
                logger.info(f"SiteStripe link retrieved successfully: {shortlink}")
                return shortlink
            
        except Exception as e:
            logger.error(f"SiteStripe link generation failed: {e}. Falling back to DirectFormatter.")
            
        return DirectFormatter().generate_link(product_data, tracking_id)


class PAAPIClient(BaseAffiliateProvider):
    def generate_link(self, product_data: dict, tracking_id: str, page=None) -> str:
        """Official PA-API representation. Fallback to Direct Formatter in basic configs."""
        # A real implementation requires API keys and boto3/amazon-api requests.
        # Fall back to DirectFormatter for portability.
        logger.info("PAAPI provider fallback to DirectFormatter.")
        return DirectFormatter().generate_link(product_data, tracking_id)
