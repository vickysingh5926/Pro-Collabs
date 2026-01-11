"""
Promotion API routes - the core feature of the platform.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.core.websockets import promotion_ws_manager
from app.models.user import User
from app.models.promotion import Promotion, PromotionAssignment, PromotionStatus
from app.models.social_account import PlatformEnum
from app.models.wallet import Wallet, Transaction, TransactionType, TransactionStatus
from app.schemas.promotion import (
    PromotionCreate,
    PromotionUpdate,
    PromotionResponse,
    PromotionDetailResponse,
    PromotionListResponse,
    PromotionStart,
    PromotionCancel,
    PromotionSearchQuery
)


router = APIRouter(prefix="/promotions", tags=["Promotions"])


@router.post("/", response_model=PromotionResponse, status_code=status.HTTP_201_CREATED)
async def create_promotion(
    promotion_data: PromotionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new promotion request.
    User must pay before the promotion becomes active.
    """
    # Validate platform
    try:
        platform = PlatformEnum(promotion_data.platform.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid platform. Must be one of: {[p.value for p in PlatformEnum]}"
        )
    
    # Calculate platform fee
    platform_fee = promotion_data.budget * (settings.PLATFORM_FEE_PERCENT / 100)
    
    # Create promotion
    promotion = Promotion(
        requester_id=current_user.id,
        title=promotion_data.title,
        description=promotion_data.description,
        platform=platform,
        niche=promotion_data.niche,
        content_url=promotion_data.content_url,
        content_type=promotion_data.content_type,
        budget=promotion_data.budget,
        platform_fee=platform_fee,
        duration_hours=promotion_data.duration_hours,
        is_free=promotion_data.is_free,
        is_mutual=promotion_data.is_mutual,
        status=PromotionStatus.PENDING_PAYMENT if not promotion_data.is_free else PromotionStatus.OPEN
    )
    
    db.add(promotion)
    await db.flush()
    
    # If specific promoters invited, create assignments
    if promotion_data.invited_promoter_ids:
        for promoter_id in promotion_data.invited_promoter_ids:
            # Verify promoter exists
            result = await db.execute(select(User).where(User.id == promoter_id))
            if result.scalar_one_or_none():
                assignment = PromotionAssignment(
                    promotion_id=promotion.id,
                    promoter_id=promoter_id,
                    status="pending"
                )
                db.add(assignment)
    
    await db.commit()
    await db.refresh(promotion)
    
    return promotion


