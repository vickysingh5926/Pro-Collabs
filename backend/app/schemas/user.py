"""
User Pydantic schemas for request/response validation.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, ConfigDict


# ============= Auth Schemas =============

class UserRegister(BaseModel):
    """Schema for user registration."""
    email: EmailStr
    password: str = Field(..., min_length=8)
    username: str = Field(..., min_length=3, max_length=50, pattern=r'^[a-zA-Z0-9_]+$')


class UserLogin(BaseModel):
    """Schema for user login."""
    email: EmailStr
    password: str


class GoogleAuthRequest(BaseModel):
    """Schema for Google OAuth login."""
    id_token: str


class TokenResponse(BaseModel):
    """Schema for auth tokens response."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    """Schema for token refresh."""
    refresh_token: str


# ============= Social Account Schemas =============

class SocialAccountCreate(BaseModel):
    """Schema for creating a social account."""
    platform: str  # instagram, twitter, youtube
    handle: str
    profile_url: str
    follower_count: int = 0


class SocialAccountResponse(BaseModel):
    """Schema for social account response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    platform: str
    handle: str
    profile_url: str
    follower_count: int
    is_verified: bool
    created_at: datetime


# ============= User Profile Schemas =============

class UserProfileUpdate(BaseModel):
    """Schema for updating user profile."""
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    bio: Optional[str] = Field(None, max_length=500)
    profile_image: Optional[str] = None
    niches: Optional[List[str]] = None
    promotion_rate_min: Optional[float] = Field(None, ge=0)
    promotion_rate_max: Optional[float] = Field(None, ge=0)


class UserProfileResponse(BaseModel):
    """Schema for user profile response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    email: str
    username: str
    bio: Optional[str]
    profile_image: Optional[str]
    niches: List[str]
    promotion_rate_min: float
    promotion_rate_max: float
    confidence_score: float
    promoter_rating: float
    requester_rating: float
    total_promotions_done: int
    total_promotions_received: int
    is_verified: bool
    created_at: datetime


class UserPublicProfile(BaseModel):
    """Schema for public user profile (other users viewing)."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    username: str
    bio: Optional[str]
    profile_image: Optional[str]
    niches: List[str]
    promotion_rate_min: float
    promotion_rate_max: float
    confidence_score: float
    promoter_rating: float
    requester_rating: float
    total_promotions_done: int
    total_promotions_received: int
    is_verified: bool
    social_accounts: List[SocialAccountResponse] = []


class UserListResponse(BaseModel):
    """Schema for paginated user list."""
    users: List[UserPublicProfile]
    total: int
    page: int
    per_page: int


# ============= FCM Token Schema =============

class FCMTokenUpdate(BaseModel):
    """Schema for updating FCM token."""
    fcm_token: str
