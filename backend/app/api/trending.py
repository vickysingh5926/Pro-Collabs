"""
Trending Discovery API - Uses REAL YouTube Data API v3 for trending content.
Searches actual trending videos with real thumbnails and data.
Uses SEPARATE CACHING per category to prevent content mixing.
"""
from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict
from pydantic import BaseModel
from datetime import datetime, timedelta
import httpx

router = APIRouter(prefix="/trending", tags=["Trending"])

from app.core.config import settings

CATEGORIES = ["dance", "software", "ai", "entertainment", "general"]

# SEPARATE caches per category - completely isolated
_category_cache: Dict[str, Dict[str, List[dict]]] = {
    "dance": {},
    "software": {},
    "ai": {},
    "entertainment": {},
    "general": {},  # For custom user searches
}
_category_cache_time: Dict[str, Dict[str, datetime]] = {
    "dance": {},
    "software": {},
    "ai": {},
    "entertainment": {},
    "general": {},
}
# Custom search cache (for user queries)
_custom_search_cache: Dict[str, List[dict]] = {}
_custom_search_time: Dict[str, datetime] = {}
CACHE_DURATION = timedelta(hours=2)

# Category-specific search queries - STRICT category terms
SEARCH_QUERIES = {
    "dance": [
        "dance trending shorts 2025",
        "dance choreography tutorial",
        "bollywood dance steps",
        "dance viral video",
        "hip hop dance tutorial",
    ],
    "software": [
        "software development tutorial 2025",
        "programming coding tutorial",
        "javascript react tutorial",
        "python programming complete",
        "web development full course",
    ],
    "ai": [
        "artificial intelligence tutorial 2025",
        "machine learning python tutorial",
        "ChatGPT AI tutorial",
        "generative AI course",
        "deep learning neural network",
    ],
    "entertainment": [
        "entertainment viral 2025",
        "funny comedy videos trending",
        "entertainment news highlights",
        "memes compilation viral",
        "comedy sketches trending",
    ],
}


class TrendingResponse(BaseModel):
    items: List[dict]
    page: int
    has_more: bool
    category: str
    platform: str


async def search_youtube(query: str, max_results: int = 12) -> List[dict]:
    """
    Search YouTube with WEIGHTED SCORING: 80% recency + 20% views.
    Fetches trending videos and sorts by combined score.
    """
    api_key = getattr(settings, 'YOUTUBE_API_KEY', None)
    
    if not api_key:
        return []
    
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            # Search by relevance to get best matches first
            response = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "q": f"trending {query}",  # Add "trending" to query
                    "type": "video",
                    "order": "relevance",  # Get most relevant first
                    "maxResults": max_results * 2,  # Get more to filter
                    "key": api_key,
                    "regionCode": "IN",
                    "relevanceLanguage": "en",
                }
            )
            
            if response.status_code != 200:
                print(f"YouTube API error: {response.status_code} - {response.text}")
                return []
            
            data = response.json()
            video_ids = [item["id"]["videoId"] for item in data.get("items", []) if "videoId" in item.get("id", {})]
            
            if not video_ids:
                return []
            
            # Get video statistics and full details
            stats_response = await client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={
                    "part": "snippet,statistics",
                    "id": ",".join(video_ids),
                    "key": api_key,
                }
            )
            
            if stats_response.status_code != 200:
                return []
            
            stats_data = stats_response.json()
            videos = []
            now = datetime.utcnow()
            
            for item in stats_data.get("items", []):
                snippet = item.get("snippet", {})
                statistics = item.get("statistics", {})
                
                # Get view count
                view_count = int(statistics.get("viewCount", 0))
                
                # Get publish date and calculate age in days
                published_at = snippet.get("publishedAt", "")
                try:
                    if published_at:
                        publish_date = datetime.strptime(published_at[:19], "%Y-%m-%dT%H:%M:%S")
                        age_days = (now - publish_date).days
                    else:
                        age_days = 365  # Default to old if no date
                except:
                    age_days = 365
                
                # Calculate WEIGHTED SCORE: 80% recency + 20% views
                # Recency score: newer = higher (max 100 for today, decreasing)
                recency_score = max(0, 100 - (age_days * 2))  # Loses 2 points per day
                
                # View score: normalize to 0-100 (10M+ views = 100)
                view_score = min(100, (view_count / 100000))  # 10M views = 100
                
                # Combined weighted score
                combined_score = (recency_score * 0.8) + (view_score * 0.2)
                
                # Format view count for display
                if view_count >= 1000000:
                    views = f"{view_count / 1000000:.1f}M"
                elif view_count >= 1000:
                    views = f"{view_count / 1000:.1f}K"
                else:
                    views = str(view_count)
                
                videos.append({
                    "videoId": item["id"],
                    "title": snippet.get("title", ""),
                    "channel": snippet.get("channelTitle", ""),
                    "views": views,
                    "thumbnail": snippet.get("thumbnails", {}).get("high", {}).get("url", 
                        f"https://i.ytimg.com/vi/{item['id']}/hqdefault.jpg"),
                    "score": combined_score,
                    "age_days": age_days,
                })
            
            # Sort by combined score (highest first)
            videos.sort(key=lambda x: x.get("score", 0), reverse=True)
            
            # Return top results
            return videos[:max_results]
            
    except Exception as e:
        print(f"YouTube API error: {e}")
        return []


