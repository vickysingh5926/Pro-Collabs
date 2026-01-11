"""
Discovery and Trending API routes.
"""
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from app.core.database import get_db
from app.core.config import settings
from app.models.user import NicheEnum
from app.schemas.notification import TrendingVideoResponse, TrendingListResponse, NicheResponse


router = APIRouter(prefix="/discovery", tags=["Discovery"])


# Cache for trending videos
_trending_cache: dict[str, TrendingListResponse] = {}
_cache_updated: dict[str, datetime] = {}
CACHE_DURATION = timedelta(hours=24)


@router.get("/niches", response_model=NicheResponse)
async def get_niches():
    """
    Get available niches for filtering.
    """
    return NicheResponse(
        niches=[niche.value for niche in NicheEnum]
    )


@router.get("/trending", response_model=TrendingListResponse)
async def get_trending_videos(
    niche: str = Query("all", description="Niche to filter by"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get trending YouTube videos uploaded in the last 60 days.
    Results are cached for 24 hours.
    """
    # Check cache
    cache_key = f"trending_{niche}"
    if cache_key in _trending_cache:
        cache_time = _cache_updated.get(cache_key)
        if cache_time and datetime.utcnow() - cache_time < CACHE_DURATION:
            return _trending_cache[cache_key]
    
    # Fetch from YouTube API
    if not settings.YOUTUBE_API_KEY:
        # Return mock data if no API key
        return TrendingListResponse(
            videos=[
                TrendingVideoResponse(
                    video_id="dQw4w9WgXcQ",
                    title="Sample Trending Video",
                    channel_title="Sample Channel",
                    thumbnail_url="https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
                    view_count=1000000,
                    published_at=datetime.utcnow(),
                    embed_url="https://www.youtube.com/embed/dQw4w9WgXcQ"
                )
            ],
            niche=niche,
            last_updated=datetime.utcnow()
        )
    
    try:
        # Build search query based on niche
        search_query = f"{niche} trending" if niche != "all" else "trending"
        
        # Calculate date 60 days ago
        published_after = (datetime.utcnow() - timedelta(days=60)).isoformat("T") + "Z"

        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "type": "video",
                    "order": "viewCount",
                    "publishedAfter": published_after,
                    "q": search_query,
                    "regionCode": "IN",
                    "maxResults": 20,
                    "key": settings.YOUTUBE_API_KEY
                },
                timeout=10.0
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Failed to fetch trending videos"
                )
            
            data = response.json()
            videos = []
            
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                video_id = item.get("id", {}).get("videoId", "")
                
                if video_id:
                    videos.append(TrendingVideoResponse(
                        video_id=video_id,
                        title=snippet.get("title", ""),
                        channel_title=snippet.get("channelTitle", ""),
                        thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
                        view_count=0,  # Would need separate API call
                        published_at=datetime.fromisoformat(
                            snippet.get("publishedAt", datetime.utcnow().isoformat()).replace("Z", "+00:00")
                        ),
                        embed_url=f"https://www.youtube.com/embed/{video_id}"
                    ))
            
            result = TrendingListResponse(
                videos=videos,
                niche=niche,
                last_updated=datetime.utcnow()
            )
            
            # Cache result
            _trending_cache[cache_key] = result
            _cache_updated[cache_key] = datetime.utcnow()
            
            return result
            
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="YouTube API timeout"
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to fetch trending videos: {str(e)}"
        )


@router.get("/search")
async def search_content(
    query: str = Query(..., min_length=2),
    platform: Optional[str] = None,
    niche: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    Search for content, users, or promotions.
    """
    # For now, this searches YouTube based on query
    # In a full implementation, this would search across platforms
    
    search_query = query
    if niche and niche != "all":
        search_query = f"{niche} {query}"
    
    if not settings.YOUTUBE_API_KEY:
        return {
            "results": [],
            "total": 0,
            "page": page,
            "per_page": per_page
        }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "type": "video",
                    "q": search_query,
                    "regionCode": "IN",
                    "maxResults": per_page,
                    "key": settings.YOUTUBE_API_KEY
                },
                timeout=10.0
            )
            
            if response.status_code != 200:
                return {"results": [], "total": 0, "page": page, "per_page": per_page}
            
            data = response.json()
            results = []
            
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                video_id = item.get("id", {}).get("videoId", "")
                
                if video_id:
                    results.append({
                        "type": "youtube",
                        "video_id": video_id,
                        "title": snippet.get("title", ""),
                        "channel": snippet.get("channelTitle", ""),
                        "thumbnail": snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
                        "url": f"https://www.youtube.com/watch?v={video_id}",
                        "embed_url": f"https://www.youtube.com/embed/{video_id}"
                    })
            
            return {
                "results": results,
                "total": len(results),
                "page": page,
                "per_page": per_page
            }
            
    except Exception:
        return {"results": [], "total": 0, "page": page, "per_page": per_page}


@router.get("/instagram-preview")
async def get_instagram_preview(url: str = Query(...)):
    """
    Get Instagram post preview/embed info.
    Note: Due to API restrictions, returns embed URL for iframe embedding.
    """
    # Instagram's oEmbed endpoint
    if "instagram.com" not in url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Instagram URL"
        )
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://api.instagram.com/oembed",
                params={"url": url, "omitscript": "true"},
                timeout=10.0
            )
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "html": data.get("html"),
                    "thumbnail_url": data.get("thumbnail_url"),
                    "author_name": data.get("author_name"),
                    "title": data.get("title"),
                    "url": url
                }
            else:
                return {
                    "url": url,
                    "embed_url": url.replace("instagram.com", "instagram.com/embed"),
                    "error": "Could not fetch preview"
                }
    except Exception:
        return {
            "url": url,
            "embed_url": url.replace("/p/", "/p/") + "embed/",
            "error": "Could not fetch preview"
        }


@router.get("/twitter-preview")
async def get_twitter_preview(url: str = Query(...)):
    """
    Get Twitter/X post preview/embed info.
    Note: Due to API restrictions, returns embed URL for iframe embedding.
    """
    if "twitter.com" not in url and "x.com" not in url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Twitter/X URL"
        )
    
    try:
        async with httpx.AsyncClient() as client:
            # Twitter's oEmbed endpoint
            response = await client.get(
                "https://publish.twitter.com/oembed",
                params={"url": url, "omit_script": "true"},
                timeout=10.0
            )
            
            if response.status_code == 200:
                data = response.json()
                return {
                    "html": data.get("html"),
                    "author_name": data.get("author_name"),
                    "url": url
                }
            else:
                return {"url": url, "error": "Could not fetch preview"}
    except Exception:
        return {"url": url, "error": "Could not fetch preview"}