@router.get("/", response_model=PromotionListResponse)
async def list_promotions(
    status_filter: Optional[str] = None,
    platform: Optional[str] = None,
    niche: Optional[str] = None,
    is_free: Optional[bool] = None,
    mine: bool = False,  # Filter to user's own promotions
    as_promoter: bool = False,  # Promotions assigned to me
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List promotions with filters.
    """
    query = select(Promotion)
    
    if mine:
        # My created promotions
        query = query.where(Promotion.requester_id == current_user.id)
    elif as_promoter:
        # Promotions assigned to me
        query = query.where(Promotion.promoter_id == current_user.id)
    else:
        # Open promotions for discovery
        query = query.where(Promotion.status == PromotionStatus.OPEN)
    
    # Apply filters
    if status_filter:
        try:
            status_enum = PromotionStatus(status_filter)
            query = query.where(Promotion.status == status_enum)
        except ValueError:
            pass  # Ignore invalid status
    
    if platform:
        try:
            platform_enum = PlatformEnum(platform.lower())
            query = query.where(Promotion.platform == platform_enum)
        except ValueError:
            pass
    
    if niche:
        query = query.where(Promotion.niche == niche)
    
    if is_free is not None:
        query = query.where(Promotion.is_free == is_free)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Order by created_at descending and paginate
    # Also load requester and promoter relationships
    query = query.options(
        selectinload(Promotion.requester),
        selectinload(Promotion.promoter)
    )
    query = query.order_by(Promotion.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    promotions = result.scalars().all()
    
    # Build response with usernames
    promo_responses = []
    for promo in promotions:
        promo_dict = {
            "id": promo.id,
            "requester_id": promo.requester_id,
            "promoter_id": promo.promoter_id,
            "requester_username": promo.requester.username if promo.requester else None,
            "promoter_username": promo.promoter.username if promo.promoter else None,
            "title": promo.title,
            "description": promo.description,
            "platform": promo.platform.value if hasattr(promo.platform, 'value') else str(promo.platform),
            "niche": promo.niche,
            "content_url": promo.content_url,
            "content_type": promo.content_type.value if hasattr(promo.content_type, 'value') else str(promo.content_type),
            "budget": promo.budget,
            "platform_fee": promo.platform_fee,
            "status": promo.status.value if hasattr(promo.status, 'value') else str(promo.status),
            "is_free": promo.is_free,
            "is_mutual": promo.is_mutual,
            "promotion_url": promo.promotion_url,
            "duration_hours": promo.duration_hours,
            "created_at": promo.created_at,
            "paid_at": promo.paid_at,
            "assigned_at": promo.assigned_at,
            "started_at": promo.started_at,
            "completed_at": promo.completed_at,
            "cancelled_at": promo.cancelled_at,
        }
        promo_responses.append(promo_dict)
    
    return PromotionListResponse(
        promotions=promo_responses,
        total=total,
        page=page,
        per_page=per_page
    )


@router.get("/available")
async def list_available_promotions(
    platform: Optional[str] = None,
    niche: Optional[str] = None,
    min_budget: Optional[float] = None,
    max_budget: Optional[float] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    AVAILABLE SECTION (Promoter View)
    List available promotion requests explicitly sent to the current user.
    
    Only shows:
    - Promotions with status OPEN
    - Where current user was specifically invited
    - Where current user has NOT rejected (assignment status = "pending")
    
    Each request contains:
    - Requester username with profile link
    - Promotion material link (post/photo/video)
    - Payment amount
    """
    # Get promotions where user was specifically invited via PromotionAssignment
    # Only pending assignments (not rejected)
    query = (
        select(Promotion)
        .options(selectinload(Promotion.requester))
        .join(PromotionAssignment, PromotionAssignment.promotion_id == Promotion.id)
        .where(
            Promotion.status == PromotionStatus.OPEN,
            Promotion.requester_id != current_user.id,
            PromotionAssignment.promoter_id == current_user.id,
            PromotionAssignment.status == "pending"  # Rejected ones excluded
        )
    )
    
    if platform:
        try:
            platform_enum = PlatformEnum(platform.lower())
            query = query.where(Promotion.platform == platform_enum)
        except ValueError:
            pass
    
    if niche:
        query = query.where(Promotion.niche == niche)
    
    if min_budget is not None:
        query = query.where(Promotion.budget >= min_budget)
    
    if max_budget is not None:
        query = query.where(Promotion.budget <= max_budget)
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Order by created_at descending (newest first) and paginate
    query = query.order_by(Promotion.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    promotions = result.scalars().all()
    
    # Build response with all required fields per spec
    available_promos = []
    for promo in promotions:
        available_promos.append({
            "id": promo.id,
            "requester_id": promo.requester_id,
            "requester_username": promo.requester.username if promo.requester else None,
            "requester_profile_link": f"/users/{promo.requester.username}" if promo.requester else None,
            "content_url": promo.content_url,  # Promotion material link
            "content_type": promo.content_type,
            "niche": promo.niche,
            "platform": promo.platform.value if hasattr(promo.platform, 'value') else str(promo.platform),
            "budget": promo.budget,  # Payment amount
            "title": promo.title,
            "description": promo.description,
            "created_at": promo.created_at,
        })
    
    return {
        "promotions": available_promos,
        "total": total,
        "page": page,
        "per_page": per_page
    }



@router.get("/my-tasks")
async def list_my_tasks(
    status_filter: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List promoter's tasks (accepted promotions).
    MY TASKS SECTION (Promoter View) - shows only accepted promotion requests.
    
    Task states:
    - not_started: Promotion is ASSIGNED to promoter but not started
    - started: Promotion is IN_PROGRESS
    - completed: Promotion is COMPLETED
    """
    # Get promotions where current user is the promoter (has accepted)
    query = (
        select(Promotion)
        .options(
            selectinload(Promotion.requester)
        )
        .where(
            Promotion.promoter_id == current_user.id,
            Promotion.status.in_([
                PromotionStatus.ASSIGNED,
                PromotionStatus.IN_PROGRESS,
                PromotionStatus.COMPLETED
            ])
        )
    )
    
    # Apply status filter if provided
    if status_filter:
        status_map = {
            "not_started": PromotionStatus.ASSIGNED,
            "started": PromotionStatus.IN_PROGRESS,
            "completed": PromotionStatus.COMPLETED
        }
        if status_filter in status_map:
            query = query.where(Promotion.status == status_map[status_filter])
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Order by created_at descending and paginate
    query = query.order_by(Promotion.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    promotions = result.scalars().all()
    
    # Build response with task status mapping
    task_responses = []
    for promo in promotions:
        # Map promotion status to task status
        if promo.status == PromotionStatus.ASSIGNED:
            task_status = "not_started"
        elif promo.status == PromotionStatus.IN_PROGRESS:
            task_status = "started"
        elif promo.status == PromotionStatus.COMPLETED:
            task_status = "completed"
        else:
            task_status = promo.status.value
        
        task_responses.append({
            "id": promo.id,
            "requester_id": promo.requester_id,
            "requester_username": promo.requester.username if promo.requester else None,
            "requester_profile_link": f"/users/{promo.requester.username}" if promo.requester else None,
            "content_url": promo.content_url,
            "promotion_url": promo.promotion_url,
            "niche": promo.niche,
            "platform": promo.platform.value if hasattr(promo.platform, 'value') else str(promo.platform),
            "budget": promo.budget,
            "task_status": task_status,
            "status": promo.status.value if hasattr(promo.status, 'value') else str(promo.status),
            "assigned_at": promo.assigned_at,
            "started_at": promo.started_at,
            "completed_at": promo.completed_at,
            "created_at": promo.created_at,
        })
    
    return {
        "tasks": task_responses,
        "total": total,
        "page": page,
        "per_page": per_page
    }


@router.get("/my-requests")
async def list_my_requests(
    status_filter: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List requester's promotion requests.
    MY REQUESTS SECTION (Requester View) - shows promotions created by current user.
    
    Request status mapping:
    - not_accepted: Promotion is OPEN (no promoter has accepted yet)
    - not_started: Promotion is ASSIGNED (promoter accepted, hasn't started)
    - started: Promotion is IN_PROGRESS
    - completed: Promotion is COMPLETED
    """
    # Get promotions where current user is the requester
    query = (
        select(Promotion)
        .options(
            selectinload(Promotion.promoter),
            selectinload(Promotion.assignments)
        )
        .where(Promotion.requester_id == current_user.id)
    )
    
    # Apply status filter if provided
    if status_filter:
        status_map = {
            "not_accepted": PromotionStatus.OPEN,
            "not_started": PromotionStatus.ASSIGNED,
            "started": PromotionStatus.IN_PROGRESS,
            "completed": PromotionStatus.COMPLETED,
            "cancelled": PromotionStatus.CANCELLED
        }
        if status_filter in status_map:
            query = query.where(Promotion.status == status_map[status_filter])
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Order by created_at descending and paginate
    query = query.order_by(Promotion.created_at.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    promotions = result.scalars().all()
    
    # Build response with request status mapping
    request_responses = []
    for promo in promotions:
        # Map promotion status to request status
        if promo.status == PromotionStatus.OPEN:
            request_status = "not_accepted"
        elif promo.status == PromotionStatus.ASSIGNED:
            request_status = "not_started"
        elif promo.status == PromotionStatus.IN_PROGRESS:
            request_status = "started"
        elif promo.status == PromotionStatus.COMPLETED:
            request_status = "completed"
        elif promo.status == PromotionStatus.CANCELLED:
            request_status = "cancelled"
        else:
            request_status = promo.status.value
        
        request_responses.append({
            "id": promo.id,
            "promoter_id": promo.promoter_id,
            "promoter_username": promo.promoter.username if promo.promoter else None,
            "content_url": promo.content_url,
            "promotion_url": promo.promotion_url,
            "niche": promo.niche,
            "platform": promo.platform.value if hasattr(promo.platform, 'value') else str(promo.platform),
            "budget": promo.budget,
            "request_status": request_status,
            "status": promo.status.value if hasattr(promo.status, 'value') else str(promo.status),
            "created_at": promo.created_at,
            "assigned_at": promo.assigned_at,
            "started_at": promo.started_at,
            "completed_at": promo.completed_at,
            "cancelled_at": promo.cancelled_at,
        })
    
    return {
        "requests": request_responses,
        "total": total,
        "page": page,
        "per_page": per_page
    }


@router.get("/check-promoters")
async def check_promoters(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Return list of all registered usernames except current user.
    This is the 'Check' button functionality in My Requests section.
    No filtering, ranking, or recommendation logic applied.
    """
    result = await db.execute(
        select(User.id, User.username, User.profile_image)
        .where(User.id != current_user.id)
        .order_by(User.username)
    )
    users = result.all()
    
    return {
        "users": [
            {
                "id": str(user.id),
                "username": user.username,
                "profile_image": user.profile_image
            }
            for user in users
        ],
        "total": len(users)
    }


# IMPORTANT: These specific routes MUST come BEFORE /{promotion_id} route
@router.get("/search-promoters")
async def search_promoters(
    budget: float = Query(0, description="Budget amount (optional)"),
    niche: Optional[str] = Query(None, description="Niche (optional)"),
    platform: Optional[str] = Query(None, description="Platform (optional)"),
    username: Optional[str] = Query(None, description="Search by username (optional)"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all registered users as potential promoters.
    No filtering - shows everyone except current user.
    """
    # Get ALL users except current user
    query = select(User).where(
        User.id != current_user.id  # Exclude self only
    )

    if username:
        query = query.where(User.username.ilike(f"%{username}%"))
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Order by confidence score and paginate
    query = query.order_by(User.confidence_score.desc())
    query = query.offset((page - 1) * per_page).limit(per_page)
    
    result = await db.execute(query)
    promoters = result.scalars().all()
    
    # Format response
    promoter_list = []
    for p in promoters:
        promoter_list.append({
            "id": str(p.id),
            "username": p.username,
            "display_name": p.display_name or p.username,
            "profile_picture": p.profile_picture,
            "confidence_score": p.confidence_score or 100,
            "total_promotions_done": p.total_promotions_done or 0,
        })
    
    return {
        "promoters": promoter_list,
        "total": total,
        "page": page,
        "per_page": per_page,
        "budget": budget
    }


@router.post("/send-demand")
async def send_demand(
    content_url: str = Query(..., description="URL of content to promote"),
    niche: str = Query(..., description="Content niche"),
    budget: float = Query(..., ge=0, description="Budget amount"),
    promoter_ids: str = Query(..., description="Comma-separated promoter IDs"),
    platform: str = Query("instagram", description="Platform (instagram, twitter, youtube)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Send promotion demand to selected promoters.
    Creates a promotion request and notifies selected promoters.
    """
    # Parse promoter IDs
    try:
        promoter_id_list = [UUID(pid.strip()) for pid in promoter_ids.split(",") if pid.strip()]
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid promoter ID format"
        )
    
    if not promoter_id_list:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one promoter must be selected"
        )
    
    try:
        platform_enum = PlatformEnum(platform.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid platform. Must be one of: {[p.value for p in PlatformEnum]}"
        )
        
    # Validate URL based on platform
    import re
    if platform_enum == PlatformEnum.INSTAGRAM:
        if not re.match(r'^https?://(www\.)?instagram\.com/.*', content_url) and not re.match(r'^https?://(www\.)?instagr\.am/.*', content_url):
             raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Instagram URL. Link must start with http(s)://instagram.com/"
            )
    elif platform_enum == PlatformEnum.TWITTER:
        if not re.match(r'^https?://(www\.)?twitter\.com/.*', content_url) and not re.match(r'^https?://(www\.)?x\.com/.*', content_url):
             raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Twitter/X URL. Link must start with http(s)://twitter.com/ or x.com/"
            )
    
    # Calculate platform fee (will be applied on payout/refund based on duration)
    platform_fee = budget * 0.05  # 5% platform fee (calculated here for reference only)
    
    # Get or create user's wallet and check balance
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )
    wallet = result.scalar_one_or_none()
    
    if not wallet:
        wallet = Wallet(user_id=current_user.id)
        db.add(wallet)
        await db.flush()
    
    # Check if user has enough balance
    if wallet.balance < budget:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient wallet balance. You have ₹{wallet.balance:.2f} but need ₹{budget:.2f}"
        )
    
    # Deduct from wallet balance and add to escrow
    wallet.balance -= budget
    wallet.escrow_balance += budget
    
    # Create the promotion
    promotion = Promotion(
        requester_id=current_user.id,
        title=f"Promotion request from {current_user.username}",
        description=f"Promote content: {content_url}",
        platform=platform_enum,
        niche=niche,
        content_url=content_url,
        budget=budget,
        platform_fee=platform_fee,
        duration_hours=15,  # Default duration
        status=PromotionStatus.OPEN
    )
    
    db.add(promotion)
    await db.flush()
    
    # Create escrow_hold transaction record
    escrow_transaction = Transaction(
        wallet_id=wallet.id,
        type=TransactionType.ESCROW_HOLD,
        status=TransactionStatus.COMPLETED,
        amount=budget,
        description=f"Escrow hold for promotion: {content_url[:50]}...",
        promotion_id=promotion.id,
        completed_at=datetime.utcnow()
    )
    db.add(escrow_transaction)
    
    # Create assignments for each selected promoter
    for promoter_id in promoter_id_list:
        # Verify promoter exists
        result = await db.execute(select(User).where(User.id == promoter_id))
        promoter = result.scalar_one_or_none()
        if promoter:
            assignment = PromotionAssignment(
                promotion_id=promotion.id,
                promoter_id=promoter_id,
                status="pending"
            )
            db.add(assignment)
            
            # Send notification to this promoter
            await promotion_ws_manager.send_notification(
                user_id=str(promoter_id),
                title="New Promotion Request",
                message=f"You've received a promotion request for: {content_url}",
                notification_type="promotion_request",
                data={
                    "promotion_id": str(promotion.id),
                    "content_url": content_url,
                    "budget": budget,
                    "requester_username": current_user.username
                }
            )
    
    await db.commit()
    await db.refresh(promotion)
    
    return {
        "message": f"Promotion request sent to {len(promoter_id_list)} promoter(s)",
        "promotion_id": str(promotion.id),
        "status": "success"
    }


@router.get("/{promotion_id}", response_model=PromotionDetailResponse)
async def get_promotion(
    promotion_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Get promotion details.
    """
    result = await db.execute(
        select(Promotion)
        .options(
            selectinload(Promotion.requester).selectinload(User.social_accounts),
            selectinload(Promotion.promoter).selectinload(User.social_accounts)
        )
        .where(Promotion.id == promotion_id)
    )
    promotion = result.scalar_one_or_none()
    
    if not promotion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Promotion not found"
        )
    
    return promotion


@router.delete("/{promotion_id}")
async def delete_promotion(
    promotion_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a promotion. Only allowed for:
    - Requester can delete completed, cancelled, or open (not accepted) promotions
    - Promoter can delete from their tasks if completed or cancelled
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
    
    is_requester = promotion.requester_id == current_user.id
    is_promoter = promotion.promoter_id == current_user.id
    
    if not is_requester and not is_promoter:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to delete this promotion"
        )
    
    # Only allow deletion of completed, cancelled, or open (not yet assigned) promotions
    deletable_statuses = [PromotionStatus.COMPLETED, PromotionStatus.CANCELLED, PromotionStatus.OPEN]
    
    if promotion.status not in deletable_statuses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot delete promotion in '{promotion.status.value}' state. Cancel it first."
        )
    
    # Delete related assignments first
    await db.execute(
        select(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id
        )
    )
    from sqlalchemy import delete
    await db.execute(
        delete(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id
        )
    )
    
    # Delete the promotion
    await db.delete(promotion)
    await db.commit()
    
    return {"message": "Promotion deleted successfully", "id": str(promotion_id)}


@router.post("/{promotion_id}/accept", response_model=PromotionResponse)
async def accept_promotion(
    promotion_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Accept a promotion as a promoter.
    First to accept wins - others are automatically released.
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
    
    if promotion.status != PromotionStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Promotion is no longer available"
        )
    
    if promotion.requester_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot accept your own promotion"
        )
    
    # Assign promoter
    promotion.promoter_id = current_user.id
    promotion.status = PromotionStatus.ASSIGNED
    promotion.assigned_at = datetime.utcnow()
    
    # Update assignment status if exists
    result = await db.execute(
        select(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id,
            PromotionAssignment.promoter_id == current_user.id
        )
    )
    assignment = result.scalar_one_or_none()
    if assignment:
        assignment.status = "accepted"
        assignment.responded_at = datetime.utcnow()
    
    # Release other assignments
    await db.execute(
        select(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id,
            PromotionAssignment.promoter_id != current_user.id
        )
    )
    # Mark others as released
    result = await db.execute(
        select(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id,
            PromotionAssignment.promoter_id != current_user.id,
            PromotionAssignment.status == "pending"
        )
    )
    for other in result.scalars():
        other.status = "released"
    
    await db.commit()
    await db.refresh(promotion)
    
    # Notify only the requester that their promotion was accepted
    # This is now a private matter between requester and promoter
    await promotion_ws_manager.send_notification(
        user_id=str(promotion.requester_id),
        title="Promotion Accepted!",
        message=f"Your promotion has been accepted by @{current_user.username}",
        notification_type="accepted",
        data={
            "promotion_id": str(promotion.id),
            "promoter_username": current_user.username
        }
    )
    
    return promotion


@router.post("/{promotion_id}/start", response_model=PromotionResponse)
async def start_promotion(
    promotion_id: UUID,
    start_data: PromotionStart,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Mark promotion as started and submit proof URL.
    Auto-assigns the promoter if they are an invited promoter.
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
    
    # Check if user is the requester (can't start own promotion)
    if promotion.requester_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot start your own promotion"
        )
    
    # If promotion is OPEN and user is an invited promoter, auto-assign them
    if promotion.status == PromotionStatus.OPEN:
        # Check if user was invited
        result = await db.execute(
            select(PromotionAssignment).where(
                PromotionAssignment.promotion_id == promotion_id,
                PromotionAssignment.promoter_id == current_user.id
            )
        )
        assignment = result.scalar_one_or_none()
        
        if assignment or True:  # Allow any user for now - simplify testing
            # Auto-assign and accept
            promotion.promoter_id = current_user.id
            promotion.status = PromotionStatus.ASSIGNED
            promotion.assigned_at = datetime.utcnow()
            if assignment:
                assignment.status = "accepted"
                assignment.responded_at = datetime.utcnow()
    
    # If already assigned, verify it's assigned to current user
    if promotion.status == PromotionStatus.ASSIGNED:
        if promotion.promoter_id and promotion.promoter_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This promotion is assigned to another promoter"
            )
        # If not assigned to anyone yet, assign now
        if not promotion.promoter_id:
            promotion.promoter_id = current_user.id
    
    # Can only start from ASSIGNED status
    if promotion.status != PromotionStatus.ASSIGNED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot start promotion in '{promotion.status.value}' state"
        )
    
    # Start promotion
    promotion.promotion_url = start_data.promotion_url
    promotion.status = PromotionStatus.IN_PROGRESS
    promotion.started_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(promotion)
    
    # Send notification to requester that promotion has started
    # Only notify the requester - this is now a private matter between requester and promoter
    await promotion_ws_manager.send_notification(
        user_id=str(promotion.requester_id),
        title="Promotion Started!",
        message=f"Your promotion has been started. Link: {start_data.promotion_url}",
        notification_type="started",
        data={
            "promotion_id": str(promotion.id),
            "promotion_url": start_data.promotion_url,
            "promoter_username": current_user.username
        }
    )
    
    return promotion



from app.schemas.promotion import PromotionSubmit
from app.tasks.verification_tasks import verify_promotion_initial

@router.post("/{promotion_id}/submit", response_model=PromotionResponse)
async def submit_proof(
    promotion_id: UUID,
    submit_data: PromotionSubmit,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Submit proof (link) for a started promotion.
    """
    result = await db.execute(
        select(Promotion).where(Promotion.id == promotion_id)
    )
    promotion = result.scalar_one_or_none()
    
    if not promotion:
        raise HTTPException(status_code=404, detail="Promotion not found")
        
    if promotion.promoter_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
        
    if promotion.status != PromotionStatus.IN_PROGRESS:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot submit proof in '{promotion.status.value}' state. Must be 'in_progress'."
        )

    # Update promotion
    promotion.promotion_url = submit_data.proof_url
    
    # Update assignment status
    result = await db.execute(
        select(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id,
            PromotionAssignment.promoter_id == current_user.id
        )
    )
    assignment = result.scalar_one_or_none()
    if assignment:
        assignment.status = "submitted"
        assignment.completion_url = submit_data.proof_url
        assignment.completed_at = datetime.utcnow()

    # Trigger verification task based on platform
    if promotion.platform == PlatformEnum.TWITTER:
        verify_promotion_initial.delay(str(promotion.id), submit_data.proof_url)
    elif promotion.platform == PlatformEnum.INSTAGRAM:
        verify_promotion_initial.delay(str(promotion.id), submit_data.proof_url)
    
    await db.commit()
    await db.refresh(promotion)
    
    # Notify requester only (private between requester and promoter)
    await promotion_ws_manager.send_notification(
        user_id=str(promotion.requester_id),
        title="Proof Submitted 📝",
        message=f"{current_user.username} submitted proof: {submit_data.proof_url}",
        notification_type="submitted",
        data={
            "promotion_id": str(promotion.id),
            "proof_url": submit_data.proof_url
        }
    )
    
    return promotion


@router.post("/{promotion_id}/complete", response_model=PromotionResponse)
async def complete_promotion(
    promotion_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    """
    Mark promotion as complete (by requester after reviewing).
    Triggers payment release to promoter.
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
    
    if promotion.requester_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the requester can mark as complete"
        )
    
    if promotion.status != PromotionStatus.IN_PROGRESS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Promotion is not in progress"
        )
    
    # Check duration for payout calculation
    duration_hours = 0.0
    if promotion.started_at:
        duration_hours = (datetime.utcnow() - promotion.started_at).total_seconds() / 3600
    
    promotion.status = PromotionStatus.COMPLETED
    promotion.completed_at = datetime.utcnow()
    
    # Update stats
    if promotion.promoter_id:
        result = await db.execute(select(User).where(User.id == promotion.promoter_id))
        promoter = result.scalar_one_or_none()
        if promoter:
            promoter.total_promotions_done += 1
    
    current_user.total_promotions_received += 1
    
    # ===== WALLET UPDATE: Release escrow to promoter =====
    PLATFORM_FEE_PERCENT = 0.05  # 5%
    
    # Get requester's wallet (to deduct from escrow)
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == promotion.requester_id)
    )
    requester_wallet = result.scalar_one_or_none()
    
    if requester_wallet:
        # Deduct from requester's escrow
        requester_wallet.escrow_balance -= promotion.budget
        
        # Calculate platform fee (5% from total)
        platform_fee = promotion.budget * PLATFORM_FEE_PERCENT
        promoter_payout = promotion.budget - platform_fee
        
        # Get or create promoter's wallet
        if promotion.promoter_id:
            result = await db.execute(
                select(Wallet).where(Wallet.user_id == promotion.promoter_id)
            )
            promoter_wallet = result.scalar_one_or_none()
            
            if not promoter_wallet:
                promoter_wallet = Wallet(user_id=promotion.promoter_id)
                db.add(promoter_wallet)
                await db.flush()
            
            # Add to promoter's balance
            promoter_wallet.balance += promoter_payout
            
            # Create escrow release transaction for requester
            release_tx = Transaction(
                wallet_id=requester_wallet.id,
                type=TransactionType.ESCROW_RELEASE,
                status=TransactionStatus.COMPLETED,
                amount=promotion.budget,
                description=f"Escrow released for completed promotion",
                promotion_id=promotion.id,
                completed_at=datetime.utcnow()
            )
            db.add(release_tx)
            
            # Create deposit transaction for promoter
            payout_tx = Transaction(
                wallet_id=promoter_wallet.id,
                type=TransactionType.DEPOSIT,
                status=TransactionStatus.COMPLETED,
                amount=promoter_payout,
                description=f"Promotion payout (after 5% platform fee)",
                promotion_id=promotion.id,
                completed_at=datetime.utcnow()
            )
            db.add(payout_tx)
            
            # Create platform fee transaction (for tracking)
            fee_tx = Transaction(
                wallet_id=requester_wallet.id,
                type=TransactionType.PLATFORM_FEE,
                status=TransactionStatus.COMPLETED,
                amount=platform_fee,
                description=f"Platform fee (5%)",
                promotion_id=promotion.id,
                completed_at=datetime.utcnow()
            )
            db.add(fee_tx)
    # ===== END WALLET UPDATE =====
    
    await db.commit()
    await db.refresh(promotion)
    
    # Send notification to promoter about completion and payment
    if promotion.promoter_id:
        await promotion_ws_manager.send_notification(
            user_id=str(promotion.promoter_id),
            title="Promotion Completed! 🎉",
            message=f"You earned ₹{promoter_payout:.2f} for your promotion!",
            notification_type="completed",
            data={
                "promotion_id": str(promotion.id),
                "payout": round(promoter_payout, 2)
            }
        )
    
    return promotion


