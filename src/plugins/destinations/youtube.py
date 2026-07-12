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


async def _fill_and_verify_textbox(page, selectors: list, text: str, field_name: str) -> bool:
    """Clicks, clears, fills, and verifies text in a textbox. Retries if verification fails."""
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            await loc.wait_for(state="visible", timeout=8000)
            
            # Dismiss any suggestion popups/overlays that block input click
            await page.keyboard.press("Escape")
            await asyncio.sleep(0.5)
            
            # Use force=True to bypass overlay interception checks
            await loc.click(force=True)
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await loc.fill("")
            await loc.type(text, delay=15)
            await asyncio.sleep(2)
            
            # Verify text content
            val = await loc.inner_text()
            if not val:
                val = await loc.evaluate("el => el.textContent || el.value || ''")
            
            # If at least some part of the text exists in the field, we count it as verified
            if text.strip()[:20] in val.strip() or val.strip()[:20] in text.strip():
                logger.info(f"Verified text present in {field_name}: '{val[:45]}...'")
                return True
        except Exception as e:
            logger.warning(f"Selector '{sel}' failed for {field_name}: {e}")
            continue
            
    # Try JS fallback if selectors fail
    logger.info(f"Trying JS fallback injection for {field_name}...")
    try:
        js_selector = ", ".join(selectors)
        await page.evaluate("""([sel, txt]) => {
            const el = document.querySelector(sel);
            if (el) {
                el.focus();
                if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
                    el.value = txt;
                } else {
                    el.textContent = txt;
                }
                el.dispatchEvent(new Event('input', { bubbles: true }));
            }
        }""", [js_selector, text])
        await asyncio.sleep(2)
        
        # Verify post JS
        val = await page.evaluate("""(sel) => {
            const el = document.querySelector(sel);
            return el ? (el.textContent || el.value || '') : '';
        }""", selectors[0])
        if text.strip()[:20] in val.strip():
            logger.info(f"Verified text present in {field_name} via JS: '{val[:45]}...'")
            return True
    except Exception as e:
        logger.warning(f"JS fallback failed for {field_name}: {e}")
        
    return False


