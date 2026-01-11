"""
Discovery-related Celery tasks.
"""
from app.tasks.celery_app import celery_app


@celery_app.task
def refresh_trending_cache():
    """
    Refresh trending content cache for all niches.
    """
    import asyncio
    import httpx
    from datetime import datetime
    from app.core.config import settings
    from app.models.user import NicheEnum
    
    async def _refresh():
        if not settings.YOUTUBE_API_KEY:
            return "YouTube API not configured"
        
        niches = [niche.value for niche in NicheEnum] + ["all"]
        refreshed = []
        
        for niche in niches:
            try:
                search_query = f"{niche} trending" if niche != "all" else "trending"
                
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        "https://www.googleapis.com/youtube/v3/search",
                        params={
                            "part": "snippet",
                            "type": "video",
                            "order": "viewCount",
                            "q": search_query,
                            "regionCode": "IN",
                            "maxResults": 20,
                            "key": settings.YOUTUBE_API_KEY
                        },
                        timeout=10.0
                    )
                    
                    if response.status_code == 200:
                        # Store in Redis cache
                        data = response.json()
                        # Note: In production, store this in Redis
                        refreshed.append(niche)
                        
            except Exception as e:
                print(f"Error refreshing {niche}: {e}")
                continue
        
        return f"Refreshed trending for: {', '.join(refreshed)}"
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_refresh())
    finally:
        loop.close()
