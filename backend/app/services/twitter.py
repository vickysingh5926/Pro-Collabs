
import httpx
from typing import Optional, Dict
from datetime import datetime, timedelta
import logging

from app.core.config import settings
from app.models.promotion import Promotion

logger = logging.getLogger(__name__)

class TwitterService:
    def __init__(self):
        self.base_url = "https://api.twitter.com/2"
        self.bearer_token = settings.TWITTER_BEARER_TOKEN

    def _get_headers(self):
        return {
            "Authorization": f"Bearer {self.bearer_token}",
            "User-Agent": "ProCollabsCheck/1.0"
        }

    async def verify_tweet_exists(self, tweet_id: str) -> Optional[Dict]:
        """
        Verify if a tweet exists and return its data.
        """
        if not self.bearer_token:
            logger.warning("Twitter Bearer Token not configured")
            return None

        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    f"{self.base_url}/tweets/{tweet_id}",
                    headers=self._get_headers(),
                    params={
                        "tweet.fields": "author_id,created_at,text,entities,referenced_tweets",
                        "expansions": "author_id,referenced_tweets.id"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return data.get("data")
                else:
                    logger.error(f"Twitter API Error: {response.text}")
                    return None
            except Exception as e:
                logger.error(f"Failed to verify tweet: {e}")
                return None

    async def verify_user(self, username: str) -> Optional[str]:
        """
        Get Twitter user ID from username.
        """
        if not username: 
            return None
            
        # Strip @ if present
        if username.startswith("@"):
            username = username[1:]

        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    f"{self.base_url}/users/by/username/{username}",
                    headers=self._get_headers()
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return data.get("data", {}).get("id")
                return None
            except Exception:
                return None

    async def verify_direct_tweet(self, tweet_id: str, promoter_username: str, requester_username: str) -> bool:
        """
        Verify Direct Tweet:
        1. Tweet exists
        2. Author is promoter
        3. Mentions requester
        """
        tweet = await self.verify_tweet_exists(tweet_id)
        if not tweet: 
            return False

        # Get Promoter ID
        promoter_id = await self.verify_user(promoter_username)
        if not promoter_id or tweet.get("author_id") != promoter_id:
            logger.info(f"Verification Failed: Author mismatch. Expected {promoter_id}, Got {tweet.get('author_id')}")
            return False

        # Check mentions
        mentions = tweet.get("entities", {}).get("mentions", [])
        requester_handle = requester_username.replace("@", "").lower()
        
        has_mention = any(m.get("username", "").lower() == requester_handle for m in mentions)
        if not has_mention:
             logger.info(f"Verification Failed: Requester {requester_handle} not mentioned")
             return False
             
        return True

    async def verify_retweet(self, tweet_id: str, original_tweet_id: str, promoter_username: str) -> bool:
        """
        Verify Retweet:
        1. Tweet (Retweet) exists
        2. References original_tweet_id with type 'retweeted'
        3. Author is promoter
        """
        # Note: tweet_id here describes the RETWEET itself. 
        # API v2: Retweets are separate tweets referencing the original.
        
        tweet = await self.verify_tweet_exists(tweet_id)
        if not tweet: return False
        
        # Check Author
        promoter_id = await self.verify_user(promoter_username)
        if not promoter_id or tweet.get("author_id") != promoter_id:
            return False
            
        # Check Reference
        refs = tweet.get("referenced_tweets", [])
        is_retweet = any(ref.get("type") == "retweeted" and ref.get("id") == original_tweet_id for ref in refs)
        
        return is_retweet

    async def verify_quote_tweet(self, tweet_id: str, original_tweet_id: str, promoter_username: str) -> bool:
        """
        Verify Quote Tweet:
        1. Tweet exists
        2. References original_tweet_id with type 'quoted'
        3. Author is promoter
        """
        tweet = await self.verify_tweet_exists(tweet_id)
        if not tweet: return False
        
        # Check Author
        promoter_id = await self.verify_user(promoter_username)
        if not promoter_id or tweet.get("author_id") != promoter_id:
            return False
            
        # Check Reference
        refs = tweet.get("referenced_tweets", [])
        is_quoted = any(ref.get("type") == "quoted" and ref.get("id") == original_tweet_id for ref in refs)
        
        return is_quoted

    async def verify_thread_mention(self, thread_root_id: str, promoter_username: str, requester_username: str) -> bool:
        """
        Verify Thread Mention:
        1. Fetch conversation_id/thread
        2. Check for tweets by promoter in that thread
        3. Found mention of requester
        """
        # Need to search for tweets in conversation
        # GET /2/tweets/search/recent?query=conversation_id:{id} from:promoter_username
        
        if not self.bearer_token: return False

        query = f"conversation_id:{thread_root_id} from:{promoter_username}"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    f"{self.base_url}/tweets/search/recent",
                    headers=self._get_headers(),
                    params={
                        "query": query,
                        "tweet.fields": "entities,author_id,conversation_id"
                    }
                )
                
                if response.status_code != 200:
                    return False
                    
                data = response.json().get("data", [])
                
                # Check each tweet in thread for mention
                requester_handle = requester_username.replace("@", "").lower()
                for t in data:
                    mentions = t.get("entities", {}).get("mentions", [])
                    if any(m.get("username", "").lower() == requester_handle for m in mentions):
                        return True
                        
                return False

            except Exception:
                return False

twitter_service = TwitterService()