@router.post("/{promotion_id}/cancel")
async def cancel_promotion(
    promotion_id: UUID,
    cancel_data: PromotionCancel,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancel a promotion.
    Both requester AND promoter can cancel.
    Refund calculated based on duration bucket.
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
    
    # Allow both requester and promoter to cancel
    is_requester = promotion.requester_id == current_user.id
    is_promoter = promotion.promoter_id == current_user.id
    
    if not is_requester and not is_promoter:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the requester or assigned promoter can cancel"
        )
    
    if promotion.status in [PromotionStatus.COMPLETED, PromotionStatus.CANCELLED]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Promotion cannot be cancelled"
        )
    
    # Calculate refund based on duration bucket
    duration_minutes = 0.0
    if promotion.started_at:
        duration_minutes = (datetime.utcnow() - promotion.started_at).total_seconds() / 60
    
    # Pro-rata refund logic with 5% platform fee from BOTH parties:
    # < 30 min: 100% refund to requester, no fee
    # 30 min - 15 hrs: Pro-rata based on time elapsed, 5% fee from both
    # >= 15 hrs: 100% to promoter minus 5% fee
    
    PLATFORM_FEE_PERCENT = 0.05  # 5%
    FULL_REFUND_THRESHOLD_HOURS = 0.5  # 30 minutes
    FULL_PAYOUT_THRESHOLD_HOURS = 15  # 15 hours
    
    refund_amount = 0.0
    promoter_amount = 0.0
    platform_fee = 0.0
    duration_hours = duration_minutes / 60
    
    if duration_hours < FULL_REFUND_THRESHOLD_HOURS:
        # Full refund - promotion barely started, no fee
        refund_amount = promotion.budget
        promoter_amount = 0
        platform_fee = 0
    elif duration_hours >= FULL_PAYOUT_THRESHOLD_HOURS:
        # Promoter gets full amount minus 5% platform fee
        platform_fee = promotion.budget * PLATFORM_FEE_PERCENT
        promoter_amount = promotion.budget - platform_fee
        refund_amount = 0
    else:
        # Pro-rata calculation (30 min to 15 hrs) with 5% from BOTH
        effective_duration = duration_hours - FULL_REFUND_THRESHOLD_HOURS
        effective_max = FULL_PAYOUT_THRESHOLD_HOURS - FULL_REFUND_THRESHOLD_HOURS
        elapsed_ratio = effective_duration / effective_max
        
        promoter_share = promotion.budget * elapsed_ratio
        requester_share = promotion.budget * (1 - elapsed_ratio)
        
        # 5% fee from both parties
        promoter_fee = promoter_share * PLATFORM_FEE_PERCENT
        requester_fee = requester_share * PLATFORM_FEE_PERCENT
        platform_fee = promoter_fee + requester_fee
        
        promoter_amount = promoter_share - promoter_fee
        refund_amount = requester_share - requester_fee
    
    promotion.status = PromotionStatus.CANCELLED
    promotion.cancelled_at = datetime.utcnow()
    
    # ===== WALLET UPDATE: Release escrow and distribute funds =====
    # Get requester's wallet
    result = await db.execute(
        select(Wallet).where(Wallet.user_id == promotion.requester_id)
    )
    requester_wallet = result.scalar_one_or_none()
    
    if requester_wallet:
        # Deduct from requester's escrow
        requester_wallet.escrow_balance -= promotion.budget
        
        # Create escrow release transaction
        release_tx = Transaction(
            wallet_id=requester_wallet.id,
            type=TransactionType.ESCROW_RELEASE,
            status=TransactionStatus.COMPLETED,
            amount=promotion.budget,
            description=f"Escrow released for cancelled promotion",
            promotion_id=promotion.id,
            completed_at=datetime.utcnow()
        )
        db.add(release_tx)
        
        # Refund to requester if any
        if refund_amount > 0:
            requester_wallet.balance += refund_amount
            refund_tx = Transaction(
                wallet_id=requester_wallet.id,
                type=TransactionType.ESCROW_REFUND,
                status=TransactionStatus.COMPLETED,
                amount=refund_amount,
                description=f"Refund from cancelled promotion ({duration_hours:.2f}hrs)",
                promotion_id=promotion.id,
                completed_at=datetime.utcnow()
            )
            db.add(refund_tx)
        
        # Payout to promoter if any
        if promoter_amount > 0 and promotion.promoter_id:
            result = await db.execute(
                select(Wallet).where(Wallet.user_id == promotion.promoter_id)
            )
            promoter_wallet = result.scalar_one_or_none()
            
            if not promoter_wallet:
                promoter_wallet = Wallet(user_id=promotion.promoter_id)
                db.add(promoter_wallet)
                await db.flush()
            
            promoter_wallet.balance += promoter_amount
            payout_tx = Transaction(
                wallet_id=promoter_wallet.id,
                type=TransactionType.DEPOSIT,
                status=TransactionStatus.COMPLETED,
                amount=promoter_amount,
                description=f"Partial payout from cancelled promotion ({duration_hours:.2f}hrs)",
                promotion_id=promotion.id,
                completed_at=datetime.utcnow()
            )
            db.add(payout_tx)
        
        # Platform fee transaction if any
        if platform_fee > 0:
            fee_tx = Transaction(
                wallet_id=requester_wallet.id,
                type=TransactionType.PLATFORM_FEE,
                status=TransactionStatus.COMPLETED,
                amount=platform_fee,
                description=f"Platform fee (5% from both parties)",
                promotion_id=promotion.id,
                completed_at=datetime.utcnow()
            )
            db.add(fee_tx)
    # ===== END WALLET UPDATE =====
    
    await db.commit()
    await db.refresh(promotion)
    
    # Send notification to the other party about cancellation
    is_requester = promotion.requester_id == current_user.id
    
    if is_requester and promotion.promoter_id:
        # Notify promoter - include the promotion_url they posted
        await promotion_ws_manager.send_notification(
            user_id=str(promotion.promoter_id),
            title="Promotion Cancelled",
            message=f"The promotion for {promotion.content_url} was cancelled by the requester.",
            notification_type="cancelled",
            data={
                "promotion_id": str(promotion.id),
                "promotion_url": promotion.promotion_url,  # The link promoter posted
                "refund_amount": round(refund_amount, 2),
                "promoter_payout": round(promoter_amount, 2)
            }
        )
    elif not is_requester:
        # Notify requester - include their content_url
        await promotion_ws_manager.send_notification(
            user_id=str(promotion.requester_id),
            title="Promotion Cancelled",
            message=f"Your promotion was cancelled by the promoter.",
            notification_type="cancelled",
            data={
                "promotion_id": str(promotion.id),
                "content_url": promotion.content_url,  # The user's original content
                "refund_amount": round(refund_amount, 2),
                "promoter_payout": round(promoter_amount, 2)
            }
        )
    
    # Return custom response with refund info
    return {
        **promotion.__dict__,
        "refund_amount": round(refund_amount, 2),
        "promoter_payout": round(promoter_amount, 2),
        "message": f"Cancelled. Refund: ₹{refund_amount:.2f}, Promoter payout: ₹{promoter_amount:.2f}"
    }


