"""
Notifications and Ratings API routes.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.notification import Notification, NotificationType, Rating
from app.models.promotion import Promotion, PromotionStatus
from app.schemas.notification import (
    NotificationResponse,
    NotificationListResponse,
    MarkNotificationRead,
    RatingCreate,
    RatingResponse,
    RatingListResponse,
    ConfidenceScoreResponse
)


router = APIRouter(tags=["Notifications & Ratings"])


# ============= Notifications =============

@router.get("/notifications", response_model=NotificationListResponse)
async def list_notifications(
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List user's notifications.
    """
    query = select(Notification).where(Notification.user_id == current_user.id)
    
    if unread_only:
        query = query.where(Notification.is_read == False)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Count unread
    unread_query = select(func.count()).where(
        Notification.user_id == current_user.id,
        Notification.is_read == False
    )
    unread_count = await db.scalar(unread_query) or 0
    
    # Order by created_at descending and paginate
    query = query.order_by(Notification.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    notifications = result.scalars().all()
    
    return NotificationListResponse(
        notifications=notifications,
        total=total,
        unread_count=unread_count,
        page=page,
        per_page=per_page
    )


@router.put("/notifications/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_notifications_read(
    data: MarkNotificationRead,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Mark notifications as read.
    """
    await db.execute(
        update(Notification)
        .where(
            Notification.id.in_(data.notification_ids),
            Notification.user_id == current_user.id
        )
        .values(is_read=True, read_at=datetime.utcnow())
    )
    await db.commit()


@router.put("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Mark all notifications as read.
    """
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.is_read == False
        )
        .values(is_read=True, read_at=datetime.utcnow())
    )
    await db.commit()


# ============= Ratings =============

@router.post("/ratings", response_model=RatingResponse, status_code=status.HTTP_201_CREATED)
async def create_rating(
    rating_data: RatingCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Rate a user after a promotion.
    Both promoter and requester can rate each other.
    """
    # Get promotion
    result = await db.execute(
        select(Promotion).where(Promotion.id == rating_data.promotion_id)
    )
    promotion = result.scalar_one_or_none()
    
    if not promotion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Promotion not found"
        )
    
    if promotion.status != PromotionStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Can only rate completed promotions"
        )
    
    # Determine who is being rated
    if current_user.id == promotion.requester_id:
        # Requester is rating the promoter
        ratee_id = promotion.promoter_id
        rating_type = "promoter"
    elif current_user.id == promotion.promoter_id:
        # Promoter is rating the requester
        ratee_id = promotion.requester_id
        rating_type = "requester"
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not part of this promotion"
        )
    
    # Check if already rated
    result = await db.execute(
        select(Rating).where(
            Rating.promotion_id == rating_data.promotion_id,
            Rating.rater_id == current_user.id
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You have already rated this promotion"
        )
    
    # Create rating
    rating = Rating(
        rater_id=current_user.id,
        ratee_id=ratee_id,
        promotion_id=rating_data.promotion_id,
        rating_type=rating_type,
        score=rating_data.score,
        review=rating_data.review,
        timeliness_score=rating_data.timeliness_score,
        communication_score=rating_data.communication_score,
        quality_score=rating_data.quality_score
    )
    db.add(rating)
    
    # Update user's average rating
    result = await db.execute(select(User).where(User.id == ratee_id))
    ratee = result.scalar_one()
    
    # Get all ratings for this user of this type
    result = await db.execute(
        select(func.avg(Rating.score)).where(
            Rating.ratee_id == ratee_id,
            Rating.rating_type == rating_type
        )
    )
    avg_score = await db.scalar(result) or rating_data.score
    
    if rating_type == "promoter":
        ratee.promoter_rating = float(avg_score)
    else:
        ratee.requester_rating = float(avg_score)
    
    await db.commit()
    await db.refresh(rating)
    
    # Send notification
    notification = Notification(
        user_id=ratee_id,
        type=NotificationType.RATING_RECEIVED,
        title="New Rating Received",
        body=f"You received a {rating_data.score}-star rating",
        reference_id=rating.id,
        reference_type="rating"
    )
    db.add(notification)
    await db.commit()
    
    return rating


@router.get("/users/{user_id}/ratings", response_model=RatingListResponse)
async def get_user_ratings(
    user_id: UUID,
    rating_type: Optional[str] = None,  # "promoter" or "requester"
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    Get ratings for a user.
    """
    query = select(Rating).where(Rating.ratee_id == user_id)
    
    if rating_type:
        query = query.where(Rating.rating_type == rating_type)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Calculate average
    avg_query = select(func.avg(Rating.score)).where(Rating.ratee_id == user_id)
    if rating_type:
        avg_query = avg_query.where(Rating.rating_type == rating_type)
    average_score = await db.scalar(avg_query) or 0.0
    
    # Order by created_at descending and paginate
    query = query.order_by(Rating.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    ratings = result.scalars().all()
    
    return RatingListResponse(
        ratings=ratings,
        total=total,
        average_score=float(average_score),
        page=page,
        per_page=per_page
    )


# ============= Confidence Score =============

@router.get("/users/{user_id}/confidence", response_model=ConfidenceScoreResponse)
async def get_confidence_score(
    user_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Get user's confidence score breakdown.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Calculate score factors
    factors = {
        "base_score": 100,
        "promoter_rating": user.promoter_rating * 4,  # Max 20 points
        "requester_rating": user.requester_rating * 4,  # Max 20 points
        "cancellation_penalty": -user.cancellation_count * 5,
        "promotions_completed_bonus": min(user.total_promotions_done * 2, 20),
        "account_age_bonus": 0  # Could calculate based on created_at
    }
    
    # Current score
    overall_score = user.confidence_score
    
    return ConfidenceScoreResponse(
        overall_score=overall_score,
        factors=factors
    )