# Twitter posts per category
TWITTER_POSTS = {
    "dance": [
        {"handle": "WorldOfDance", "content": "💃 Trending dance moves! #Dance #Viral"},
        {"handle": "DanceTrends", "content": "🔥 New choreography dropping! #Dance"},
    ],
    "software": [
        {"handle": "github", "content": "🚀 Ship code faster! #Coding #Dev"},
        {"handle": "StackOverflow", "content": "💻 Top question of the day! #Programming"},
    ],
    "ai": [
        {"handle": "OpenAI", "content": "🤖 GPT updates coming! #AI #ML"},
        {"handle": "GoogleAI", "content": "🧠 Gemini 2.0 is here! #GenerativeAI"},
    ],
    "entertainment": [
        {"handle": "Netflix", "content": "🎬 New releases this week! #Entertainment"},
        {"handle": "9GAG", "content": "😂 Viral moment! #Funny #Trending"},
    ],
}


@router.get("/feed", response_model=TrendingResponse)
async def get_trending_feed(
    platform: str = Query("youtube", description="Platform"),
    category: str = Query("dance", description="Category"),
    page: int = Query(0, ge=0, description="Page number"),
    per_page: int = Query(6, ge=1, le=20, description="Items per page"),
):
    """Get trending content with SEPARATE category caching."""
    
    # Validate category
    if category not in CATEGORIES:
        category = "dance"
    
    items = []
    
    if platform == "youtube":
        # Get category-specific queries
        queries = SEARCH_QUERIES.get(category, [f"{category} trending"])
        
        # Select query based on page (cycle through)
        query_index = page % len(queries)
        query = queries[query_index]
        
        # Use SEPARATE cache for this category
        category_cache = _category_cache.get(category, {})
        category_cache_time = _category_cache_time.get(category, {})
        
        cache_key = f"q{query_index}"
        
        # Check category-specific cache
        if cache_key in category_cache:
            cache_time = category_cache_time.get(cache_key, datetime.min)
            if datetime.now() - cache_time < CACHE_DURATION:
                videos = category_cache[cache_key]
            else:
                videos = await search_youtube(query, max_results=12)
                if videos:
                    category_cache[cache_key] = videos
                    category_cache_time[cache_key] = datetime.now()
        else:
            videos = await search_youtube(query, max_results=12)
            if videos:
                category_cache[cache_key] = videos
                category_cache_time[cache_key] = datetime.now()
        
        # Update the global cache
        _category_cache[category] = category_cache
        _category_cache_time[category] = category_cache_time
        
        # Get videos for this page
        if videos:
            start_idx = ((page // len(queries)) * per_page) % len(videos)
            page_videos = []
            for i in range(per_page):
                idx = (start_idx + i) % len(videos)
                page_videos.append(videos[idx])
        else:
            page_videos = []
        
        for idx, video in enumerate(page_videos):
            items.append({
                "id": f"yt_{category}_{video['videoId']}_{page}_{idx}",
                "videoId": video["videoId"],
                "title": video["title"],
                "channel": video["channel"],
                "views": video["views"],
                "thumbnail": video.get("thumbnail", f"https://i.ytimg.com/vi/{video['videoId']}/hqdefault.jpg"),
                "platform": "youtube",
                "category": category,
            })
        
        has_more = page < 20
    
    elif platform == "twitter":
        tweets = TWITTER_POSTS.get(category, TWITTER_POSTS["dance"])
        for idx in range(per_page):
            tweet = tweets[(page * per_page + idx) % len(tweets)]
            items.append({
                "id": f"tw_{category}_{page}_{idx}",
                "username": f"@{tweet['handle']}",
                "handle": tweet["handle"],
                "content": tweet["content"],
                "likes": f"{15 + page * 5}.{idx}K",
                "retweets": f"{3 + page}.{idx}K",
                "platform": "twitter",
                "category": category,
            })
        has_more = page < 10
    
    else:
        raise HTTPException(status_code=400, detail="Invalid platform")
    
    return TrendingResponse(
        items=items,
        page=page,
        has_more=has_more,
        category=category,
        platform=platform,
    )


@router.get("/search")
async def custom_search(
    query: str = Query(..., description="Search query (YouTuber name, niche, topic)"),
    page: int = Query(0, ge=0, description="Page number"),
    per_page: int = Query(6, ge=1, le=20, description="Items per page"),
):
    """
    FAST custom search - direct YouTube API search without extra processing.
    Searches for YouTuber names, topics, niches directly.
    """
    global _custom_search_cache, _custom_search_time
    
    api_key = getattr(settings, 'YOUTUBE_API_KEY', None)
    if not api_key:
        return {"items": [], "page": page, "has_more": False, "query": query, "total": 0}
    
    cache_key = query.lower().strip()
    videos = []
    
    # Check cache first
    if cache_key in _custom_search_cache:
        cache_time = _custom_search_time.get(cache_key, datetime.min)
        if datetime.now() - cache_time < CACHE_DURATION:
            videos = _custom_search_cache[cache_key]
    
    # If not cached, fetch from YouTube
    if not videos:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Direct search - no "trending" prefix, just search the exact query
                response = await client.get(
                    "https://www.googleapis.com/youtube/v3/search",
                    params={
                        "part": "snippet",
                        "q": query,  # Direct query without modifications
                        "type": "video",
                        "order": "relevance",  # Most relevant first
                        "maxResults": 25,
                        "key": api_key,
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    for item in data.get("items", []):
                        if "videoId" in item.get("id", {}):
                            snippet = item.get("snippet", {})
                            videos.append({
                                "videoId": item["id"]["videoId"],
                                "title": snippet.get("title", ""),
                                "channel": snippet.get("channelTitle", ""),
                                "views": "Popular",  # Simplified - no extra API call
                                "thumbnail": snippet.get("thumbnails", {}).get("high", {}).get("url",
                                    f"https://i.ytimg.com/vi/{item['id']['videoId']}/hqdefault.jpg"),
                            })
                    
                    # Cache the results
                    if videos:
                        _custom_search_cache[cache_key] = videos
                        _custom_search_time[cache_key] = datetime.now()
                else:
                    print(f"YouTube search error: {response.status_code}")
        except Exception as e:
            print(f"Search error: {e}")
    
    # Paginate
    start = page * per_page
    page_videos = videos[start:start + per_page] if videos else []
    
    items = []
    for idx, video in enumerate(page_videos):
        items.append({
            "id": f"search_{video['videoId']}_{page}_{idx}",
            "videoId": video["videoId"],
            "title": video["title"],
            "channel": video["channel"],
            "views": video["views"],
            "thumbnail": video.get("thumbnail", f"https://i.ytimg.com/vi/{video['videoId']}/hqdefault.jpg"),
            "platform": "youtube",
            "category": "general",
        })
    
    return {
        "items": items,
        "page": page,
        "has_more": start + per_page < len(videos) if videos else False,
        "query": query,
        "total": len(videos) if videos else 0,
    }


@router.get("/categories")
async def get_categories():
    return {
        "categories": [
            {"id": "dance", "label": "Dance", "icon": "💃"},
            {"id": "software", "label": "Software Dev", "icon": "💻"},
            {"id": "ai", "label": "AI & ML", "icon": "🤖"},
            {"id": "entertainment", "label": "Entertainment", "icon": "🎬"},
            {"id": "general", "label": "General", "icon": "🔍"},
        ]
    }


@router.get("/platforms")
async def get_platforms():
    return {
        "platforms": [
            {"id": "youtube", "label": "Visual Platforms", "icon": "youtube"},
            {"id": "twitter", "label": "Twitter", "icon": "twitter"},
        ]
    }


@router.get("/refresh")
async def refresh_cache():
    """Clear ALL caches to force fresh content."""
    global _category_cache, _category_cache_time, _custom_search_cache, _custom_search_time
    _category_cache = {cat: {} for cat in CATEGORIES}
    _category_cache_time = {cat: {} for cat in CATEGORIES}
    _custom_search_cache = {}
    _custom_search_time = {}
    return {"message": "All caches cleared. Fresh content will load on next request."}