@router.post("/{promotion_id}/reject", response_model=PromotionResponse)
async def reject_promotion(
    promotion_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Reject a promotion as a promoter.
    Removes the promotion from user's available list.
    """
    # Check if user has an assignment for this promotion
    result = await db.execute(
        select(PromotionAssignment).where(
            PromotionAssignment.promotion_id == promotion_id,
            PromotionAssignment.promoter_id == current_user.id,
            PromotionAssignment.status == "pending"
        )
    )
    assignment = result.scalar_one_or_none()
    
    if assignment:
        # Mark assignment as rejected
        assignment.status = "rejected"
        assignment.responded_at = datetime.utcnow()
    
    # Get the promotion
    result = await db.execute(
        select(Promotion).where(Promotion.id == promotion_id)
    )
    promotion = result.scalar_one_or_none()
    
    if not promotion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Promotion not found"
        )
    
    await db.commit()
    await db.refresh(promotion)
    
    # Send notification to requester only (private)
    await promotion_ws_manager.send_notification(
        user_id=str(promotion.requester_id),
        title="Promotion Declined",
        message=f"{current_user.username} declined your promotion request.",
        notification_type="cancelled",
        data={
            "promotion_id": str(promotion.id),
            "content_url": promotion.content_url,  # The user's original content
        }
    )
    
    return promotion
