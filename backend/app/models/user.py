"""
User database model and related enums.
"""
import uuid
from datetime import datetime
from typing import List, Optional
from sqlalchemy import String, Boolean, Float, Integer, DateTime, Text, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import GUID, JSONArray
import enum

from app.core.database import Base


class NicheEnum(str, enum.Enum):
    """Available niches for users and promotions."""
    DANCE = "dance"
    CRICKET = "cricket"
    PHOTOGRAPHY = "photography"
    MUSIC = "music"
    COMEDY = "comedy"
    FOOD = "food"
    TRAVEL = "travel"
    FITNESS = "fitness"
    FASHION = "fashion"
    TECH = "tech"
    GAMING = "gaming"
    EDUCATION = "education"
    LIFESTYLE = "lifestyle"
    OTHER = "other"


class User(Base):
    """
    User model representing platform users.
    Every user can be both a promoter and get promoted.
    """
    __tablename__ = "users"
    
    # Primary key
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), 
        primary_key=True, 
        default=uuid.uuid4
    )
    
    # Authentication
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # Null for OAuth users
    google_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    
    # Profile info
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    profile_image: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Niches (stored as JSON array for cross-database compatibility)
    niches: Mapped[List[str]] = mapped_column(JSONArray(), default=list)
    
    # Promotion rates (in INR)
    promotion_rate_min: Mapped[float] = mapped_column(Float, default=100.0)
    promotion_rate_max: Mapped[float] = mapped_column(Float, default=1000.0)
    
    # Confidence and ratings
    confidence_score: Mapped[float] = mapped_column(Float, default=100.0)  # 0-100
    promoter_rating: Mapped[float] = mapped_column(Float, default=5.0)  # 1-5 stars
    requester_rating: Mapped[float] = mapped_column(Float, default=5.0)  # 1-5 stars
    total_promotions_done: Mapped[int] = mapped_column(Integer, default=0)
    total_promotions_received: Mapped[int] = mapped_column(Integer, default=0)
    
    # Account status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Abuse tracking
    cancellation_count: Mapped[int] = mapped_column(Integer, default=0)
    refund_count_this_month: Mapped[int] = mapped_column(Integer, default=0)
    
    # FCM token for push notifications
    fcm_token: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, 
        default=datetime.utcnow, 
        onupdate=datetime.utcnow
    )
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Relationships
    social_accounts: Mapped[List["SocialAccount"]] = relationship(
        "SocialAccount", 
        back_populates="user",
        cascade="all, delete-orphan"
    )
    wallet: Mapped["Wallet"] = relationship(
        "Wallet",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan"
    )
    promotions_created: Mapped[List["Promotion"]] = relationship(
        "Promotion",
        back_populates="requester",
        foreign_keys="Promotion.requester_id"
    )
    
    def __repr__(self) -> str:
        return f"<User {self.username} ({self.email})>"


# Import here to avoid circular imports
from app.models.social_account import SocialAccount
from app.models.wallet import Wallet
from app.models.promotion import Promotion
