"""
Notification and Rating Pydantic schemas.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict


# ============= Notification Schemas =============

class NotificationResponse(BaseModel):
    """Schema for notification response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    type: str
    title: str
    body: str
    reference_id: Optional[UUID]
    reference_type: Optional[str]
    action_url: Optional[str]
    is_read: bool
    created_at: datetime
    read_at: Optional[datetime]


class NotificationListResponse(BaseModel):
    """Schema for paginated notification list."""
    notifications: List[NotificationResponse]
    total: int
    unread_count: int
    page: int
    per_page: int


class MarkNotificationRead(BaseModel):
    """Schema for marking notifications as read."""
    notification_ids: List[UUID]


# ============= Rating Schemas =============

class RatingCreate(BaseModel):
    """Schema for creating a rating."""
    promotion_id: UUID
    score: float = Field(..., ge=1, le=5)
    review: Optional[str] = Field(None, max_length=1000)
    timeliness_score: Optional[float] = Field(None, ge=1, le=5)
    communication_score: Optional[float] = Field(None, ge=1, le=5)
    quality_score: Optional[float] = Field(None, ge=1, le=5)


class RatingResponse(BaseModel):
    """Schema for rating response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    rater_id: UUID
    ratee_id: UUID
    promotion_id: UUID
    rating_type: str
    score: float
    review: Optional[str]
    timeliness_score: Optional[float]
    communication_score: Optional[float]
    quality_score: Optional[float]
    created_at: datetime


class RatingListResponse(BaseModel):
    """Schema for paginated rating list."""
    ratings: List[RatingResponse]
    total: int
    average_score: float
    page: int
    per_page: int


# ============= Confidence Score Schemas =============

class ConfidenceScoreResponse(BaseModel):
    """Schema for confidence score breakdown."""
    overall_score: float  # 0-100
    factors: dict  # Breakdown of factors affecting score


# ============= Discovery/Trending Schemas =============

class TrendingVideoResponse(BaseModel):
    """Schema for YouTube trending video."""
    video_id: str
    title: str
    channel_title: str
    thumbnail_url: str
    view_count: int
    published_at: datetime
    embed_url: str


class TrendingListResponse(BaseModel):
    """Schema for trending content list."""
    videos: List[TrendingVideoResponse]
    niche: str
    last_updated: datetime


class NicheResponse(BaseModel):
    """Schema for available niches."""
    niches: List[str]