class YoutubeDestinationPlugin(BaseDestinationPlugin):
    async def publish_pin(self, page: Any, pin_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Automates uploading a YouTube Short to YouTube Studio via Playwright.
        """
        title      = pin_data.get("pin_title", "")
        desc       = pin_data.get("pin_description", "")
        hashtags   = pin_data.get("pin_hashtags", "")
        video_path = pin_data.get("reel_path", "")
        dest_url   = pin_data.get("affiliate_url", "")

        # Build title ≤ 100 chars
        shorts_title = f"{title} #shorts".strip()
        if len(shorts_title) > 95:
            shorts_title = title[:85] + " #shorts"

        full_description = f"{desc}\n\nCheck out: {dest_url}\n\n{hashtags}\n\n#shorts #youtube #affiliate"

        result = {"status": "Failed", "youtube_url": "", "error_message": ""}

        if not video_path or not os.path.exists(video_path):
            result["error_message"] = f"YouTube Short MP4 not found: {video_path}"
            logger.error(result["error_message"])
            return result

        # ── NAVIGATE ──────────────────────────────────────────────────────────
        logger.info("Navigating to YouTube Studio...")
        try:
            await page.goto("https://studio.youtube.com/", wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)
        except Exception as e:
            result["error_message"] = f"Failed to navigate to YouTube Studio: {e}"
            logger.error(result["error_message"])
            return result

        # ── STEP 1: FIND CREATE BUTTON (wait up to 120s for login) ───────────
        logger.info("Locating YouTube Studio 'Create' button...")
        create_selectors = [
            "#create-icon",
            "ytcp-button#create-icon",
            "[id='create-icon']",
            "ytcp-icon-button[id='create-icon']",
            "button[aria-label='Create']",
            "ytcp-button[aria-label='Create']",
            "[aria-label='Create']",
        ]

        create_btn = None
        for attempt in range(40):  # 40 × 3s = 120s
            try:
                current_url = page.url
                page_title  = await page.title()
            except Exception:
                result["error_message"] = "YouTube tab was closed unexpectedly during login wait."
                logger.error(result["error_message"])
                return result

            if attempt % 5 == 0:
                logger.info(f"[YT {attempt+1}/40] URL={current_url[:80]} | Title={page_title[:50]}")

            for sel in create_selectors:
                try:
                    loc = page.locator(sel).first
                    if await _safe_is_visible(loc):
                        create_btn = loc
                        logger.info(f"Create button found via selector: {sel}")
                        break
                except Exception:
                    continue

            if create_btn:
                break

            # JS fallback
            try:
                js_tag = await page.evaluate("""
                    () => {
                        const el = document.querySelector('#create-icon')
                                || document.querySelector('[aria-label="Create"]')
                                || document.querySelector('ytcp-button#create-icon');
                        return el ? el.tagName : null;
                    }
                """)
                if js_tag:
                    logger.info(f"Create button found via JS (tag={js_tag}) — clicking via JS...")
                    await page.evaluate("""
                        () => {
                            const el = document.querySelector('#create-icon')
                                     || document.querySelector('[aria-label=\"Create\"]')
                                     || document.querySelector('ytcp-button#create-icon');
                            if (el) el.click();
                        }
                    """)
                    await asyncio.sleep(3)
                    for up_sel in ["ytcp-menu-item", "text='Upload videos'"]:
                        try:
                            if await _safe_is_visible(page.locator(up_sel).first):
                                create_btn = page.locator("ytcp-menu-item").first
                                break
                        except Exception:
                            pass
                    if create_btn:
                        break
            except Exception as js_e:
                logger.warning(f"JS eval attempt failed: {js_e}")

            if "accounts.google.com" in current_url or "signin" in current_url.lower():
                logger.warning(f"⚠️  [YT {attempt+1}/40] Google sign-in page detected — please log in manually...")
            elif "studio.youtube.com" not in current_url:
                logger.warning(f"⚠️  [YT {attempt+1}/40] Not on Studio page: {current_url[:70]}")

            await asyncio.sleep(3)

        if not create_btn:
            result["error_message"] = "Could not find YouTube Studio 'Create' button after 120s."
            logger.error(result["error_message"])
            return result

        logger.info("Found Create button — clicking...")
        await _try_click(create_btn, force=True)
        await asyncio.sleep(3)

        # ── STEP 2: CLICK "Upload videos" FROM DROPDOWN ───────────────────────
        logger.info("Clicking 'Upload videos' from dropdown...")
        upload_clicked = False
        for sel in [
            "ytcp-menu-item[id='menu-item-0']",
            "ytcp-menu-item:has-text('Upload videos')",
            "tp-yt-paper-item:has-text('Upload videos')",
            "a:has-text('Upload videos')",
            "text='Upload videos'",
        ]:
            try:
                loc = page.locator(sel).first
                await loc.wait_for(state="visible", timeout=5000)
                await _try_click(loc, force=True)
                upload_clicked = True
                break
            except Exception:
                continue

        if not upload_clicked:
            try:
                js_clicked = await page.evaluate("""() => {
                    const items = Array.from(document.querySelectorAll('ytcp-menu-item, tp-yt-paper-item, a, ytcp-button'));
                    const uploadItem = items.find(el => el.textContent.includes('Upload videos') || el.textContent.includes('Upload Videos') || el.id === 'menu-item-0');
                    if (uploadItem) {
                        uploadItem.click();
                        return true;
                    }
                    return false;
                }""")
                if js_clicked:
                    upload_clicked = True
                    logger.info("Clicked 'Upload videos' via fallback JS evaluator.")
                    await asyncio.sleep(3)
            except Exception as js_err:
                logger.warning(f"JS fallback click for Upload videos failed: {js_err}")

        if not upload_clicked:
            result["error_message"] = "Could not find 'Upload videos' menu item."
            logger.error(result["error_message"])
            return result

        await asyncio.sleep(4)

        # ── STEP 3: UPLOAD FILE ───────────────────────────────────────────────
        logger.info("Uploading video file...")
        try:
            file_input = page.locator("input[type='file']").first
            await file_input.wait_for(state="attached", timeout=12000)
            await file_input.set_input_files(video_path)
            logger.info("Video file set — waiting for details form to load...")
            await asyncio.sleep(8)
        except Exception as e:
            result["error_message"] = f"Failed to upload video file: {e}"
            logger.error(result["error_message"])
            return result

        # ── STEP 4: FILL TITLE WITH VERIFICATION & RETRY ──────────────────────
        logger.info("Filling video title...")
        title_selectors = [
            "div#textbox[aria-label*='title']",
            "div#textbox[aria-label*='Title']",
            "div[aria-label*='title'][contenteditable]",
            "#textbox",
        ]
        title_filled = False
        for attempt in range(3):
            title_filled = await _fill_and_verify_textbox(page, title_selectors, shorts_title, "Title")
            if title_filled:
                break
            await asyncio.sleep(2)

        # ── STEP 5: FILL DESCRIPTION WITH VERIFICATION & RETRY ────────────────
        logger.info("Filling description...")
        desc_selectors = [
            "div#textbox[aria-label*='description']",
            "div#textbox[aria-label*='Description']",
            "div[aria-label*='description'][contenteditable]",
            "#description-container #textbox",
        ]
        desc_filled = False
        for attempt in range(3):
            desc_filled = await _fill_and_verify_textbox(page, desc_selectors, full_description, "Description")
            if desc_filled:
                break
            await asyncio.sleep(2)

        # ── STEP 6: SET AUDIENCE (Not made for kids) ──────────────────────────
        logger.info("Setting audience to 'Not made for kids'...")
        for sel in [
            "tp-yt-paper-radio-button[name='VIDEO_MADE_FOR_KIDS_NOT_MADE_FOR_KIDS']",
            "#radioNotMadeForKids",
            "paper-radio-button[name='NOT_MADE_FOR_KIDS']",
        ]:
            try:
                radio = page.locator(sel).first
                if await _safe_is_visible(radio):
                    await _try_click(radio)
                    logger.info("Audience set.")
                    await asyncio.sleep(1)
                    break
            except Exception:
                continue

        # ── STEP 7: CLICK NEXT THROUGH ALL WIZARD STEPS ───────────────────────
        logger.info("Stepping through upload wizard (3 × Next)...")
        for step_num in range(3):
            clicked = False
            for _ in range(5):
                for sel in [
                    "ytcp-button#next-button",
                    "ytcp-button:has-text('Next')",
                    "button#next-button",
                ]:
                    try:
                        btn = page.locator(sel).first
                        if await _safe_is_visible(btn):
                            await _try_click(btn)
                            clicked = True
                            logger.info(f"Clicked Next (step {step_num + 1}/3)")
                            break
                    except Exception:
                        continue
                if clicked:
                    break
                await asyncio.sleep(2)
            await asyncio.sleep(3)

        # ── STEP 8: SCHEDULE OR PUBLISH IMMEDIATELY ───────────────────────────
        scheduled_time_str = pin_data.get("youtube_scheduled_time", "") if pin_data.get("youtube_schedule_enabled", 0) == 1 else ""
        if scheduled_time_str:
            logger.info(f"Setting YouTube schedule: {scheduled_time_str}")
            scheduled = await self._set_schedule(page, scheduled_time_str)
            if not scheduled:
                logger.warning("Schedule setup failed — publishing as Public immediately.")
                scheduled_time_str = ""

        if not scheduled_time_str:
            logger.info("Setting visibility to Public...")
            for sel in [
                "tp-yt-paper-radio-button[name='PUBLIC']",
                "#radioPublic",
                "paper-radio-button[name='PUBLIC']",
            ]:
                try:
                    radio = page.locator(sel).first
                    if await _safe_is_visible(radio):
                        await _try_click(radio)
                        logger.info("Public visibility selected.")
                        await asyncio.sleep(1)
                        break
                except Exception:
                    continue

        # Try to get Video URL
        video_url = ""
        try:
            url_el = page.locator("a.style-scope.ytcp-video-info, ytcp-video-info a").first
            if await _safe_is_visible(url_el):
                video_url = await url_el.get_attribute("href") or ""
                logger.info(f"Detected YouTube URL: {video_url}")
        except Exception:
            pass

        # ── STEP 10: CLICK DONE / PUBLISH / SCHEDULE ─────────────────────────
        logger.info("Clicking final Publish/Schedule/Done button...")
        done_clicked = False
        for sel in [
            "ytcp-button#done-button",
            "ytcp-button:has-text('Schedule')",
            "ytcp-button:has-text('Publish')",
            "ytcp-button:has-text('Save')",
        ]:
            try:
                btn = page.locator(sel).first
                if await _safe_is_visible(btn):
                    await _try_click(btn, force=True)
                    done_clicked = True
                    logger.info(f"Clicked final button via: {sel}")
                    break
            except Exception:
                continue

        if not done_clicked:
            result["error_message"] = "Could not find final Done/Publish/Schedule button."
            logger.error(result["error_message"])
            return result

        logger.info("Publish/Schedule clicked — YouTube will process video in the background.")
        await asyncio.sleep(4)

        result["status"] = "Success"
        result["youtube_url"] = video_url or "https://studio.youtube.com/"
        return result

    async def _set_schedule(self, page: Any, scheduled_time_str: str) -> bool:
        """Configure YouTube's native scheduler."""
        try:
            from datetime import datetime
            sched_dt = datetime.strptime(scheduled_time_str, "%Y-%m-%d %H:%M:%S")
            date_str = sched_dt.strftime("%b %d, %Y")
            time_str = sched_dt.strftime("%I:%M %p")
            logger.info(f"Configuring schedule: {date_str} at {time_str}")

            # Expand Schedule Accordion section first
            expand_btn = None
            for sel in [
                "tp-yt-paper-radio-button#schedule-radio",
                "tp-yt-paper-radio-button[name='SCHEDULE']",
                "#second-container-expand-button",
                "text='Schedule'",
            ]:
                try:
                    loc = page.locator(sel).first
                    if await _safe_is_visible(loc):
                        expand_btn = loc
                        break
                except Exception:
                    continue

            if expand_btn:
                await _try_click(expand_btn)
                logger.info("YouTube Schedule Opened")
                await asyncio.sleep(2)

            # Fill date
            date_filled = False
            date_iso = sched_dt.strftime("%Y-%m-%d")
            for sel in ["ytcp-datepicker input", "input[aria-label*='date']", "input[placeholder*='date']"]:
                try:
                    inp = page.locator(sel).first
                    await inp.wait_for(state="visible", timeout=5000)
                    await inp.click()
                    for val in [date_iso, date_str]:
                        await page.keyboard.press("Control+A")
                        await page.keyboard.press("Backspace")
                        await inp.fill(val)
                        await page.keyboard.press("Enter")
                        await asyncio.sleep(0.5)
                    logger.info("YouTube Date Selected")
                    date_filled = True
                    await asyncio.sleep(1)
                    break
                except Exception:
                    continue

            # Fill time
            time_filled = False
            time_iso = sched_dt.strftime("%H:%M")
            for sel in [
                "input[aria-label*='time']",
                "input[aria-label*='Time']",
                "ytcp-text-dropdown-trigger[aria-label*='time'] input",
                "#time-of-day-trigger input",
                "#time-of-day-container input",
                "ytcp-form-input-container input[type='text']",
            ]:
                try:
                    inp = page.locator(sel).first
                    await inp.wait_for(state="visible", timeout=5000)
                    await inp.click()
                    for val in [time_iso, time_str]:
                        await page.keyboard.press("Control+A")
                        await page.keyboard.press("Backspace")
                        await inp.fill(val)
                        await page.keyboard.press("Enter")
                        await asyncio.sleep(0.5)
                    logger.info("YouTube Time Selected")
                    await page.keyboard.press("Escape")
                    await asyncio.sleep(0.5)
                    time_filled = True
                    await asyncio.sleep(1)
                    break
                except Exception:
                    continue

            if date_filled and time_filled:
                logger.info("YouTube Scheduled Successfully")
                return True
            return False

        except Exception as e:
            logger.warning(f"YouTube schedule error: {e}")
            return False
