import os
import sys
import unittest
import shutil
import json
from pathlib import Path

# Add project root to sys path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.core.crypt_utils import encrypt_value, decrypt_value
from src.database.db_manager import DBManager
from src.core.db_backup import perform_db_backup
from src.downloader.image_downloader import autocrop_white_borders, resize_and_pad
from src.downloader.pin_designer import wrap_text, create_lifestyle_overlay_pin
from src.plugins.ai.providers import GeminiProvider
from src.plugins.affiliate.providers import DirectFormatter

class TestCoreModules(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path("c:/Users/rithw/OneDrive/Documents/AmazonPinterestBot/test_db_dir")
        self.test_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = str(self.test_dir / f"test_bot_{self._testMethodName}.db")
        self.db = DBManager(self.db_path)

    def tearDown(self):
        # Clean up database
        self.db = None
        DBManager._instance = None
        try:
            if self.test_dir.exists():
                shutil.rmtree(self.test_dir)
        except PermissionError:
            pass

    def test_encryption(self):
        secret = "Gemini_API_Secret_Key_123!"
        encrypted = encrypt_value(secret)
        self.assertNotEqual(secret, encrypted)
        decrypted = decrypt_value(encrypted)
        self.assertEqual(secret, decrypted)

    def test_database_settings(self):
        # Verify settings storage
        profile = "Personal"
        self.db.set_setting(profile, "test_key", "test_val")
        val = self.db.get_setting(profile, "test_key")
        self.assertEqual(val, "test_val")

    def test_database_jobs_queue(self):
        # Create campaign job
        job_id = self.db.add_job("Tech Campaign", "Business")
        self.assertGreater(job_id, 0)
        
        # Add products
        prod_data = {
            "asin": "B08N5WRWNW",
            "marketplace": "amazon.in",
            "title": "Apple MacBook Air",
            "price": 92900.0,
            "category": "Electronics"
        }
        self.db.add_product(prod_data)
        
        # Add queue item
        queue_id = self.db.add_to_queue(job_id, "B08N5WRWNW", status="Pending")
        self.assertGreater(queue_id, 0)
        
        # Check stats
        stats = self.db.get_job_stats(job_id)
        self.assertEqual(stats["imported"], 1)
        self.assertEqual(stats["pending"], 1)

    def test_image_processing(self):
        from PIL import Image
        # Create dummy image
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        draw = Image.new("RGB", (100, 100), (0, 0, 0))
        img.paste(draw, (50, 50))
        
        # Verify autocrop crops the margins
        cropped = autocrop_white_borders(img, tolerance=240)
        self.assertLess(cropped.width, img.width)
        
        # Verify 2:3 resize ratio
        resized = resize_and_pad(cropped, target_w=100, target_h=150)
        self.assertEqual(resized.size, (100, 150))

    def test_affiliate_links(self):
        product_data = {
            "asin": "B08N5WRWNW",
            "original_url": "https://www.amazon.in/dp/B08N5WRWNW"
        }
        formatter = DirectFormatter()
        link = formatter.generate_link(product_data, "my-tag-21")
        self.assertIn("tag=my-tag-21", link)

if __name__ == "__main__":
    unittest.main()
