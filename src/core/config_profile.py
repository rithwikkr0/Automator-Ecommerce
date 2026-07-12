import json
from src.database.db_manager import DBManager

class ConfigProfileManager:
    def __init__(self):
        self.db = DBManager()

    def get_active_profile(self) -> str:
        """Get the current active configuration profile."""
        return self.db.get_active_profile()

    def set_active_profile(self, profile: str):
        """Set the current active configuration profile."""
        self.db.set_active_profile(profile)

    def list_profiles(self) -> list:
        """List all available profiles."""
        return self.db.list_profiles()

    def add_profile(self, profile_name: str):
        """Create a new profile by copying settings from default."""
        if profile_name in ["default", ""]:
            return
        # Seed it with standard settings
        self.db.get_setting(profile_name, "amazon_marketplace", "amazon.in")

    def get_setting(self, key: str, default_value: str = "", is_encrypted: int = 0) -> str:
        """Get a setting for the active profile."""
        profile = self.get_active_profile()
        return self.db.get_setting(profile, key, default_value=default_value, is_encrypted=is_encrypted)

    def set_setting(self, key: str, value: str, is_encrypted: int = 0):
        """Set a setting for the active profile."""
        profile = self.get_active_profile()
        self.db.set_setting(profile, key, value, is_encrypted=is_encrypted)
