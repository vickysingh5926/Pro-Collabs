"""
Admin API routes for platform management.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_admin_user
from app.models.user import User
from app.models.promotion import Promotion, PromotionStatus
from app.models.chat import Block
from app.models.wallet import Transaction


router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/dashboard")
async def get_dashboard_stats(
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get platform dashboard statistics.
    """
    # Total users
    total_users = await db.scalar(select(func.count(User.id)))
    
    # Active users (logged in last 30 days)
    active_users = await db.scalar(
        select(func.count(User.id)).where(
            User.last_login >= datetime.utcnow().replace(day=1)
        )
    )
    
    # Total promotions
    total_promotions = await db.scalar(select(func.count(Promotion.id)))
    
    # Completed promotions
    completed_promotions = await db.scalar(
        select(func.count(Promotion.id)).where(
            Promotion.status == PromotionStatus.COMPLETED
        )
    )
    
    # Cancelled promotions
    cancelled_promotions = await db.scalar(
        select(func.count(Promotion.id)).where(
            Promotion.status == PromotionStatus.CANCELLED
        )
    )
    
    # Total revenue (platform fees)
    total_revenue = await db.scalar(
        select(func.sum(Promotion.platform_fee)).where(
            Promotion.status == PromotionStatus.COMPLETED
        )
    ) or 0
    
    return {
        "users": {
            "total": total_users,
            "active": active_users
        },
        "promotions": {
            "total": total_promotions,
            "completed": completed_promotions,
            "cancelled": cancelled_promotions
        },
        "revenue": {
            "total_platform_fees": float(total_revenue)
        }
    }


@router.get("/users")
async def list_all_users(
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    sort_by: str = Query("created_at", enum=["created_at", "cancellation_count", "confidence_score"]),
    order: str = Query("desc", enum=["asc", "desc"]),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all users with filters for admin.
    """
    query = select(User)
    
    if search:
        query = query.where(
            User.username.ilike(f"%{search}%") | 
            User.email.ilike(f"%{search}%")
        )
    
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Sorting
    sort_column = getattr(User, sort_by)
    if order == "desc":
        query = query.order_by(desc(sort_column))
    else:
        query = query.order_by(sort_column)
    
    # Paginate
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    users = result.scalars().all()
    
    return {
        "users": [
            {
                "id": str(user.id),
                "email": user.email,
                "username": user.username,
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "confidence_score": user.confidence_score,
                "cancellation_count": user.cancellation_count,
                "total_promotions_done": user.total_promotions_done,
                "total_promotions_received": user.total_promotions_received,
                "created_at": user.created_at.isoformat()
            }
            for user in users
        ],
        "total": total,
        "page": page,
        "per_page": per_page
    }


@router.get("/users/top-cancellers")
async def get_top_cancellers(
    limit: int = Query(10, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get users with highest cancellation counts.
    """
    result = await db.execute(
        select(User)
        .where(User.cancellation_count > 0)
        .order_by(desc(User.cancellation_count))
        .limit(limit)
    )
    users = result.scalars().all()
    
    return {
        "users": [
            {
                "id": str(user.id),
                "username": user.username,
                "email": user.email,
                "cancellation_count": user.cancellation_count,
                "confidence_score": user.confidence_score,
                "is_active": user.is_active
            }
            for user in users
        ]
    }


@router.get("/users/blocked")
async def get_blocked_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get users who have been blocked by others (most blocked first).
    """
    # Count blocks per user
    subquery = (
        select(
            Block.blocked_id,
            func.count(Block.id).label("block_count")
        )
        .group_by(Block.blocked_id)
        .subquery()
    )
    
    query = (
        select(User, subquery.c.block_count)
        .join(subquery, User.id == subquery.c.blocked_id)
        .order_by(desc(subquery.c.block_count))
    )
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Paginate
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    rows = result.all()
    
    return {
        "users": [
            {
                "id": str(user.id),
                "username": user.username,
                "email": user.email,
                "block_count": block_count,
                "is_active": user.is_active
            }
            for user, block_count in rows
        ],
        "total": total,
        "page": page,
        "per_page": per_page
    }


@router.post("/users/{user_id}/suspend")
async def suspend_user(
    user_id: UUID,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Suspend a user account.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    if user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot suspend admin users"
        )
    
    user.is_active = False
    await db.commit()
    
    return {"message": "User suspended successfully"}


@router.post("/users/{user_id}/activate")
async def activate_user(
    user_id: UUID,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Activate a suspended user account.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    user.is_active = True
    await db.commit()
    
    return {"message": "User activated successfully"}


@router.post("/users/{user_id}/admin-block")
async def admin_block_user(
    user_id: UUID,
    reason: Optional[str] = None,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Admin block a user from chat (platform-wide block).
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Create admin block
    block = Block(
        blocker_id=current_admin.id,
        blocked_id=user_id,
        reason=reason or "Admin block",
        is_admin_block=True
    )
    db.add(block)
    await db.commit()
    
    return {"message": "User blocked by admin"}


@router.get("/promotions/disputes")
async def get_disputed_promotions(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get promotions that are disputed.
    """
    query = select(Promotion).where(
        Promotion.status == PromotionStatus.DISPUTED
    ).order_by(desc(Promotion.created_at))
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Paginate
    query = query.offset((page - 1) * per_page).limit(per_page)
    query = query.options(
        selectinload(Promotion.requester),
        selectinload(Promotion.promoter)
    )
    
    result = await db.execute(query)
    promotions = result.scalars().all()
    
    return {
        "promotions": [
            {
                "id": str(p.id),
                "title": p.title,
                "budget": p.budget,
                "status": p.status.value,
                "requester": {
                    "id": str(p.requester.id),
                    "username": p.requester.username
                } if p.requester else None,
                "promoter": {
                    "id": str(p.promoter.id),
                    "username": p.promoter.username
                } if p.promoter else None,
                "created_at": p.created_at.isoformat()
            }
            for p in promotions
        ],
        "total": total,
        "page": page,
        "per_page": per_page
    }


@router.post("/promotions/{promotion_id}/resolve")
async def resolve_dispute(
    promotion_id: UUID,
    resolution: str = Query(..., enum=["refund", "payout", "split"]),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Resolve a disputed promotion.
    """
    result = await db.execute(
        select(Promotion).where(Promotion.id == promotion_id)
    )
    promotion = result.scalar_one_or_none()
    
    if not promotion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Promotion not found"
        )
    
    if promotion.status != PromotionStatus.DISPUTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Promotion is not in disputed state"
        )
    
    # Handle resolution
    # In production, this would trigger actual fund transfers
    if resolution == "refund":
        promotion.status = PromotionStatus.CANCELLED
        # TODO: Process full refund to requester
    elif resolution == "payout":
        promotion.status = PromotionStatus.COMPLETED
        promotion.completed_at = datetime.utcnow()
        # TODO: Process full payout to promoter
    elif resolution == "split":
        promotion.status = PromotionStatus.COMPLETED
        promotion.completed_at = datetime.utcnow()
        # TODO: Process 50/50 split
    
    await db.commit()
    
    return {"message": f"Dispute resolved with {resolution}"}
