"""
Social account model for linked platforms.
"""
import uuid
from datetime import datetime
from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.types import GUID
import enum

from app.core.database import Base


class PlatformEnum(str, enum.Enum):
    """Supported social media platforms."""
    INSTAGRAM = "instagram"
    TWITTER = "twitter"
    YOUTUBE = "youtube"


class SocialAccount(Base):
    """
    Social media account linked to a user.
    Stores platform info and follower counts.
    """
    __tablename__ = "social_accounts"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Foreign key to user
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Platform info
    platform: Mapped[PlatformEnum] = mapped_column(
        SQLEnum(PlatformEnum),
        nullable=False
    )
    handle: Mapped[str] = mapped_column(String(100), nullable=False)  # @username or channel name
    profile_url: Mapped[str] = mapped_column(String(500), nullable=False)
    
    # Stats (self-declared initially)
    follower_count: Mapped[int] = mapped_column(Integer, default=0)
    
    # Verification status
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )
    
    # Relationship
    user: Mapped["User"] = relationship("User", back_populates="social_accounts")
    
    def __repr__(self) -> str:
        return f"<SocialAccount {self.platform.value}: {self.handle}>"


# Import to avoid circular imports
from app.models.user import User
