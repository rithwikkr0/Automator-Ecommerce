import asyncio
import re
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        
        print("Navigating to product...")
        await page.goto("https://www.amazon.in/dp/B08L5WHFT9", timeout=60000)
        
        print("Adding to cart...")
        try:
            add_button = page.locator("#add-to-cart-button")
            await add_button.first.click()
            await page.wait_for_selector("#attach-close_sideSheet-link, #nav-cart-count, #hlb-view-cart-announce", timeout=10000)
        except Exception as e:
            print(f"Could not add to cart (might be out of stock or captcha): {e}")
            
        print("Navigating to cart...")
        await page.goto("https://www.amazon.in/gp/cart/view.html", timeout=60000)
        
        print("Dumping cart item selectors...")
        items = page.locator(".sc-list-item, div[data-name='Active Items'] div[data-asin], div[data-itemid][data-asin]")
        count = await items.count()
        print(f"Found {count} items with current selectors.")
        
        if count == 0:
            print("Trying broader selectors...")
            all_divs = page.locator("div[data-asin]")
            print(f"Found {await all_divs.count()} div[data-asin] on page.")
            for i in range(min(5, await all_divs.count())):
                asin = await all_divs.nth(i).get_attribute("data-asin")
                print(f"Div {i} ASIN: {asin}")
                
            # dump part of body
            html = await page.content()
            with open("cart_dump.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("Saved cart_dump.html")
            
        else:
            for i in range(count):
                item = items.nth(i)
                asin = await item.get_attribute("data-asin")
                title_anchor = item.locator(".sc-product-link, a.a-link-normal.sc-product-title")
                title = await title_anchor.first.text_content() if await title_anchor.count() > 0 else "NO_TITLE"
                print(f"Item {i}: ASIN={asin}, Title={title.strip()[:30]}")
                
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
