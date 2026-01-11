"""
User profile API routes.
"""
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.social_account import SocialAccount, PlatformEnum
from app.schemas.user import (
    UserProfileUpdate,
    UserProfileResponse,
    UserPublicProfile,
    UserListResponse,
    SocialAccountCreate,
    SocialAccountResponse,
    FCMTokenUpdate
)


router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserProfileResponse)
async def get_current_user_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current authenticated user's profile.
    """
    # Reload with relationships
    result = await db.execute(
        select(User)
        .options(selectinload(User.social_accounts))
        .where(User.id == current_user.id)
    )
    user = result.scalar_one()
    return user


@router.put("/me", response_model=UserProfileResponse)
async def update_current_user_profile(
    profile_data: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update current user's profile.
    """
    # Check username availability if being changed
    if profile_data.username and profile_data.username != current_user.username:
        result = await db.execute(
            select(User).where(User.username == profile_data.username)
        )
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already taken"
            )
    
    # Validate rate range
    if profile_data.promotion_rate_min is not None and profile_data.promotion_rate_max is not None:
        if profile_data.promotion_rate_min > profile_data.promotion_rate_max:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Minimum rate cannot be greater than maximum rate"
            )
    
    # Update fields
    update_data = profile_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(current_user, field, value)
    
    await db.commit()
    await db.refresh(current_user)
    
    return current_user


@router.get("/{user_id}", response_model=UserPublicProfile)
async def get_user_profile(
    user_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a user's public profile.
    """
    result = await db.execute(
        select(User)
        .options(selectinload(User.social_accounts))
        .where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


@router.get("/", response_model=UserListResponse)
async def list_users(
    niche: Optional[str] = None,
    min_followers: Optional[int] = None,
    platform: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    List users with optional filters for discovery.
    """
    query = select(User).where(User.is_active == True)
    
    # Filter by niche
    if niche:
        query = query.where(User.niches.contains([niche]))
    
    # Search by username
    if search:
        query = query.where(User.username.ilike(f"%{search}%"))
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    
    # Paginate
    query = query.offset((page - 1) * per_page).limit(per_page)
    query = query.options(selectinload(User.social_accounts))
    
    result = await db.execute(query)
    users = result.scalars().all()
    
    return UserListResponse(
        users=users,
        total=total,
        page=page,
        per_page=per_page
    )


# ============= Social Accounts =============

@router.get("/me/social-accounts", response_model=List[SocialAccountResponse])
async def get_social_accounts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current user's linked social accounts.
    """
    result = await db.execute(
        select(SocialAccount).where(SocialAccount.user_id == current_user.id)
    )
    return result.scalars().all()


@router.post("/me/social-accounts", response_model=SocialAccountResponse, status_code=status.HTTP_201_CREATED)
async def add_social_account(
    account_data: SocialAccountCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Link a new social account.
    """
    # Validate platform
    try:
        platform = PlatformEnum(account_data.platform.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid platform. Must be one of: {[p.value for p in PlatformEnum]}"
        )
    
    # Check if already linked
    result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.user_id == current_user.id,
            SocialAccount.platform == platform
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You already have a {platform.value} account linked"
        )
    
    # Create social account
    social_account = SocialAccount(
        user_id=current_user.id,
        platform=platform,
        handle=account_data.handle,
        profile_url=account_data.profile_url,
        follower_count=account_data.follower_count
    )
    db.add(social_account)
    await db.commit()
    await db.refresh(social_account)
    
    return social_account


@router.put("/me/social-accounts/{account_id}", response_model=SocialAccountResponse)
async def update_social_account(
    account_id: UUID,
    account_data: SocialAccountCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a linked social account.
    """
    result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.id == account_id,
            SocialAccount.user_id == current_user.id
        )
    )
    account = result.scalar_one_or_none()
    
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Social account not found"
        )
    
    account.handle = account_data.handle
    account.profile_url = account_data.profile_url
    account.follower_count = account_data.follower_count
    
    await db.commit()
    await db.refresh(account)
    
    return account


@router.delete("/me/social-accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_social_account(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Unlink a social account.
    """
    result = await db.execute(
        select(SocialAccount).where(
            SocialAccount.id == account_id,
            SocialAccount.user_id == current_user.id
        )
    )
    account = result.scalar_one_or_none()
    
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Social account not found"
        )
    
    await db.delete(account)
    await db.commit()


# ============= FCM Token =============

@router.put("/me/fcm-token", status_code=status.HTTP_204_NO_CONTENT)
async def update_fcm_token(
    token_data: FCMTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update user's FCM token for push notifications.
    """
    current_user.fcm_token = token_data.fcm_token
    await db.commit()
