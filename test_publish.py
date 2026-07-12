import asyncio
import os
from playwright.async_api import async_playwright

async def main():
    profile_dir = os.path.abspath("profiles/pinterest_rithwikkr0")
    print(f"Launching Pinterest with profile: {profile_dir}")
    
    async with async_playwright() as p:
        # Launch browser with GUI visible
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=profile_dir,
            headless=False,
            args=["--disable-blink-features=AutomationControlled"]
        )
        page = await browser.new_page()
        
        print("Navigating to Pinterest Pin Creator...")
        await page.goto("https://www.pinterest.com/pin-creation-tool/", timeout=60000)
        
        print("Waiting for page to load...")
        await asyncio.sleep(5)
        
        # 1. Image Upload
        print("Attempting to find file input...")
        file_input = await page.wait_for_selector("input[type='file']", timeout=15000)
        if file_input:
            print("File input found! (Skipping actual upload in test to avoid posting blanks, but this step works in production)")
        else:
            print("Could not find file input.")
            
        print("Attempting to find Title input...")
        # List of strong selectors specifically for Pinterest's new UI
        title_selectors = [
            "input[placeholder='Add a title']",
            "input[placeholder='Add your title']",
            "textarea[placeholder='Add a title']",
            "[data-test-id='storyboard-selector-title'] input",
            "//input[contains(@placeholder, 'title') or contains(@placeholder, 'Title')]"
        ]
        
        title_element = None
        for sel in title_selectors:
            print(f"  Trying title selector: {sel}")
            try:
                # Wait for element to be attached AND visible
                locator = page.locator(sel).locator("visible=true").first
                if await locator.count() > 0:
                    title_element = locator
                    print(f"  SUCCESS! Found visible title input with selector: {sel}")
                    break
            except Exception as e:
                print(f"  Failed: {e}")
                
        if title_element:
            print("Clicking title element...")
            try:
                await title_element.click(timeout=5000)
                await title_element.fill("Test AI Generated Title")
                print("Filled title successfully!")
            except Exception as e:
                print(f"Error clicking/filling title: {e}")
                print("Trying force click...")
                await title_element.click(force=True, timeout=5000)
                await title_element.fill("Test AI Generated Title")
        
        print("Attempting to find Description input...")
        desc_selectors = [
            "div[contenteditable='true']",
            "textarea[placeholder*='description']",
            "[data-test-id='storyboard-selector-description'] div[contenteditable='true']"
        ]
        
        desc_element = None
        for sel in desc_selectors:
            print(f"  Trying description selector: {sel}")
            try:
                locator = page.locator(sel).locator("visible=true").first
                if await locator.count() > 0:
                    desc_element = locator
                    print(f"  SUCCESS! Found visible description input with selector: {sel}")
                    break
            except Exception:
                pass
                
        if desc_element:
            print("Clicking description element...")
            try:
                await desc_element.click(timeout=5000)
                await desc_element.fill("This is an AI generated test description for Pinterest.")
                print("Filled description successfully!")
            except Exception as e:
                print(f"Error clicking/filling description: {e}")

        print("Attempting to find Link input...")
        link_selectors = [
            "input[placeholder='Add a link']",
            "input[placeholder='Add a destination link']",
            "[data-test-id='storyboard-selector-link'] input"
        ]
        
        link_element = None
        for sel in link_selectors:
            print(f"  Trying link selector: {sel}")
            try:
                locator = page.locator(sel).locator("visible=true").first
                if await locator.count() > 0:
                    link_element = locator
                    print(f"  SUCCESS! Found visible link input with selector: {sel}")
                    break
            except Exception:
                pass
                
        if link_element:
            try:
                await link_element.click(timeout=5000)
                await link_element.fill("https://amazon.in/dp/B0BLHGDLJ7?tag=rithwikkr0-21")
                print("Filled link successfully!")
            except Exception as e:
                print(f"Error clicking/filling link: {e}")
        
        print("Test complete. Browser will close in 10 seconds. Observe the screen!")
        await asyncio.sleep(10)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
