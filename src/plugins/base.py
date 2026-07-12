from abc import ABC, abstractmethod
from typing import Dict, List, Any

class BaseSourcePlugin(ABC):
    @abstractmethod
    async def extract_cart_items(self, page: Any) -> List[Dict[str, Any]]:
        """Scrapes cart and returns list of raw product metadata."""
        pass

    @abstractmethod
    async def scrape_product_details(self, page: Any, url_or_asin: str) -> Dict[str, Any]:
        """Scrapes details from a single product page."""
        pass


class BaseDestinationPlugin(ABC):
    @abstractmethod
    async def publish_pin(self, page: Any, pin_data: Dict[str, Any]) -> Dict[str, Any]:
        """Publishes the generated pin details and returns status info."""
        pass


class BaseAffiliateProvider(ABC):
    @abstractmethod
    def generate_link(self, product_data: Dict[str, Any], tracking_id: str, page: Any = None) -> str:
        """Generates affiliate link. Can optionally use browser page (e.g. for SiteStripe)."""
        pass


class BaseAIModelProvider(ABC):
    @abstractmethod
    def generate_content(self, prompt: str, api_key: str, model_name: str, api_base: str = None) -> Dict[str, Any]:
        """Queries the model and returns a structural dictionary of results."""
        pass
