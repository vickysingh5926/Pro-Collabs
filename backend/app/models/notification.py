"""
Notification and Rating models.
"""
import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Float, Integer, DateTime, ForeignKey, Text, Boolean, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.types import GUID
import enum

from app.core.database import Base


class NotificationType(str, enum.Enum):
    """Types of notifications."""
    PROMOTION_STARTED = "promotion_started"
    PROMOTION_MIDPOINT = "promotion_midpoint"
    PROMOTION_COMPLETED = "promotion_completed"
    PROMOTION_CANCELLED = "promotion_cancelled"
    PROMOTION_ASSIGNED = "promotion_assigned"
    PROMOTION_REQUEST = "promotion_request"
    PAYMENT_RECEIVED = "payment_received"
    PAYMENT_SENT = "payment_sent"
    NEW_MESSAGE = "new_message"
    RATING_RECEIVED = "rating_received"
    SYSTEM = "system"


class Notification(Base):
    """
    Push notification record.
    """
    __tablename__ = "notifications"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Recipient
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Notification content
    type: Mapped[NotificationType] = mapped_column(
        SQLEnum(NotificationType),
        nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Reference to related entity
    reference_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        nullable=True
    )
    reference_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # promotion, chat, etc.
    
    # Deep link for mobile app
    action_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Status
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    is_pushed: Mapped[bool] = mapped_column(Boolean, default=False)  # Was FCM notification sent
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Relationships
    user: Mapped["User"] = relationship("User")
    
    def __repr__(self) -> str:
        return f"<Notification {self.type.value} to {self.user_id}>"


class Rating(Base):
    """
    Rating given after a promotion is completed.
    Both promoter and requester can rate each other.
    """
    __tablename__ = "ratings"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Who is rating
    rater_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Who is being rated
    ratee_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Related promotion
    promotion_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("promotions.id", ondelete="CASCADE"),
        nullable=False
    )
    
    # Rating type
    rating_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "promoter" or "requester"
    
    # Rating details
    score: Mapped[float] = mapped_column(Float, nullable=False)  # 1-5 stars
    review: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Specific criteria (optional detailed ratings)
    timeliness_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    communication_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    
    # Relationships
    rater: Mapped["User"] = relationship("User", foreign_keys=[rater_id])
    ratee: Mapped["User"] = relationship("User", foreign_keys=[ratee_id])
    promotion: Mapped["Promotion"] = relationship("Promotion")
    
    def __repr__(self) -> str:
        return f"<Rating {self.score} from {self.rater_id} to {self.ratee_id}>"


# Import to avoid circular imports
from app.models.user import User
from app.models.promotion import Promotion
