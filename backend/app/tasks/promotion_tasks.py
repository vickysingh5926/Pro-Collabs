"""
Promotion-related Celery tasks.
"""
from datetime import datetime, timedelta
from app.tasks.celery_app import celery_app
from app.core.config import settings


@celery_app.task
def check_promotion_timeouts():
    """
    Check for promotions that haven't been started within the timeout period.
    Reassigns them and penalizes the promoter.
    """
    import asyncio
    from sqlalchemy import select, and_
    from app.core.database import async_session_maker
    from app.models.promotion import Promotion, PromotionStatus
    from app.models.user import User
    
    async def _check_timeouts():
        async with async_session_maker() as db:
            timeout_threshold = datetime.utcnow() - timedelta(
                hours=settings.PROMOTION_START_TIMEOUT_HOURS
            )
            
            # Find assigned promotions past timeout
            result = await db.execute(
                select(Promotion).where(
                    and_(
                        Promotion.status == PromotionStatus.ASSIGNED,
                        Promotion.assigned_at < timeout_threshold
                    )
                )
            )
            promotions = result.scalars().all()
            
            for promotion in promotions:
                # Penalize promoter
                if promotion.promoter_id:
                    result = await db.execute(
                        select(User).where(User.id == promotion.promoter_id)
                    )
                    promoter = result.scalar_one_or_none()
                    if promoter:
                        promoter.confidence_score = max(0, promoter.confidence_score - 5)
                
                # Reset promotion to open
                promotion.status = PromotionStatus.OPEN
                promotion.promoter_id = None
                promotion.assigned_at = None
            
            await db.commit()
            return len(promotions)
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        count = loop.run_until_complete(_check_timeouts())
        return f"Reassigned {count} timed-out promotions"
    finally:
        loop.close()


@celery_app.task
def recalculate_confidence_scores():
    """
    Recalculate confidence scores for all users based on their activity.
    """
    import asyncio
    from sqlalchemy import select
    from app.core.database import async_session_maker
    from app.models.user import User
    
    async def _recalculate():
        async with async_session_maker() as db:
            result = await db.execute(select(User).where(User.is_active == True))
            users = result.scalars().all()
            
            for user in users:
                # Base score
                score = 100.0
                
                # Rating bonuses (max 20 points each)
                score += min(user.promoter_rating * 4, 20)
                score += min(user.requester_rating * 4, 20)
                
                # Cancellation penalties
                score -= user.cancellation_count * 5
                
                # Activity bonuses
                score += min(user.total_promotions_done * 2, 20)
                score += min(user.total_promotions_received, 10)
                
                # Clamp to 0-100
                user.confidence_score = max(0, min(100, score))
            
            await db.commit()
            return len(users)
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        count = loop.run_until_complete(_recalculate())
        return f"Recalculated scores for {count} users"
    finally:
        loop.close()


@celery_app.task
def reset_monthly_refund_counts():
    """
    Reset monthly refund counts for all users on the 1st of each month.
    """
    import asyncio
    from sqlalchemy import update
    from app.core.database import async_session_maker
    from app.models.user import User
    
    async def _reset():
        async with async_session_maker() as db:
            await db.execute(
                update(User).values(refund_count_this_month=0)
            )
            await db.commit()
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_reset())
        return "Monthly refund counts reset"
    finally:
        loop.close()


@celery_app.task
def process_promotion_completion(promotion_id: str):
    """
    Process promotion completion - calculate and release payments.
    """
    import asyncio
    from uuid import UUID
    from sqlalchemy import select
    from app.core.database import async_session_maker
    from app.models.promotion import Promotion
    from app.models.wallet import Wallet, Transaction, TransactionType, TransactionStatus
    from app.api.payments import calculate_payout
    
    async def _process():
        async with async_session_maker() as db:
            result = await db.execute(
                select(Promotion).where(Promotion.id == UUID(promotion_id))
            )
            promotion = result.scalar_one_or_none()
            
            if not promotion:
                return "Promotion not found"
            
            # Calculate payout
            payout = calculate_payout(promotion)
            
            # Get requester and promoter wallets
            result = await db.execute(
                select(Wallet).where(Wallet.user_id == promotion.requester_id)
            )
            requester_wallet = result.scalar_one_or_none()
            
            if promotion.promoter_id:
                result = await db.execute(
                    select(Wallet).where(Wallet.user_id == promotion.promoter_id)
                )
                promoter_wallet = result.scalar_one_or_none()
            else:
                promoter_wallet = None
            
            # Release escrow
            if requester_wallet:
                requester_wallet.escrow_balance -= promotion.budget
                
                # Refund if any
                if payout.requester_refund > 0:
                    requester_wallet.balance += payout.requester_refund
                    
                    refund_tx = Transaction(
                        wallet_id=requester_wallet.id,
                        type=TransactionType.ESCROW_REFUND,
                        status=TransactionStatus.COMPLETED,
                        amount=payout.requester_refund,
                        description=f"Refund for promotion {promotion.title}",
                        promotion_id=promotion.id
                    )
                    db.add(refund_tx)
            
            # Pay promoter
            if promoter_wallet and payout.promoter_payout > 0:
                promoter_wallet.balance += payout.promoter_payout
                
                payout_tx = Transaction(
                    wallet_id=promoter_wallet.id,
                    type=TransactionType.ESCROW_RELEASE,
                    status=TransactionStatus.COMPLETED,
                    amount=payout.promoter_payout,
                    description=f"Payment for promotion {promotion.title}",
                    promotion_id=promotion.id
                )
                db.add(payout_tx)
            
            await db.commit()
            return f"Processed: Promoter={payout.promoter_payout}, Refund={payout.requester_refund}"
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_process())
    finally:
        loop.close()
