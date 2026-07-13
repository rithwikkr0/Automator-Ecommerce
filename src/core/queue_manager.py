import os
import time
import json
import random
import logging
import asyncio
import threading
import requests
import hashlib
from datetime import datetime
from typing import List, Dict, Any
from playwright.async_api import async_playwright
from src.database.db_manager import DBManager
from src.core.crypt_utils import mask_string
from src.core.db_backup import perform_db_backup
from src.core.scheduler import PostingScheduler
from src.plugins.sources.amazon import AmazonSourcePlugin
from src.plugins.destinations.pinterest import PinterestDestinationPlugin
from src.plugins.destinations.instagram import InstagramDestinationPlugin
from src.plugins.destinations.youtube import YoutubeDestinationPlugin
from src.plugins.affiliate.providers import DirectFormatter, SiteStripeScraper, PAAPIClient
from src.plugins.ai.providers import GeminiProvider, OpenAIProvider, OllamaProvider
from src.downloader.image_downloader import download_raw_image, process_product_image, download_image_to_path
from src.downloader.pin_designer import generate_dynamic_pin
from src.downloader.reel_designer import create_instagram_reel
from src.downloader.multi_reel_engine import create_all_reels

logger = logging.getLogger("AmazonPinterestBot")

class QueueManager:
    def __init__(self):
        self.db = DBManager()
        self.scheduler = PostingScheduler()
        
        # Thread controls
        self.publish_thread = None
        self.is_publishing = False
        self.publish_stop_event = threading.Event()
        self.publish_pause_event = threading.Event()
        self.publish_pause_event.set()  # Unblocked by default
        
        self.internet_connected = True
        self._start_connectivity_monitor()
        
        # Log callbacks
        self.log_callback = None
        self.progress_callback = None

    def set_callbacks(self, log_cb=None, progress_cb=None):
        self.log_callback = log_cb
        self.progress_callback = progress_cb

    def _log(self, msg: str, level="INFO"):
        logger.log(getattr(logging, level), msg)
        self.db.add_log(level, "QueueManager", msg)
        if self.log_callback:
            self.log_callback(f"[{datetime.now().strftime('%H:%M:%S')}] {level}: {msg}")

    # --- CONNECTIVITY MONITOR ---
    def _start_connectivity_monitor(self):
        def monitor():
            while True:
                try:
                    res = requests.get("https://www.google.com", timeout=5)
                    connected = res.status_code == 200
                except Exception:
                    connected = False
                
                if connected != self.internet_connected:
                    self.internet_connected = connected
                    if not connected:
                        self._log("Internet connection lost. Pausing publishing operations...", "WARNING")
                        self.publish_pause_event.clear()  # Block
                    else:
                        self._log("Internet connection restored. Resuming publishing operations...", "INFO")
                        self.publish_pause_event.set()    # Unblock
                        
                time.sleep(10)
        t = threading.Thread(target=monitor, daemon=True)
        t.start()

    # --- PLAYWRIGHT HELPERS ---
    def _get_browser_args(self, profile: str, browser_type: str) -> dict:
        args = {
            "headless": self.db.get_setting(profile, "headless_mode", "False") == "True",
            "slow_mo": 50,
            # Anti-detection args — prevents Google/Instagram from blocking automation
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-popup-blocking",
                "--start-maximized",
            ]
        }
        if browser_type.lower() == "chrome":
            args["channel"] = "chrome"
        elif browser_type.lower() == "microsoft edge":
            args["channel"] = "msedge"
        return args

    def _unlock_chrome_if_needed(self, browser_choice: str):
        """Forces termination of ALL browser processes (Chrome + Edge) to release profile locks."""
        import subprocess
        # Always kill both Chrome and Edge including ALL child processes (/T)
        for exe in ["chrome.exe", "msedge.exe"]:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/IM", exe],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        logger.info("Terminated all chrome.exe and msedge.exe processes to release profile locks.")
        time.sleep(3)  # Wait for OS to fully release file locks

    def _get_junction_profile_dir(self, profile: str, real_user_data_dir: str) -> str:
        """
        Creates a Windows directory junction under profiles pointing to real_user_data_dir.
        This bypasses Playwright's 'DevTools remote debugging requires a non-default data directory' restriction.
        """
        import subprocess
        # Target junction path under profiles
        junction_dir = os.path.abspath(f"profiles/chrome_link_{profile}").replace("\\", "/")
        
        # If it already exists, verify or remove it
        if os.path.exists(junction_dir):
            try:
                # Remove junction link
                if os.path.isdir(junction_dir):
                    os.rmdir(junction_dir)
                else:
                    os.remove(junction_dir)
            except Exception:
                pass
                
        # Create junction using cmd mklink /j
        try:
            real_path = os.path.normpath(real_user_data_dir)
            junction_path = os.path.normpath(junction_dir)
            subprocess.run(
                ["cmd.exe", "/c", "mklink", "/j", junction_path, real_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            logger.info(f"Created directory junction link: {junction_path} -> {real_path}")
            return junction_dir
        except Exception as e:
            logger.error(f"Failed to create directory junction: {e}")
            return real_user_data_dir

    def _get_profile_and_args(self, profile: str, default_dir: str) -> tuple:
        """
        Parses custom_browser_profile_path settings.
        Returns: (user_data_dir, list_of_extra_playwright_args)
        If path ends in a profile folder (e.g. Profile 1), returns parent and --profile-directory.
        """
        custom_path = self.db.get_setting(profile, "custom_browser_profile_path", "")
        if not custom_path:
            return default_dir, []

        custom_path = os.path.normpath(custom_path).replace("\\", "/")
        if not os.path.exists(custom_path):
            logger.warning(f"Configured custom profile path does not exist: {custom_path}. Using fallback.")
            return default_dir, []

        basename = os.path.basename(custom_path)
        parent = os.path.dirname(custom_path)

        if basename.lower() == "default" or basename.lower().startswith("profile"):
            junction_parent = self._get_junction_profile_dir(profile, parent)
            logger.info(f"Using local custom Chrome profile via junction: dir={junction_parent} | profile={basename}")
            return junction_parent, [f"--profile-directory={basename}"]
        else:
            junction_path = self._get_junction_profile_dir(profile, custom_path)
            logger.info(f"Using local custom Chrome profile dir via junction: {junction_path}")
            return junction_path, []

    def _calculate_next_schedule_time(self, profile: str) -> str:
        """
        Calculates the next available future schedule slot based on scheduler intervals.
        Avoids overlapping slots by checking existing queue items' scheduled times.
        """
        from datetime import datetime, timedelta
        
        # Get configured interval delay in minutes
        mode = self.db.get_setting(profile, "scheduler_mode", "Custom")
        interval_minutes = 60 # Default hourly
        if mode == "Hourly":
            interval_minutes = 60
        elif mode == "Every 2 hours":
            interval_minutes = 120
        elif mode == "Every 3 hours":
            interval_minutes = 180
        elif mode == "Every 6 hours":
            interval_minutes = 360
        elif mode == "Daily":
            interval_minutes = 1440
        else: # Custom min/max interval
            try:
                min_m = int(self.db.get_setting(profile, "posting_interval_min", "45"))
                max_m = int(self.db.get_setting(profile, "posting_interval_max", "80"))
                interval_minutes = random.randint(min_m, max_m)
            except:
                interval_minutes = random.randint(45, 80)

        now = datetime.now()
        
        # Query database to find the maximum scheduled_time that is in the future
        with self.db._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT scheduled_time FROM queue WHERE scheduled_time IS NOT NULL AND scheduled_time != '' AND status != 'Failed' ORDER BY scheduled_time DESC LIMIT 1"
            )
            row = cursor.fetchone()
            
        if row and row[0]:
            try:
                last_sched = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
                if last_sched > now:
                    next_time = last_sched + timedelta(minutes=interval_minutes)
                    return next_time.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                pass
                
        # Fallback/Start slot: now + interval_minutes
        return (now + timedelta(minutes=interval_minutes)).strftime("%Y-%m-%d %H:%M:%S")

    # --- IMPORT WORKER (Cart Scraping) ---
    def start_import_job(self, job_id: int, url_list: List[str] = None):
        """Launches background import runner."""
        t = threading.Thread(target=self._run_import, args=(job_id, url_list), daemon=True)
        t.start()

    def _run_import(self, job_id: int, url_list: List[str] = None):
        asyncio.run(self._async_run_import(job_id, url_list))

    async def _async_run_import(self, job_id: int, url_list: List[str] = None):
        job = self.db.get_job(job_id)
        if not job:
            return
            
        profile = job["profile"]
        self.db.update_job_status(job_id, "Running")
        self._log(f"Starting Scraper Import for Job '{job['name']}' in Profile '{profile}'")

        marketplace = self.db.get_setting(profile, "amazon_marketplace", "amazon.in")
        browser_choice = self.db.get_setting(profile, "browser_type", "Chromium")
        
        async with async_playwright() as p:
            self._unlock_chrome_if_needed(browser_choice)
            
            fallback_dir = f"c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/profiles/amazon_{profile}"
            profile_dir, extra_args = self._get_profile_and_args(profile, fallback_dir)

            browser_args = self._get_browser_args(profile, browser_choice)
            if extra_args:
                if "args" not in browser_args:
                    browser_args["args"] = []
                browser_args["args"].extend(extra_args)
            
            logger.info(f"Launching Playwright with user profile: {profile_dir} | args: {browser_args.get('args')}")
            launch_func = getattr(p, browser_choice.lower().replace("microsoft edge", "chromium").replace("chrome", "chromium"))
            
            try:
                context = await launch_func.launch_persistent_context(
                    user_data_dir=profile_dir,
                    **browser_args
                )
                page = await context.new_page()
            except Exception as e:
                self._log(f"Failed to launch browser for import: {e}", "ERROR")
                self.db.update_job_status(job_id, "Idle")
                return

            amazon_scraper = AmazonSourcePlugin(marketplace)
            
            # Scrape products
            raw_products = []
            if url_list:
                # Custom URLs list scraper
                for url in url_list:
                    try:
                        details = await amazon_scraper.scrape_product_details(page, url)
                        if details and details.get("asin"):
                            raw_products.append(details)
                    except Exception as e:
                        self._log(f"Failed scraping URL {url}: {e}", "ERROR")
            else:
                # Import Cart scraper
                try:
                    raw_products = await amazon_scraper.extract_cart_items(page)
                except Exception as e:
                    self._log(f"Failed scraping Amazon Cart: {e}", "ERROR")
                    
            try:
                await context.close()
            except Exception:
                pass

            # Smart Cart Sync Logic
            smart_sync = self.db.get_setting(profile, "smart_cart_sync", "True") == "True"
            
            new_count = 0
            updated_count = 0
            skipped_count = 0
            dup_prevented_count = 0
            total_items = len(raw_products)
            
            for item in raw_products:
                asin = item["asin"]
                
                # Fetch details if missing
                if "price" not in item or item.get("price") == 0.0:
                    async with async_playwright() as p2:
                        ctx2 = await launch_func.launch_persistent_context(user_data_dir=profile_dir, **browser_args)
                        pg2 = await ctx2.new_page()
                        detailed_item = await amazon_scraper.scrape_product_details(pg2, item["original_url"])
                        if detailed_item:
                            item.update(detailed_item)
                        try:
                            await ctx2.close()
                        except Exception:
                            pass
                            
                # Calculate product hash
                raw_str = f"{item.get('marketplace','')}|{item.get('title','')}|{item.get('brand','')}|{item.get('price',0.0)}|{item.get('discount',0.0)}|{item.get('availability','')}|{item.get('image_url','')}"
                p_hash = hashlib.sha256(raw_str.encode('utf-8')).hexdigest()
                
                # Retrieve existing product details
                existing_product = self.db.get_product(asin)
                has_active = self.db.has_active_queue_item(asin)
                
                # Set up target destinations based on active settings
                pub_mode = self.db.get_setting(profile, "publishing_mode", "All Platforms")
                dests = []
                if pub_mode == "Pinterest only":
                    dests = ["Pinterest"]
                elif pub_mode == "Instagram only":
                    dests = ["Instagram"]
                elif pub_mode == "YouTube only":
                    dests = ["YouTube"]
                elif pub_mode == "Pinterest & Instagram":
                    dests = ["Pinterest", "Instagram"]
                else: # "All Platforms"
                    dests = ["Pinterest", "Instagram", "YouTube"]
                
                dest_str = json.dumps(dests)
                
                if smart_sync and existing_product:
                    old_hash = existing_product.get("product_hash")
                    
                    if old_hash == p_hash:
                        # [SKIPPED] No changes detected
                        if has_active:
                            self._log(f"[DUPLICATE PREVENTED] ASIN {asin} already exists in active queue.", "INFO")
                            dup_prevented_count += 1
                        else:
                            # Try to find and reuse existing assets
                            existing_assets = self.db.get_existing_product_assets(asin)
                            if existing_assets and existing_assets.get("image_path") and os.path.exists(existing_assets.get("image_path")):
                                new_id = self.db.add_reused_assets_to_queue(job_id, asin, existing_assets, status="Approved")
                                slot = self._calculate_next_schedule_time(profile)
                                self.db.update_queue_item(new_id, {
                                    "scheduled_time": slot,
                                    "pinterest_schedule_enabled": 1,
                                    "pinterest_scheduled_time": slot,
                                    "instagram_schedule_enabled": 1,
                                    "instagram_scheduled_time": slot,
                                    "youtube_schedule_enabled": 1,
                                    "youtube_scheduled_time": slot,
                                    "published_platforms": dest_str,
                                    "pinterest_status": "Pending",
                                    "instagram_status": "Pending",
                                    "youtube_status": "Pending"
                                })
                                self._log(f"[SKIPPED] ASIN {asin} already imported (No Changes). Reused existing assets and scheduled next slot.", "INFO")
                                skipped_count += 1
                            else:
                                self.db.add_product(item, p_hash)
                                self.db.add_to_queue(job_id, asin, status="Pending")
                                self.db.update_queue_item(self.db.get_job_queue(job_id)[-1]["id"], {"published_platforms": dest_str})
                                self._log(f"[NEW] ASIN {asin} (Asset files missing, queued for generation).", "INFO")
                                new_count += 1
                    else:
                        # [UPDATED] Product details changed
                        self.db.add_product(item, p_hash)
                        self._log(f"[UPDATED] ASIN {asin} changed: Price/Title/Discount/Availability updated. Queued for assets regeneration.", "INFO")
                        
                        if has_active:
                            queue_items = self.db.get_job_queue(job_id)
                            matching = [q for q in queue_items if q["asin"] == asin and q["status"] in ('Pending', 'Approved', 'Running', 'Completed', 'Published')]
                            if matching:
                                self.db.update_queue_item(matching[0]["id"], {
                                    "status": "Pending",
                                    "attempts": 0,
                                    "processed_at": None,
                                    "error_message": None,
                                    "published_platforms": dest_str,
                                    "pinterest_status": "Pending",
                                    "instagram_status": "Pending",
                                    "youtube_status": "Pending"
                                })
                        else:
                            self.db.add_to_queue(job_id, asin, status="Pending")
                            self.db.update_queue_item(self.db.get_job_queue(job_id)[-1]["id"], {"published_platforms": dest_str})
                        updated_count += 1
                else:
                    self.db.add_product(item, p_hash)
                    
                    if has_active and smart_sync:
                        self._log(f"[DUPLICATE PREVENTED] ASIN {asin} already in queue.", "INFO")
                        dup_prevented_count += 1
                    else:
                        self.db.add_to_queue(job_id, asin, status="Pending")
                        self.db.update_queue_item(self.db.get_job_queue(job_id)[-1]["id"], {"published_platforms": dest_str})
                        self._log(f"[NEW] ASIN {asin} imported and added to queue.", "INFO")
                        new_count += 1
                        
            # Save sync counters to settings
            total_imp = int(self.db.get_setting(profile, "smart_imported_count", "0")) + new_count + updated_count
            total_skip = int(self.db.get_setting(profile, "smart_skipped_count", "0")) + skipped_count
            total_upd = int(self.db.get_setting(profile, "smart_updated_count", "0")) + updated_count
            total_dup = int(self.db.get_setting(profile, "smart_duplicates_count", "0")) + dup_prevented_count
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            self.db.set_setting(profile, "smart_imported_count", str(total_imp))
            self.db.set_setting(profile, "smart_skipped_count", str(total_skip))
            self.db.set_setting(profile, "smart_updated_count", str(total_upd))
            self.db.set_setting(profile, "smart_duplicates_count", str(total_dup))
            self.db.set_setting(profile, "smart_last_sync_time", now_str)

            self._log(f"--- Import Sync Summary ---")
            self._log(f"New Products: {new_count}")
            self._log(f"Updated Products: {updated_count}")
            self._log(f"Skipped (Already Imported): {skipped_count}")
            self._log(f"Duplicate Queue Items Prevented: {dup_prevented_count}")
            self._log(f"Queue Added: {new_count + updated_count + skipped_count}")
            self._log(f"Total Cart Items Scanned: {total_items}")
            self._log(f"---------------------------")
            
            self.db.update_job_status(job_id, "Idle")

    # --- ASSETS GENERATOR WORKER ---
    def start_assets_generation(self, job_id: int):
        t = threading.Thread(target=self._run_assets_generation, args=(job_id,), daemon=True)
        t.start()

    def _run_assets_generation(self, job_id: int):
        asyncio.run(self._async_run_assets(job_id))

    async def _async_run_assets(self, job_id: int):
        job = self.db.get_job(job_id)
        if not job:
            return
        profile = job["profile"]
        self._log(f"Starting Asset Generation for Job '{job['name']}'")

        queue_items = self.db.get_job_queue(job_id)
        pending_items = [q for q in queue_items if q["status"] == "Pending"]
        
        if not pending_items:
            self._log("No pending assets to generate.")
            return

        # Pluggable affiliate loader
        affiliate_choice = self.db.get_setting(profile, "affiliate_provider", "Direct Formatter")
        aff_provider = DirectFormatter()
        if affiliate_choice == "SiteStripe Scraper":
            aff_provider = SiteStripeScraper()
        elif affiliate_choice == "PAAPIClient":
            aff_provider = PAAPIClient()

        # Pluggable AI loader
        ai_choice = self.db.get_setting(profile, "ai_provider", "Gemini")
        ai_provider = GeminiProvider()
        if ai_choice == "OpenAI":
            ai_provider = OpenAIProvider()
        elif ai_choice == "Ollama":
            ai_provider = OllamaProvider()

        # Generate Affiliate details, download images and write text
        for item in pending_items:
            queue_id = item["id"]
            asin = item["asin"]
            product = self.db.get_product(asin)
            
            self._log(f"Generating assets for ASIN: {asin}")
            
            # 1. Rotate Affiliate Tracking IDs
            associate_ids = json.loads(self.db.get_setting(profile, "amazon_associate_ids", "[]"))
            tracking_id = random.choice(associate_ids) if associate_ids else "affiliate-id-21"
            
            # Create affiliate link
            aff_url = aff_provider.generate_link(product, tracking_id)
            
            # 2. Setup output folder structure & files
            dest_dir = f"c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/downloads/processed/{asin}"
            os.makedirs(dest_dir, exist_ok=True)
            
            pin_path = os.path.join(dest_dir, "pin.jpg")
            reel_path = os.path.join(dest_dir, "reel.mp4")
            narration_path = os.path.join(dest_dir, "narration.mp3")
            caption_path = os.path.join(dest_dir, "Caption.txt")
            metadata_path = os.path.join(dest_dir, "metadata.json")
            logs_path = os.path.join(dest_dir, "Logs.txt")

            with open(logs_path, "w", encoding="utf-8") as lf:
                lf.write(f"[{datetime.now()}] Asset generation started for ASIN {asin}\n")

            # Download up to 4 images
            image_urls = [product.get("image_url")]
            other_imgs_str = product.get("raw_metadata")
            try:
                raw_meta = json.loads(other_imgs_str) if other_imgs_str else {}
                other_imgs = raw_meta.get("other_images", [])
                if other_imgs:
                    image_urls.extend(other_imgs)
            except Exception:
                pass
            
            # Deduplicate: Amazon returns same image at multiple sizes (e.g. _SX679_, _SX522_)
            # Strip size suffix to get the base URL for comparison, always pick highest-res variant
            import re as _re
            def _base_url(url):
                """Strips Amazon image size suffix for deduplication."""
                return _re.sub(r'\._[A-Z0-9_,]+\.', '.', url) if url else url

            seen_bases = set()
            unique_urls = []
            for u in image_urls:
                if not u:
                    continue
                base = _base_url(u)
                if base not in seen_bases:
                    seen_bases.add(base)
                    # Upgrade to highest-res variant by removing size suffix
                    high_res = _re.sub(r'\._[A-Z0-9_,]+\.', '.', u)
                    unique_urls.append(high_res)

            image_urls = unique_urls[:4]
            self._log(f"Unique product image URLs for ASIN {asin}: {len(image_urls)}")

            downloaded_paths = []
            for idx, url in enumerate(image_urls):
                target_img_path = os.path.join(dest_dir, f"image{idx+1}.jpg")
                self._log(f"Downloading image {idx+1} for ASIN {asin}: {url}")
                success_dl = download_image_to_path(url, target_img_path)
                if success_dl:
                    downloaded_paths.append(target_img_path)
                    with open(logs_path, "a", encoding="utf-8") as lf:
                        lf.write(f"[{datetime.now()}] Downloaded image {idx+1}: {target_img_path}\n")

            if not downloaded_paths:
                self._log(f"No product images could be downloaded for ASIN {asin}.", "ERROR")
                self.db.update_queue_item(queue_id, {"status": "Failed", "error_message": "No product images found."})
                continue
            
            # 3. Query AI Generator for Pin copywriting
            prompt_template = self.db.get_setting(profile, "prompt_template", "Write vertical SEO pin details.")
            prompt = f"Product title: {product['title']}\nPrice: {product['price']}\nCategory: {product['category']}\n{prompt_template}\nStrictly output raw JSON matching keys: title, description, keywords (primary keyword, secondary keywords, long-tail keywords, related search phrases separated by commas), hashtags (8-15 highly relevant SEO hashtags), cta, alt_text, board"
            
            ai_key = ""
            if ai_choice == "Gemini":
                ai_key = self.db.get_setting(profile, "gemini_api_key", "", is_encrypted=1)
            else:
                ai_key = self.db.get_setting(profile, "openai_api_key", "", is_encrypted=1)
                
            model_name = self.db.get_setting(profile, "ai_model", "gemini-2.5-flash")
            api_base = self.db.get_setting(profile, "openai_api_base", "https://api.openai.com/v1")
            
            pin_data = {
                "title": product.get("title")[:100],
                "description": "Premium quality product details.",
                "keywords": "affiliate, products, deals, shopping, must have, buy online, best price, reviews",
                "hashtags": "#product #shopping #deals #musthave #trending #bestseller #amazonfinds #buyitnow",
                "cta": "Buy now!",
                "alt_text": product.get("title")[:100],
                "board": self.db.get_setting(profile, "default_board", "Affiliate Products")
            }
            
            try:
                ai_output = ai_provider.generate_content(prompt, ai_key, model_name, api_base)
                if ai_output:
                    pin_data.update(ai_output)
            except Exception as e:
                self._log(f"AI content generation failed: {e}. Reverting to fallback templates.", "WARNING")
                
            with open(metadata_path, "w", encoding="utf-8") as mf:
                json.dump(pin_data, mf, indent=4)
            
            full_caption = f"{pin_data.get('description','')}\n\n{pin_data.get('cta','')}\n\nSearch Terms: {pin_data.get('keywords','')}\n\n{pin_data.get('hashtags','')}".strip()
            with open(caption_path, "w", encoding="utf-8") as cf:
                cf.write(full_caption)

            # Generate Dynamic Pin
            marketplace = self.db.get_setting(profile, "amazon_marketplace", "amazon.in")
            badge_style = self.db.get_setting(profile, "price_badge_style", "Rounded")
            rating = product.get("rating", 4.5) or 4.5
            discount = product.get("discount", 0.0) or 0.0
            category = product.get("category", "General") or "General"
            
            with open(logs_path, "a", encoding="utf-8") as lf:
                lf.write(f"[{datetime.now()}] Generating custom dynamic Pinterest Pin...\n")
                
            generate_dynamic_pin(
                downloaded_paths,
                pin_data.get("title", ""),
                product.get("price", 0.0),
                rating,
                discount,
                category,
                marketplace,
                badge_style,
                pin_path
            )

            # Get background music track setting
            music_setting_key = "music_tech"
            cat_l = category.lower()
            if "tech" in cat_l or "electronics" in cat_l: music_setting_key = "music_tech"
            elif "fashion" in cat_l or "apparel" in cat_l: music_setting_key = "music_fashion"
            elif "home" in cat_l or "decor" in cat_l: music_setting_key = "music_home"
            elif "kitchen" in cat_l or "cook" in cat_l: music_setting_key = "music_kitchen"
            elif "beauty" in cat_l or "cosmetics" in cat_l: music_setting_key = "music_beauty"
            elif "fitness" in cat_l or "sport" in cat_l: music_setting_key = "music_fitness"
            
            music_path = self.db.get_setting(profile, music_setting_key, "")
            
            keywords_list = [k.strip() for k in pin_data.get("keywords", "").split(",") if k.strip()]
            features = keywords_list[:3] if keywords_list else ["Premium Quality", "Best Price", "Top Rated"]

            def reel_progress(status_text, percent):
                self._log(f"{status_text} {percent}%")
                with open(logs_path, "a", encoding="utf-8") as lf:
                    lf.write(f"[{datetime.now()}] {status_text} {percent}%\n")

            with open(logs_path, "a", encoding="utf-8") as lf:
                lf.write(f"[{datetime.now()}] Generating AI-narrated multi-duration reels (15s / 30s / 60s)...\n")

            # Retrieve AI settings for narration script generation
            ai_provider_name = self.db.get_setting(profile, "ai_provider", "Gemini")
            ai_key_for_reel   = self.db.get_setting(profile, ai_provider_name.lower() + "_api_key", "")
            reel_model_name   = self.db.get_setting(profile, "ai_model", "gemini-2.5-flash")
            reel_api_base     = self.db.get_setting(profile, "openai_api_base", "")

            ai_provider_for_reel = None
            if ai_provider_name == "Gemini":
                ai_provider_for_reel = GeminiProvider()
            elif ai_provider_name == "OpenAI":
                ai_provider_for_reel = OpenAIProvider()
            elif ai_provider_name == "Ollama":
                ai_provider_for_reel = OllamaProvider()

            reel_results = create_all_reels(
                img_paths=downloaded_paths,
                product={
                    **product,
                    "title": pin_data.get("title", product.get("title", "")),
                    "features": features,
                },
                music_path=music_path,
                output_folder=os.path.dirname(reel_path),
                ai_provider=ai_provider_for_reel,
                api_key=ai_key_for_reel,
                model_name=reel_model_name,
                api_base=reel_api_base,
                badge_style=badge_style,
                marketplace=marketplace,
                progress_callback=reel_progress,
            )

            # Use the 30s reel as primary (existing reel_path column)
            generated_reel = reel_results.get("reel30") or reel_results.get("reel15") or reel_path
            if generated_reel and os.path.isfile(generated_reel):
                reel_path = generated_reel

            with open(logs_path, "a", encoding="utf-8") as lf:
                r15 = '✓' if reel_results.get('reel15') else '✗'
                r30 = '✓' if reel_results.get('reel30') else '✗'
                r60 = '✓' if reel_results.get('reel60') else '✗'
                lf.write(f"[{datetime.now()}] Reels: 15s={r15} 30s={r30} 60s={r60}\n")
            
            with open(logs_path, "a", encoding="utf-8") as lf:
                lf.write(f"[{datetime.now()}] Asset generation rendering complete. Updating queue tables...\n")

            # 5. Save to Database
            posting_mode = self.db.get_setting(profile, "posting_mode", "Manual Review")
            next_status = "Pending Review" if posting_mode == "Manual Review" else "Approved"
            
            pub_mode = self.db.get_setting(profile, "publishing_mode", "All Platforms")
            dests = []
            if pub_mode == "Pinterest only":
                dests = ["Pinterest"]
            elif pub_mode == "Instagram only":
                dests = ["Instagram"]
            elif pub_mode == "YouTube only":
                dests = ["YouTube"]
            elif pub_mode == "Pinterest & Instagram":
                dests = ["Pinterest", "Instagram"]
            else: # "All Platforms"
                dests = ["Pinterest", "Instagram", "YouTube"]
                
            slot = self._calculate_next_schedule_time(profile)
            self.db.update_queue_item(queue_id, {
                "affiliate_url": aff_url,
                "pin_title": pin_data.get("title"),
                "pin_description": pin_data.get("description"),
                "pin_keywords": pin_data.get("keywords"),
                "pin_hashtags": pin_data.get("hashtags"),
                "pin_cta": pin_data.get("cta"),
                "pin_alt_text": pin_data.get("alt_text"),
                "board": pin_data.get("board"),
                "image_path": pin_path,
                "reel_path": reel_path,
                "published_platforms": json.dumps(dests),
                "instagram_status": "Pending",
                "pinterest_status": "Pending",
                "youtube_status": "Pending",
                "scheduled_time": slot,
                "pinterest_schedule_enabled": 1,
                "pinterest_scheduled_time": slot,
                "instagram_schedule_enabled": 1,
                "instagram_scheduled_time": slot,
                "youtube_schedule_enabled": 1,
                "youtube_scheduled_time": slot,
                "status": next_status
            })
            
            self._log(f"Assets generated for ASIN {asin}. Ready state: {next_status}")

    # --- PUBLISHER SCHEDULER LOOP ---
    def start_publisher_loop(self):
        if self.is_publishing:
            return
        
        self.is_publishing = True
        self.publish_stop_event.clear()
        self.publish_pause_event.set()
        
        self.publish_thread = threading.Thread(target=self._publisher_loop_runner, daemon=True)
        self.publish_thread.start()
        self._log("Publisher Loop daemon thread started.")

    def stop_publisher_loop(self):
        self.publish_stop_event.set()
        self.publish_pause_event.set()  # Release if blocked
        self.is_publishing = False
        self._log("Publisher Loop thread shutdown requested.")

    def pause_publishing(self):
        self.publish_pause_event.clear()
        self._log("Publishing queue paused.")

    def resume_publishing(self):
        self.publish_pause_event.set()
        self._log("Publishing queue resumed.")

    def retry_failed_items(self):
        """Public method: reset all Failed queue items so they can be retried without regenerating assets."""
        profile = self.db.get_active_profile()
        count = self.db.retry_failed_items(profile)
        self._log(f"Retrying Failed Items: reset {count} failed item(s) back to Approved.")
        return count

    def _publisher_loop_runner(self):
        asyncio.run(self._async_publisher_loop())

    async def _async_publisher_loop(self):
        # On startup: reset any items stuck in Running (e.g. from a previous crash)
        profile_init = self.db.get_active_profile()
        self.db.reset_stale_running_items(profile_init)
        self._log("Queue Manager: stale Running items reset. Ready to process queue sequentially.")
        
        async with async_playwright() as p:
            unified_context = None
            
            while not self.publish_stop_event.is_set():
                # 1. Handle UI manual pauses & connection losses
                self.publish_pause_event.wait()
                
                # 2. Get active profile
                profile = self.db.get_active_profile()
                
                # 3. Find NEXT item in strict sequential order (lowest ID first)
                item = self.db.get_next_publish_item(profile)
                if not item:
                    # Queue is empty or no approved items — close unified browser context if open, then wait
                    if unified_context:
                        try:
                            await unified_context.close()
                            self._log("Queue Finished — closing unified browser session.")
                        except Exception:
                            pass
                        unified_context = None
                    self._log("Queue Finished — no more items to publish. Waiting for new approvals...")
                    time.sleep(30)
                    continue
                    
                queue_id = item["id"]
                asin     = item["asin"]
    
                dests = []
                try:
                    dests = json.loads(item.get("published_platforms", '["Pinterest"]'))
                except Exception:
                    dests = ["Pinterest"]
                if not dests:
                    dests = ["Pinterest"]
                
                # 4. Check scheduler working hours & limits (only for live platforms like Pinterest)
                has_live_posts = "Pinterest" in dests
                if has_live_posts:
                    can_post, reason = self.scheduler.can_post_now(profile)
                    if not can_post:
                        self._log(f"Scheduler blocked posting for queue ID {queue_id}: {reason}. Sleep 5 minutes...", "WARNING")
                        time.sleep(300)
                        continue
                    
                self._log(f"Processing publish queue item ID {queue_id} (ASIN: {asin})")
                
                # 5. Determine accounts rotation
                browser_choice = self.db.get_setting(profile, "browser_type", "Chromium")
                browser_args = self._get_browser_args(profile, browser_choice)
                
                self.db.update_queue_item(queue_id, {"status": "Running"})
                start_time = time.time()
    
                success = True
                error_message_list = []
                
                pin_url = ""
                insta_url = ""
                youtube_url = ""
                pinterest_acc = ""
                instagram_acc = ""
                youtube_acc = ""
    
                custom_path = self.db.get_setting(profile, "custom_browser_profile_path", "")
                use_unified_browser = False
                if custom_path and os.path.exists(custom_path):
                    use_unified_browser = True
    
                # Check if the existing context is still valid/alive
                if use_unified_browser and unified_context:
                    try:
                        # Dummy call to verify context is alive
                        _ = unified_context.pages
                    except Exception:
                        unified_context = None
                        self._log("Existing browser context died — will launch a new one.", "WARNING")
    
                # Try to launch unified context once if configured and not already open
                if use_unified_browser and not unified_context:
                    self._unlock_chrome_if_needed(browser_choice)
                    profile_dir, extra_args = self._get_profile_and_args(profile, "")
                    dest_args = self._get_browser_args(profile, browser_choice)
                    if extra_args:
                        if "args" not in dest_args:
                            dest_args["args"] = []
                        dest_args["args"].extend(extra_args)
                    
                    launch_func = getattr(p, browser_choice.lower().replace("microsoft edge", "chromium").replace("chrome", "chromium"))
                    try:
                        self._log(f"Launching unified browser session: {profile_dir}")
                        unified_context = await launch_func.launch_persistent_context(user_data_dir=profile_dir, **dest_args)
                    except Exception as e:
                        self._log(f"Failed to launch unified browser: {e}. Falling back to separate instances.", "WARNING")
                        use_unified_browser = False
    
                try:
                    # 1. Pinterest Destination
                    if "Pinterest" in dests and item.get("pinterest_status", "Pending") != "Success":
                        self._log(f"Publishing to Pinterest for ASIN: {asin}")
                        accounts = json.loads(self.db.get_setting(profile, "pinterest_accounts", "[]"))
                        pinterest_acc = random.choice(accounts) if accounts else "Account 1"
                        
                        if use_unified_browser and unified_context:
                            page = None
                            try:
                                page = await unified_context.new_page()
                                publisher = PinterestDestinationPlugin()
                                res = await publisher.publish_pin(page, item)
                                if res["status"] == "Success":
                                    pin_url = res["pinterest_url"]
                                    self.db.update_queue_item(queue_id, {"pinterest_status": "Success"})
                                    self._log(f"Pinterest Pin published successfully! URL: {pin_url}")
                                else:
                                    success = False
                                    error_message_list.append(f"Pinterest: {res['error_message']}")
                                    self.db.update_queue_item(queue_id, {"pinterest_status": "Failed"})
                            except Exception as e:
                                success = False
                                error_message_list.append(f"Pinterest execution failed: {e}")
                                self.db.update_queue_item(queue_id, {"pinterest_status": "Failed"})
                            finally:
                                # Do not close the tabs; keep them open as requested
                                pass
                        else:
                            # Fallback to separate launch
                            self._unlock_chrome_if_needed(browser_choice)
                            fallback_dir = f"c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/profiles/pinterest_{pinterest_acc.replace(' ', '_').lower()}"
                            profile_dir, extra_args = self._get_profile_and_args(profile, fallback_dir)
                            dest_args = self._get_browser_args(profile, browser_choice)
                            if extra_args:
                                if "args" not in dest_args:
                                    dest_args["args"] = []
                                dest_args["args"].extend(extra_args)
                            launch_func = getattr(p, browser_choice.lower().replace("microsoft edge", "chromium").replace("chrome", "chromium"))
                            try:
                                context = await launch_func.launch_persistent_context(user_data_dir=profile_dir, **dest_args)
                                page = await context.new_page()
                                publisher = PinterestDestinationPlugin()
                                res = await publisher.publish_pin(page, item)
                                if res["status"] == "Success":
                                    pin_url = res["pinterest_url"]
                                    self.db.update_queue_item(queue_id, {"pinterest_status": "Success"})
                                else:
                                    success = False
                                    error_message_list.append(f"Pinterest: {res['error_message']}")
                                    self.db.update_queue_item(queue_id, {"pinterest_status": "Failed"})
                                await context.close()
                            except Exception as e:
                                success = False
                                error_message_list.append(f"Pinterest browser execution failed: {e}")
                                self.db.update_queue_item(queue_id, {"pinterest_status": "Failed"})

                    # 2. Instagram Reels Destination
                    if "Instagram" in dests and item.get("instagram_status", "Pending") != "Success":
                        self._log(f"Publishing to Instagram Reels for ASIN: {asin}")
                        ig_accounts = json.loads(self.db.get_setting(profile, "instagram_accounts", "[]"))
                        instagram_acc = random.choice(ig_accounts) if ig_accounts else "Insta_Account_1"
                        
                        if use_unified_browser and unified_context:
                            page = None
                            try:
                                page = await unified_context.new_page()
                                publisher = InstagramDestinationPlugin()
                                res = await publisher.publish_pin(page, item)
                                if res["status"] == "Success":
                                    insta_url = res["instagram_url"]
                                    self.db.update_queue_item(queue_id, {"instagram_status": "Success"})
                                    self._log(f"Instagram Reel published successfully! URL: {insta_url}")
                                else:
                                    success = False
                                    error_message_list.append(f"Instagram: {res['error_message']}")
                                    self.db.update_queue_item(queue_id, {"instagram_status": "Failed"})
                            except Exception as e:
                                success = False
                                error_message_list.append(f"Instagram execution failed: {e}")
                                self.db.update_queue_item(queue_id, {"instagram_status": "Failed"})
                            finally:
                                # Do not close the tabs; keep them open as requested
                                pass
                        else:
                            # Fallback to separate launch
                            self._unlock_chrome_if_needed(browser_choice)
                            fallback_dir = f"c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/profiles/instagram_{instagram_acc.replace(' ', '_').lower()}"
                            profile_dir, extra_args = self._get_profile_and_args(profile, fallback_dir)
                            dest_args = self._get_browser_args(profile, browser_choice)
                            if extra_args:
                                if "args" not in dest_args:
                                    dest_args["args"] = []
                                dest_args["args"].extend(extra_args)
                            launch_func = getattr(p, browser_choice.lower().replace("microsoft edge", "chromium").replace("chrome", "chromium"))
                            try:
                                context = await launch_func.launch_persistent_context(user_data_dir=profile_dir, **dest_args)
                                page = await context.new_page()
                                publisher = InstagramDestinationPlugin()
                                res = await publisher.publish_pin(page, item)
                                if res["status"] == "Success":
                                    insta_url = res["instagram_url"]
                                    self.db.update_queue_item(queue_id, {"instagram_status": "Success"})
                                else:
                                    success = False
                                    error_message_list.append(f"Instagram: {res['error_message']}")
                                    self.db.update_queue_item(queue_id, {"instagram_status": "Failed"})
                                await context.close()
                            except Exception as e:
                                success = False
                                error_message_list.append(f"Instagram browser execution failed: {e}")
                                self.db.update_queue_item(queue_id, {"instagram_status": "Failed"})

                    # 3. YouTube Shorts Destination
                    if "YouTube" in dests and item.get("youtube_status", "Pending") != "Success":
                        self._log(f"Publishing to YouTube Shorts for ASIN: {asin}")
                        yt_accounts = json.loads(self.db.get_setting(profile, "youtube_accounts", "[]"))
                        youtube_acc = random.choice(yt_accounts) if yt_accounts else "YT_Account_1"
                        
                        if use_unified_browser and unified_context:
                            page = None
                            try:
                                page = await unified_context.new_page()
                                publisher = YoutubeDestinationPlugin()
                                res = await publisher.publish_pin(page, item)
                                if res["status"] == "Success":
                                    youtube_url = res["youtube_url"]
                                    self.db.update_queue_item(queue_id, {"youtube_status": "Success"})
                                    self._log(f"YouTube Short published successfully! URL: {youtube_url}")
                                else:
                                    success = False
                                    error_message_list.append(f"YouTube: {res['error_message']}")
                                    self.db.update_queue_item(queue_id, {"youtube_status": "Failed"})
                            except Exception as e:
                                success = False
                                error_message_list.append(f"YouTube execution failed: {e}")
                                self.db.update_queue_item(queue_id, {"youtube_status": "Failed"})
                            finally:
                                # Do not close the tabs; keep them open as requested
                                pass
                        else:
                            # Fallback to separate launch
                            self._unlock_chrome_if_needed(browser_choice)
                            fallback_dir = f"c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/profiles/youtube_{youtube_acc.replace(' ', '_').lower()}"
                            profile_dir, extra_args = self._get_profile_and_args(profile, fallback_dir)
                            dest_args = self._get_browser_args(profile, browser_choice)
                            if extra_args:
                                if "args" not in dest_args:
                                    dest_args["args"] = []
                                dest_args["args"].extend(extra_args)
                            launch_func = getattr(p, browser_choice.lower().replace("microsoft edge", "chromium").replace("chrome", "chromium"))
                            try:
                                context = await launch_func.launch_persistent_context(user_data_dir=profile_dir, **dest_args)
                                page = await context.new_page()
                                publisher = YoutubeDestinationPlugin()
                                res = await publisher.publish_pin(page, item)
                                if res["status"] == "Success":
                                    youtube_url = res["youtube_url"]
                                    self.db.update_queue_item(queue_id, {"youtube_status": "Success"})
                                else:
                                    success = False
                                    error_message_list.append(f"YouTube: {res['error_message']}")
                                    self.db.update_queue_item(queue_id, {"youtube_status": "Failed"})
                                await context.close()
                            except Exception as e:
                                success = False
                                error_message_list.append(f"YouTube browser execution failed: {e}")
                                self.db.update_queue_item(queue_id, {"youtube_status": "Failed"})
                
                finally:
                    # Do not close the unified browser at the end of the item's publication
                    pass

            updated_item = self.db.get_queue_item(queue_id)
            all_succeeded = True
            for d in dests:
                if d == "Pinterest" and updated_item.get("pinterest_status") != "Success":
                    all_succeeded = False
                if d == "Instagram" and updated_item.get("instagram_status") != "Success":
                    all_succeeded = False
                if d == "YouTube" and updated_item.get("youtube_status") != "Success":
                    all_succeeded = False

            duration = time.time() - start_time
            error_message = "; ".join(error_message_list)
            
            # Write final status
            if all_succeeded:
                is_scheduled = (
                    item.get("pinterest_schedule_enabled", 0) == 1 or
                    item.get("instagram_schedule_enabled", 0) == 1 or
                    item.get("youtube_schedule_enabled", 0) == 1
                )
                final_status = "Scheduled" if is_scheduled else "Completed"
                self.db.update_queue_item(queue_id, {
                    "status": final_status,
                    "processed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
                self._log("Queue Updated")
                # Add to history
                self.db.add_history({
                    "queue_id": queue_id,
                    "job_id": item["job_id"],
                    "asin": asin,
                    "pin_title": item["pin_title"],
                    "board": item["board"],
                    "pinterest_url": pin_url,
                    "pinterest_account": pinterest_acc,
                    "instagram_url": insta_url,
                    "instagram_account": instagram_acc,
                    "youtube_url": youtube_url,
                    "youtube_account": youtube_acc,
                    "status": "Success",
                    "duration": duration
                })
            else:
                attempts = item["attempts"] + 1
                next_status = "Failed"
                self.db.update_queue_item(queue_id, {
                    "status": next_status,
                    "attempts": attempts,
                    "error_message": error_message
                })
                self._log("Queue Updated")
                self.db.add_history({
                    "queue_id": queue_id,
                    "job_id": item["job_id"],
                    "asin": asin,
                    "pin_title": item["pin_title"],
                    "board": item["board"],
                    "pinterest_url": pin_url,
                    "pinterest_account": pinterest_acc,
                    "instagram_url": insta_url,
                    "instagram_account": instagram_acc,
                    "youtube_url": youtube_url,
                    "youtube_account": youtube_acc,
                    "status": "Failed",
                    "error_message": error_message,
                    "duration": duration
                })
                self._log(f"Publish failed (Attempt {attempts}/3): {error_message}", "ERROR")

            # Database backup rotation
            perform_db_backup(self.db.db_path)

            # Fixed 60-second delay between posts
            delay_sec = 60
            self._log(f"Staggering delay: waiting {delay_sec} seconds before next post...")
            for _ in range(delay_sec):
                if self.publish_stop_event.is_set():
                    break
                self.publish_pause_event.wait()
                time.sleep(1)
