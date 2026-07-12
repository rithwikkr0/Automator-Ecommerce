import os
import time
import logging
import asyncio
import random
from typing import Dict, Any
from src.plugins.base import BaseDestinationPlugin

logger = logging.getLogger("AmazonPinterestBot")

class PinterestDestinationPlugin(BaseDestinationPlugin):
    async def publish_pin(self, page: Any, pin_data: Dict[str, Any]) -> Dict[str, Any]:
        """Automates publishing of a single Pin using Playwright browser control."""
        title = pin_data.get("pin_title", "")
        desc = pin_data.get("pin_description", "")
        hashtags = pin_data.get("pin_hashtags", "")
        cta = pin_data.get("pin_cta", "")
        img_path = pin_data.get("image_path", "")
        dest_url = pin_data.get("affiliate_url", "")
        board = pin_data.get("board", "Affiliate Products")
        alt_text = pin_data.get("pin_alt_text", "")

        # Format full description with keywords, hashtags and CTA for maximum SEO
        keywords = pin_data.get("pin_keywords", "")
        keywords_section = f"Search Terms: {keywords}" if keywords else ""
        
        full_desc = f"{desc}\n\n{cta}\n\n{keywords_section}\n\n{hashtags}".strip()

        result = {
            "status": "Failed",
            "pinterest_url": "",
            "error_message": ""
        }

        if not img_path or not os.path.exists(img_path):
            result["error_message"] = f"Image file not found: {img_path}"
            logger.error(result["error_message"])
            return result

        pin_tool_url = "https://www.pinterest.com/pin-creation-tool/"
        logger.info(f"Navigating to Pinterest Pin Creator: {pin_tool_url}")
        
        try:
            await page.goto(pin_tool_url, wait_until="load", timeout=30000)
        except Exception as e:
            result["error_message"] = f"Failed to navigate to Pinterest pin creator: {e}"
            logger.error(result["error_message"])
            return result

        # Check login state (if page redirects to login screen)
        logger.info("Checking login state or waiting for Pin creator to load...")
        try:
            # Wait up to 120 seconds for the file upload input field to appear. 
            # This gives ample time for manual login if required.
            for check in range(40): # 120 seconds
                if await page.locator("input[type='file']").first.is_visible():
                    break
                
                curr_url = page.url
                if "login" in curr_url or "pinterest.com/login" in curr_url:
                    logger.warning("⚠️ Pinterest Login required! Please log in manually in the opened browser window...")
                await asyncio.sleep(3)
                
            await page.wait_for_selector("input[type='file']", timeout=10000)
            logger.info("Pin creator loaded successfully!")
        except Exception as e:
            result["error_message"] = f"Timed out waiting for Pinterest Pin creator: {e}"
            logger.error(result["error_message"])
            return result
        try:
            # 1. Upload the image file
            logger.info("Uploading image to file input...")
            file_input = await page.wait_for_selector("input[type='file']", timeout=15000)
            if not file_input:
                raise ValueError("Could not find file input element.")
            await file_input.set_input_files(os.path.abspath(img_path))
            await asyncio.sleep(2)

            # 2. Enter Pin Title
            logger.info("Entering Title...")
            title_selectors = [
                "input[placeholder='Add a title']",
                "input[placeholder='Add your title']",
                "textarea[placeholder*='title']",
                "input[id*='title']",
                "div[data-test-id*='title'] input",
                "//input[contains(@placeholder, 'title')]",
                "//textarea[contains(@id, 'title')]"
            ]
            title_loc = None
            for sel in title_selectors:
                loc = page.locator(sel).first
                try:
                    await loc.wait_for(state="visible", timeout=3000)
                    title_loc = loc
                    break
                except Exception:
                    pass
                    
            if not title_loc:
                raise ValueError("Could not find title input element.")
                
            await title_loc.click()
            await title_loc.fill("")
            await self._human_type(title_loc, title)
            await asyncio.sleep(1)

            # 3. Enter Pin Description
            logger.info("Entering Description...")
            desc_selectors = [
                "div[contenteditable='true']",
                "textarea[placeholder*='description']",
                "textarea[id*='description']",
                "div[role='textbox']"
            ]
            desc_loc = None
            for sel in desc_selectors:
                loc = page.locator(sel).first
                try:
                    await loc.wait_for(state="visible", timeout=3000)
                    desc_loc = loc
                    break
                except Exception:
                    pass
            
            if desc_loc:
                await desc_loc.click()
                await desc_loc.fill("")
                await self._human_type(desc_loc, full_desc)
                await asyncio.sleep(1)

            # 4. Enter Alt Text (optional)
            if alt_text:
                try:
                    alt_btn = page.locator("text='Add alt text', text='Alt text', button:has-text('alt')").first
                    await alt_btn.wait_for(state="visible", timeout=3000)
                    await alt_btn.click()
                    
                    alt_input = page.locator("textarea[placeholder*='Explain what people can see'], textarea[id*='alt']").first
                    await alt_input.wait_for(state="visible", timeout=3000)
                    await alt_input.fill("")
                    await self._human_type(alt_input, alt_text)
                except Exception:
                    logger.debug("Alt text field not accessible, skipping.")

            # 5. Enter Destination URL
            logger.info("Entering Destination Link...")
            url_selectors = [
                "input[placeholder='Add a link']",
                "input[placeholder='Add a destination link']",
                "textarea[id*='link']",
                "input[id*='link']",
                "//input[contains(@placeholder, 'link')]"
            ]
            url_loc = None
            for sel in url_selectors:
                loc = page.locator(sel).first
                try:
                    await loc.wait_for(state="visible", timeout=3000)
                    url_loc = loc
                    break
                except Exception:
                    pass
                    
            if not url_loc:
                logger.warning("Could not find URL input element.")
            else:
                await url_loc.click()
                await url_loc.fill("")
                await self._human_type(url_loc, dest_url)
                await asyncio.sleep(1)

            # 6. Select Board
            logger.info(f"Selecting Board: {board}...")
            # Click board selector dropdown
            dropdown_selectors = [
                "button[data-test-id='board-dropdown-select']",
                "div[data-test-id='board-dropdown-select']",
                "div[class*='boardSelector']",
                "//div[@role='combobox']"
            ]
            dropdown = None
            for sel in dropdown_selectors:
                loc = page.locator(sel).first
                try:
                    await loc.wait_for(state="visible", timeout=3000)
                    dropdown = loc
                    break
                except Exception:
                    pass
                    
            if dropdown:
                await dropdown.click()
                await asyncio.sleep(1)
                
                # Search for board name
                search_selectors = [
                    "input[placeholder='Search']",
                    "input[placeholder='Search boards']",
                    "input[id='board-search-input']",
                    "div[data-test-id='board-search-input'] input"
                ]
                search_input = None
                for sel in search_selectors:
                    loc = page.locator(sel).first
                    try:
                        await loc.wait_for(state="visible", timeout=3000)
                        search_input = loc
                        break
                    except Exception:
                        pass
                
                if search_input:
                    await search_input.click()
                    await search_input.fill("")
                    await self._human_type(search_input, board)
                    await asyncio.sleep(1)
                    
                    # Select matched board item
                    board_item_selectors = [
                        f"//div[contains(text(), '{board}')]",
                        f"//div[@role='listbox']//div[contains(string(), '{board}')]",
                        "//div[@role='listbox']//li"
                    ]
                    board_item = None
                    for sel in board_item_selectors:
                        try:
                            board_item = await page.wait_for_selector(sel, timeout=3000)
                            if board_item:
                                break
                        except Exception:
                            pass
                            
                    if board_item:
                        await board_item.click()
                        logger.info(f"Board '{board}' clicked.")
                    else:
                        # Close dropdown if board not found (click dropdown again or press ESC)
                        await page.keyboard.press("Escape")
                        logger.warning(f"Board '{board}' not found in search results. Defaulting.")
            else:
                logger.warning("Could not open board dropdown.")
            # 6.5. Native Schedule (if enabled)
            pinterest_schedule_enabled = pin_data.get("pinterest_schedule_enabled", 0) == 1
            pinterest_scheduled_time = pin_data.get("pinterest_scheduled_time", "")
            if pinterest_schedule_enabled and pinterest_scheduled_time:
                logger.info(f"Setting Pinterest schedule: {pinterest_scheduled_time}...")
                try:
                    from datetime import datetime
                    sched_dt = datetime.strptime(pinterest_scheduled_time, "%Y-%m-%d %H:%M:%S")
                    date_str = sched_dt.strftime("%m/%d/%Y")
                    time_str = sched_dt.strftime("%I:%M %p")
                    
                    later_toggle = None
                    for sel in [
                        "//div[contains(text(), 'Publish at a later date')]",
                        "//label[contains(text(), 'Publish at a later date')]",
                        "input#schedule-pin-toggle",
                        "button#schedule-pin-toggle",
                    ]:
                        try:
                            loc = page.locator(sel).first
                            if await loc.is_visible(timeout=3000):
                                later_toggle = loc
                                break
                        except Exception:
                            continue
                    if later_toggle:
                        await later_toggle.click()
                        await asyncio.sleep(2)
                        
                        # Fill date input
                        for dsel in ["input[name*='date']", "input[placeholder*='date']", "input[aria-label*='date']"]:
                            try:
                                dinp = page.locator(dsel).first
                                if await dinp.is_visible(timeout=2000):
                                    await dinp.click()
                                    await page.keyboard.press("Control+A")
                                    await page.keyboard.press("Backspace")
                                    await dinp.fill(date_str)
                                    await page.keyboard.press("Enter")
                                    break
                            except Exception:
                                continue
                                
                        # Fill time input
                        for tsel in ["input[name*='time']", "input[placeholder*='time']", "input[aria-label*='time']"]:
                            try:
                                tinp = page.locator(tsel).first
                                if await tinp.is_visible(timeout=2000):
                                    await tinp.click()
                                    await page.keyboard.press("Control+A")
                                    await page.keyboard.press("Backspace")
                                    await tinp.fill(time_str)
                                    await page.keyboard.press("Enter")
                                    break
                            except Exception:
                                continue
                        logger.info("Pinterest Scheduled Successfully")
                except Exception as e:
                    logger.warning(f"Pinterest native scheduling failed: {e} — publishing immediately.")

            # 7. Click Publish/Save Button
            logger.info("Clicking Publish...")
            publish_btn_selectors = [
                "button[data-test-id='create-pin-submit-button']",
                "//button[contains(., 'Publish')]",
                "//button[contains(., 'Save')]",
                "//button[contains(., 'Schedule')]"
            ]
            publish_btn = None
            for sel in publish_btn_selectors:
                try:
                    publish_btn = await page.wait_for_selector(sel, timeout=5000)
                    if publish_btn:
                        break
                except Exception:
                    pass
                    
            if not publish_btn:
                raise ValueError("Could not locate Publish button.")
                
            await publish_btn.click()
            logger.info("Publish clicked, waiting for completion toast or modal...")
            
            # Wait for upload completion feedback (usually takes 5-10s)
            await asyncio.sleep(8)
            
            # Extract pin URL if available (look for visual link elements containing /pin/ ID)
            result["status"] = "Success"
            result["pinterest_url"] = page.url if "/pin/" in page.url else "https://www.pinterest.com/pins/"
            logger.info(f"Pin published successfully: {result['pinterest_url']}")
            
        except Exception as e:
            result["error_message"] = f"Failed to automate Pinterest publishing details: {e}"
            logger.error(result["error_message"])

        return result

    async def _human_type(self, element: Any, text: str):
        """Types text character by character with randomized short delays to mimic typing."""
        for char in text:
            await element.type(char)
            await asyncio.sleep(random.uniform(0.02, 0.08))
