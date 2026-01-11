import re
from typing import Optional

class InstagramService:
    def __init__(self):
        self.url_pattern = re.compile(
            r'(?:https?:\/\/)?(?:www\.)?instagram\.com\/(?:p|reel|tv)\/([A-Za-z0-9_-]+)\/?'
        )
        self.profile_pattern = re.compile(
            r'(?:https?:\/\/)?(?:www\.)?instagram\.com\/([A-Za-z0-9._-]+)\/?'
        )

    async def validate_post_url(self, url: str) -> bool:
        """
        Validate if the URL is a valid Instagram post/reel URL.
        """
        return bool(self.url_pattern.match(url))

    async def extract_shortcode(self, url: str) -> Optional[str]:
        """
        Extract the shortcode (ID) from an Instagram URL.
        """
        match = self.url_pattern.match(url)
        return match.group(1) if match else None

    async def verify_post_exists(self, url: str) -> bool:
        """
        Verify if the post exists.
        Since we don't have the Official Graph API, we'll assume it exists if the format is valid.
        In a real production env without API, we might use a scraper or HTTP HEAD check (though Instagram blocks those).
        """
        # For now, lax verification based on URL format
        return await self.validate_post_url(url)

instagram_service = InstagramService()
