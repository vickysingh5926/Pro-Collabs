"""
Promotion Pydantic schemas for request/response validation.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict

from app.schemas.user import UserPublicProfile


class PromotionCreate(BaseModel):
    """Schema for creating a promotion request."""
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=10, max_length=2000)
    platform: str  # instagram, twitter, youtube
    niche: str
    content_url: str
    content_type: str = "post"  # post, story, reel, video
    budget: float = Field(..., gt=0)
    duration_hours: float = Field(24.0, ge=1)
    is_free: bool = False
    is_mutual: bool = False
    invited_promoter_ids: Optional[List[UUID]] = None  # If inviting specific promoters


class PromotionUpdate(BaseModel):
    """Schema for updating a promotion."""
    title: Optional[str] = Field(None, min_length=5, max_length=200)
    description: Optional[str] = Field(None, min_length=10, max_length=2000)
    content_url: Optional[str] = None


class PromotionResponse(BaseModel):
    """Schema for promotion response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    requester_id: UUID
    promoter_id: Optional[UUID]
    requester_username: Optional[str] = None
    promoter_username: Optional[str] = None
    title: str
    description: str
    platform: str
    niche: str
    content_url: str
    content_type: str
    budget: float
    platform_fee: float
    status: str
    is_free: bool
    is_mutual: bool
    promotion_url: Optional[str]
    duration_hours: float
    created_at: datetime
    paid_at: Optional[datetime]
    assigned_at: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    cancelled_at: Optional[datetime]


class PromotionDetailResponse(PromotionResponse):
    """Schema for detailed promotion response with user info."""
    requester: Optional[UserPublicProfile] = None
    promoter: Optional[UserPublicProfile] = None


class PromotionListResponse(BaseModel):
    """Schema for paginated promotion list."""
    promotions: List[PromotionResponse]
    total: int
    page: int
    per_page: int


class PromotionAccept(BaseModel):
    """Schema for accepting a promotion."""
    promotion_id: UUID


class PromotionStart(BaseModel):
    """Schema for starting a promotion with proof."""
    promotion_url: str = Field(..., min_length=1)  # Relaxed for testing


class PromotionComplete(BaseModel):
    """Schema for completing a promotion."""
    # Optional additional info
    notes: Optional[str] = None


class PromotionCancel(BaseModel):
    """Schema for cancelling a promotion."""
    reason: Optional[str] = None



class PromotionSubmit(BaseModel):
    """Schema for submitting proof of completion (e.g. tweet link)."""
    proof_url: str = Field(..., min_length=5)

# ============= Promotion Assignment Schemas =============

class AssignmentResponse(BaseModel):
    """Schema for promotion assignment response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    promotion_id: UUID
    promoter_id: UUID
    status: str
    invited_at: datetime
    responded_at: Optional[datetime]
    promoter: Optional[UserPublicProfile] = None


# ============= Search & Discovery Schemas =============

class PromotionSearchQuery(BaseModel):
    """Schema for searching promotions."""
    platform: Optional[str] = None
    niche: Optional[str] = None
    min_budget: Optional[float] = None
    max_budget: Optional[float] = None
    is_free: Optional[bool] = None
    page: int = 1
    per_page: int = 20
