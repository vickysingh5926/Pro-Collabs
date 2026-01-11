"""
Promotion model - the core feature of the platform.
"""
import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Float, DateTime, ForeignKey, Text, Boolean, Enum as SQLEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.types import GUID
import enum

from app.core.database import Base
from app.models.social_account import PlatformEnum


class PromotionStatus(str, enum.Enum):
    """Promotion lifecycle status."""
    DRAFT = "draft"                    # Created but not paid
    PENDING_PAYMENT = "pending_payment"  # Awaiting payment
    OPEN = "open"                      # Paid, seeking promoters
    ASSIGNED = "assigned"              # Promoter accepted
    IN_PROGRESS = "in_progress"        # Promotion started
    PENDING_REVIEW = "pending_review"  # Awaiting requester review
    COMPLETED = "completed"            # Successfully completed
    CANCELLED = "cancelled"            # Cancelled by requester
    EXPIRED = "expired"                # No promoter accepted in time
    DISPUTED = "disputed"              # Under dispute


class Promotion(Base):
    """
    A promotion request created by a user seeking promotion.
    """
    __tablename__ = "promotions"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Requester (person seeking promotion)
    requester_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Assigned promoter (person doing the promotion)
    promoter_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    
    # Promotion details
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    platform: Mapped[PlatformEnum] = mapped_column(
        SQLEnum(PlatformEnum),
        nullable=False
    )
    niche: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Content to promote
    content_url: Mapped[str] = mapped_column(String(500), nullable=False)  # Link to content
    content_type: Mapped[str] = mapped_column(String(50), default="post")  # post, story, reel, video
    
    # Budget (in INR)
    budget: Mapped[float] = mapped_column(Float, nullable=False)
    platform_fee: Mapped[float] = mapped_column(Float, default=0.0)
    
    # Status
    status: Mapped[PromotionStatus] = mapped_column(
        SQLEnum(PromotionStatus),
        default=PromotionStatus.DRAFT
    )
    
    # Free promotion (mutual or ad-supported)
    is_free: Mapped[bool] = mapped_column(Boolean, default=False)
    is_mutual: Mapped[bool] = mapped_column(Boolean, default=False)  # For mutual promotions
    
    # Promotion execution
    promotion_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Promoter's post URL
    meta_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True) # Verification logs, tweet IDs
    
    # Duration tracking
    duration_hours: Mapped[float] = mapped_column(Float, default=24.0)  # Minimum promotion duration
    
    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    assigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Relationships
    requester: Mapped["User"] = relationship(
        "User",
        back_populates="promotions_created",
        foreign_keys=[requester_id]
    )
    promoter: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[promoter_id]
    )
    assignments: Mapped[List["PromotionAssignment"]] = relationship(
        "PromotionAssignment",
        back_populates="promotion",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<Promotion {self.title} ({self.status.value})>"


class PromotionAssignment(Base):
    """
    Tracks promoter assignments to promotions.
    Multiple promoters can be invited, first to accept wins.
    """
    __tablename__ = "promotion_assignments"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # References
    promotion_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("promotions.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    promoter_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Status
    status: Mapped[str] = mapped_column(
        String(20),
        default="pending"  # pending, accepted, rejected, released
    )
    
    # Timestamps
    invited_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    # Relationships
    promotion: Mapped["Promotion"] = relationship("Promotion", back_populates="assignments")
    promoter: Mapped["User"] = relationship("User")
    
    def __repr__(self) -> str:
        return f"<PromotionAssignment promotion={self.promotion_id} promoter={self.promoter_id}>"


# Import to avoid circular imports
from app.models.user import User
