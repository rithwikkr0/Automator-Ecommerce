import os
import logging
import asyncio
from typing import Dict, Any
from src.plugins.base import BaseDestinationPlugin

logger = logging.getLogger("AmazonPinterestBot")


async def _safe_is_visible(locator) -> bool:
    """Check visibility without throwing if the page/context was closed."""
    try:
        return await locator.is_visible()
    except Exception:
        return False


async def _try_click(locator, force: bool = False) -> bool:
    """Click element safely, returns True on success."""
    try:
        await locator.click(force=force)
        return True
    except Exception:
        try:
            await locator.click(force=True)
            return True
        except Exception:
            return False


class InstagramDestinationPlugin(BaseDestinationPlugin):
    async def publish_pin(self, page: Any, pin_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Automates publishing of a vertical Reel on Instagram using Playwright.
        Does NOT wait for upload confirmation — fires and continues.
        """
        caption     = pin_data.get("pin_description", "")
        hashtags    = pin_data.get("pin_hashtags", "")
        cta         = pin_data.get("pin_cta", "")
        video_path  = pin_data.get("reel_path", "")
        dest_url    = pin_data.get("affiliate_url", "")
        full_caption = f"{caption}\n\n{cta}\n\n{hashtags}\n\nLink: {dest_url}".strip()

        result = {"status": "Failed", "instagram_url": "", "error_message": ""}

        if not video_path or not os.path.exists(video_path):
            result["error_message"] = f"Reel MP4 file not found: {video_path}"
            logger.error(result["error_message"])
            return result

        # ── NAVIGATE ──────────────────────────────────────────────────────────
        logger.info("Navigating to Instagram home...")
        try:
            await page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(4)
        except Exception as e:
            result["error_message"] = f"Failed to navigate to Instagram: {e}"
            logger.error(result["error_message"])
            return result

        # ── STEP 1: FIND CREATE BUTTON (wait up to 120s for login) ───────────
        logger.info("Locating 'Create' button...")
        create_selectors = [
            "svg[aria-label='New post']",
            "[aria-label='New post']",
            "[aria-label='Create']",
            "a[href='/create/style/']",
        ]
        create_btn = None
        for _ in range(40):  # 40 × 3s = 120s
            for sel in create_selectors:
                loc = page.locator(sel).first
                if await loc.is_visible():
                    create_btn = loc
                    break
            if create_btn:
                break
            if "login" in page.url:
                logger.warning("⚠️  Instagram Login required — please log in manually in the browser window...")
            await asyncio.sleep(3)

        if not create_btn:
            result["error_message"] = "Could not find Instagram 'Create' button. Check if logged in."
            logger.error(result["error_message"])
            return result

        await create_btn.click()
        await asyncio.sleep(2)

        # ── STEP 1.5: Handle dropdown (Post / Live / Reel) ───────────────────
        for menu_text in ["Post", "Reel"]:
            try:
                item = page.locator(f"span:text-is('{menu_text}'), div:text-is('{menu_text}')").first
                if await item.is_visible(timeout=2500):
                    logger.info(f"Dropdown detected — clicking '{menu_text}'...")
                    await item.click()
                    await asyncio.sleep(2)
                    break
            except Exception:
                pass

        # ── STEP 2: UPLOAD VIDEO FILE ─────────────────────────────────────────
        logger.info("Uploading video file...")
        uploaded = False
        
        # Try 1: Wait for file input to be attached after clicking Create→Post
        for attempt in range(3):
            try:
                file_inputs = await page.query_selector_all("input[type='file']")
                if file_inputs:
                    for fi in file_inputs:
                        try:
                            await fi.set_input_files(video_path)
                            uploaded = True
                            logger.info("File uploaded via query_selector_all.")
                            break
                        except Exception:
                            pass
                if uploaded:
                    break
                await asyncio.sleep(3)
            except Exception:
                await asyncio.sleep(3)
        
        # Try 2: Click "Select from computer" button which makes a fresh input appear
        if not uploaded:
            try:
                for btn_text in ["Select from computer", "Select from Computer", "select from computer"]:
                    sel_btn = page.locator(f"button:has-text('{btn_text}'), span:has-text('{btn_text}')").first
                    if await sel_btn.is_visible(timeout=3000):
                        logger.info(f"Found '{btn_text}' button, clicking...")
                        async with page.expect_file_chooser() as fc_info:
                            await sel_btn.click()
                        file_chooser = await fc_info.value
                        await file_chooser.set_files(video_path)
                        uploaded = True
                        logger.info("File uploaded via file chooser.")
                        break
            except Exception as e:
                logger.warning(f"File chooser approach failed: {e}")

        # Try 3: Use Playwright's built-in file chooser listener on the whole page
        if not uploaded:
            try:
                async with page.expect_file_chooser(timeout=8000) as fc_info:
                    for sel in ["div[role='dialog'] button", "button:has-text('Select')"]:
                        try:
                            b = page.locator(sel).first
                            if await b.is_visible(timeout=1000):
                                await b.click()
                                break
                        except Exception:
                            pass
                file_chooser = await fc_info.value
                await file_chooser.set_files(video_path)
                uploaded = True
                logger.info("File uploaded via page-level file chooser listener.")
            except Exception as e:
                logger.warning(f"Page-level file chooser failed: {e}")

        if not uploaded:
            result["error_message"] = f"Failed to upload Reel file: could not find file input on Instagram page."
            logger.error(result["error_message"])
            return result

        logger.info("File upload initiated — waiting for Instagram to process...")
        await asyncio.sleep(8)

        # ── STEP 3: Dismiss any info modals ──────────────────────────────────
        for btn_text in ["OK", "OK, got it", "Got it"]:
            try:
                b = page.locator(f"button:has-text('{btn_text}')").first
                if await b.is_visible(timeout=2000):
                    await b.click()
                    await asyncio.sleep(1)
            except Exception:
                pass

        # ── STEP 4 & 5: Click NEXT twice (Crop → Filter → Caption screens) ───
        for step_name in ["Crop/Trim", "Effects/Filter"]:
            logger.info(f"Navigating {step_name} screen...")
            clicked = False
            for _ in range(8):  # retry for up to 16s
                for sel in ["button:has-text('Next')", "div[role='button']:has-text('Next')"]:
                    try:
                        btn = page.locator(sel).first
                        if await btn.is_visible(timeout=1500):
                            await btn.click()
                            clicked = True
                            break
                    except Exception:
                        pass
                if clicked:
                    break
                await asyncio.sleep(2)
            await asyncio.sleep(2)

        # ── STEP 6: FILL CAPTION WITH VERIFICATION & RETRY ───────────────────
        logger.info("Entering Reel caption...")
        caption_selectors = [
            "div[aria-label='Write a caption...']",
            "textarea[placeholder*='caption']",
            "div[contenteditable='true']",
        ]
        
        caption_filled = False
        for attempt in range(3):
            for sel in caption_selectors:
                try:
                    box = page.locator(sel).first
                    if await _safe_is_visible(box):
                        await box.click()
                        await page.keyboard.press("Control+A")
                        await page.keyboard.press("Backspace")
                        await box.fill("")
                        await box.fill(full_caption)
                        await asyncio.sleep(2)
                        
                        # Verify text content
                        val = await box.inner_text()
                        if not val:
                            val = await box.evaluate("el => el.textContent || el.value || ''")
                        if full_caption.strip()[:20] in val.strip():
                            caption_filled = True
                            logger.info("Verified Instagram caption is present.")
                            break
                except Exception:
                    continue
            if caption_filled:
                break
                
            # JS fallback if selectors failed to verify
            logger.info("Trying JS injection fallback for Instagram caption...")
            try:
                await page.evaluate("""(txt) => {
                    const el = document.querySelector("div[aria-label='Write a caption...']")
                            || document.querySelector("textarea[placeholder*='caption']")
                            || document.querySelector("div[contenteditable='true']");
                    if (el) {
                        el.focus();
                        if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
                            el.value = txt;
                        } else {
                            el.textContent = txt;
                        }
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                    }
                }""", full_caption)
                await asyncio.sleep(2)
                
                # Check verification post-JS
                val = await page.evaluate("""() => {
                    const el = document.querySelector("div[aria-label='Write a caption...']")
                            || document.querySelector("textarea[placeholder*='caption']")
                            || document.querySelector("div[contenteditable='true']");
                    return el ? (el.textContent || el.value || '') : '';
                }""")
                if full_caption.strip()[:20] in val.strip():
                    caption_filled = True
                    logger.info("Verified Instagram caption is present via JS fallback.")
                    break
            except Exception as e:
                logger.warning(f"JS caption fill failed: {e}")
                
            await asyncio.sleep(2)

        # ── STEP 6.5: NATIVE SCHEDULE (if scheduled_time provided) ───────────
        scheduled_time_str = pin_data.get("instagram_scheduled_time", "") if pin_data.get("instagram_schedule_enabled", 0) == 1 else ""
        if scheduled_time_str:
            try:
                from datetime import datetime
                sched_dt = datetime.strptime(scheduled_time_str, "%Y-%m-%d %H:%M:%S")
                date_str = sched_dt.strftime("%B %d, %Y")
                time_str = sched_dt.strftime("%I:%M %p")
                
                date_iso = sched_dt.strftime("%Y-%m-%d")
                time_iso = sched_dt.strftime("%H:%M")
                
                logger.info(f"Setting native Instagram schedule: {date_str} {time_str}...")

                adv_btn = page.locator("span:has-text('Advanced settings')").first
                if await adv_btn.is_visible(timeout=4000):
                    await adv_btn.click()
                    logger.info("Instagram Schedule Opened")
                    await asyncio.sleep(2)

                    # Find schedule toggle switch
                    toggle = None
                    for tsel in [
                        "input[type='checkbox']",
                        "button[role='switch']",
                        "div[role='switch']",
                        "span:has-text('Schedule this reel')",
                    ]:
                        try:
                            loc = page.locator(tsel).first
                            if await _safe_is_visible(loc):
                                toggle = loc
                                break
                        except Exception:
                            continue

                    if toggle:
                        is_checked = await toggle.get_attribute("aria-checked") == "true" or await toggle.is_checked()
                        if not is_checked:
                            await _try_click(toggle)
                            await asyncio.sleep(2)

                    # Fill date and time pickers
                    for inp_sel, values in [
                        ("input[placeholder*='date'], input[aria-label*='date'], input[type*='date'], input[placeholder*='Date']", [date_iso, date_str]),
                        ("input[placeholder*='time'], input[aria-label*='time'], input[type*='time'], input[placeholder*='Time']", [time_iso, time_str]),
                    ]:
                        try:
                            inp = page.locator(inp_sel).first
                            if await _safe_is_visible(inp):
                                await inp.click()
                                for val in values:
                                    await page.keyboard.press("Control+A")
                                    await page.keyboard.press("Backspace")
                                    await asyncio.sleep(0.2)
                                    # Type character by character to trigger listeners
                                    await inp.type(val, delay=40)
                                    # Evaluate directly to update React control states
                                    await inp.evaluate("(el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); }", val)
                                    await page.keyboard.press("Enter")
                                    await asyncio.sleep(0.5)
                                if "date" in inp_sel.lower():
                                    logger.info("Instagram Date Selected")
                                else:
                                    logger.info("Instagram Time Selected")
                                await asyncio.sleep(1)
                        except Exception as e:
                            logger.warning(f"Error filling picker {inp_sel}: {e}")

                    # Click Done / Save
                    for save_text in ["Done", "Save", "Set"]:
                        try:
                            s = page.locator(f"button:has-text('{save_text}')").first
                            if await s.is_visible(timeout=2000):
                                await s.click()
                                logger.info("Instagram Scheduled Successfully")
                                await asyncio.sleep(1)
                                break
                        except Exception:
                            pass

                    # Verify we are back on the main share screen (caption box should be visible)
                    for back_attempt in range(5):
                        caption_box = page.locator("div[aria-label='Write a caption...']").first
                        if await _safe_is_visible(caption_box):
                            logger.info("Successfully returned to main Share screen.")
                            break
                        
                        logger.info("Clicking back to return to main Share screen...")
                        back_selectors = [
                            "svg[aria-label='Back']",
                            "button:has-text('Back')",
                            "div[role='button'] svg[aria-label='Back']",
                            "header button",
                        ]
                        for bsel in back_selectors:
                            try:
                                btn = page.locator(bsel).first
                                if await _safe_is_visible(btn):
                                    await btn.click()
                                    await asyncio.sleep(1.5)
                                    break
                            except Exception:
                                continue

                logger.info("Native Instagram schedule configured.")
            except Exception as e:
                logger.warning(f"Instagram schedule failed: {e} — will publish immediately.")

        # ── STEP 7: CLICK SHARE / SCHEDULE ───────────────────────────────────
        logger.info("Clicking Share/Schedule button...")
        share_btn = None
        for sel in [
            "button:has-text('Schedule')",
            "button:has-text('Share')",
            "div[role='button']:has-text('Schedule')",
            "div[role='button']:has-text('Share')",
        ]:
            try:
                b = page.locator(sel).last
                if await b.is_visible(timeout=4000):
                    share_btn = b
                    break
            except Exception:
                pass

        if not share_btn:
            result["error_message"] = "Could not find Share/Schedule button."
            logger.error(result["error_message"])
            return result

        try:
            await share_btn.click(force=True)
        except Exception:
            try:
                await page.evaluate("(el) => el.click()", await share_btn.element_handle())
            except Exception as e:
                result["error_message"] = f"Share button click failed: {e}"
                logger.error(result["error_message"])
                return result

        logger.info("Share clicked — Instagram will process in the background.")
        await asyncio.sleep(3)
        result["status"] = "Success"
        result["instagram_url"] = "https://www.instagram.com/"
        return result
