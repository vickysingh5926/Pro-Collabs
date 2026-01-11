"""
Background scheduler for periodic tasks like auto-completing promotions.
"""
import asyncio
from datetime import datetime, timedelta
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_maker
from app.models.promotion import Promotion, PromotionStatus
from app.models.wallet import Wallet, Transaction, TransactionType, TransactionStatus
from app.models.user import User
from app.models.chat import Message
from app.core.websockets import promotion_ws_manager


PLATFORM_FEE_PERCENT = 0.05  # 5% platform fee


async def check_and_complete_promotions():
    """
    Check for in_progress promotions that have been running for 15+ hours
    and automatically mark them as completed with payment release.
    """
    print(f"[Scheduler] Checking for promotions to auto-complete at {datetime.utcnow()}")
    
    async with async_session_maker() as db:
        try:
            # Find promotions that started more than 15 hours ago and are still in_progress
            cutoff_time = datetime.utcnow() - timedelta(hours=15)
            
            result = await db.execute(
                select(Promotion).where(
                    Promotion.status == PromotionStatus.IN_PROGRESS,
                    Promotion.started_at != None,
                    Promotion.started_at <= cutoff_time
                )
            )
            promotions_to_complete = result.scalars().all()
            
            print(f"[Scheduler] Found {len(promotions_to_complete)} promotions to auto-complete")
            
            for promotion in promotions_to_complete:
                # Mark as completed
                promotion.status = PromotionStatus.COMPLETED
                promotion.completed_at = datetime.utcnow()
                
                print(f"[Scheduler] Auto-completing promotion {promotion.id}")
                
                # ===== WALLET UPDATE: Release escrow to promoter =====
                # Calculate platform fee (5%)
                platform_fee = promotion.budget * PLATFORM_FEE_PERCENT
                promoter_payout = promotion.budget - platform_fee
                
                # Get requester's wallet (to deduct from escrow)
                result = await db.execute(
                    select(Wallet).where(Wallet.user_id == promotion.requester_id)
                )
                requester_wallet = result.scalar_one_or_none()
                
                if requester_wallet:
                    # Deduct from requester's escrow
                    requester_wallet.escrow_balance -= promotion.budget
                    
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
                            description=f"Escrow released for auto-completed promotion",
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
                            description=f"Promotion payout (after 5% platform fee) - auto-completed",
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
                            description=f"Platform fee (5%) - auto-completed",
                            promotion_id=promotion.id,
                            completed_at=datetime.utcnow()
                        )
                        db.add(fee_tx)
                        
                        # Update promoter stats
                        result = await db.execute(
                            select(User).where(User.id == promotion.promoter_id)
                        )
                        promoter = result.scalar_one_or_none()
                        if promoter:
                            promoter.total_promotions_done += 1
                
                # Update requester stats
                result = await db.execute(
                    select(User).where(User.id == promotion.requester_id)
                )
                requester = result.scalar_one_or_none()
                if requester:
                    requester.total_promotions_received += 1
                # ===== END WALLET UPDATE =====
                
                # Notify requester
                await promotion_ws_manager.send_notification(
                    user_id=str(promotion.requester_id),
                    title="Promotion Completed! ✅",
                    message=f"Your promotion has been completed after 15 hours.",
                    notification_type="completed",
                    data={
                        "promotion_id": str(promotion.id),
                        "promotion_url": promotion.promotion_url
                    }
                )
                
                # Notify promoter with actual payout amount
                if promotion.promoter_id:
                    await promotion_ws_manager.send_notification(
                        user_id=str(promotion.promoter_id),
                        title="Task Completed! 💰",
                        message=f"Your promotion task is complete. Payment: ₹{promoter_payout:.2f}",
                        notification_type="completed",
                        data={
                            "promotion_id": str(promotion.id),
                            "amount_earned": round(promoter_payout, 2)
                        }
                    )
            
            await db.commit()
            
        except Exception as e:
            print(f"[Scheduler] Error checking promotions: {e}")
            await db.rollback()


async def cleanup_old_messages():
    """
    Delete messages older than 24 hours.
    """
    print(f"[Scheduler] Cleaning up old messages at {datetime.utcnow()}")
    
    async with async_session_maker() as db:
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=24)
            
            result = await db.execute(
                delete(Message).where(Message.created_at < cutoff_time)
            )
            
            deleted_count = result.rowcount
            await db.commit()
            
            if deleted_count > 0:
                print(f"[Scheduler] Deleted {deleted_count} messages older than 24 hours")
                
        except Exception as e:
            print(f"[Scheduler] Error cleaning up messages: {e}")
            await db.rollback()


async def scheduler_loop():
    """
    Background loop that runs the scheduler every 5 minutes.
    """
    print("[Scheduler] Starting background scheduler...")
    
    hour_counter = 0
    
    while True:
        try:
            await check_and_complete_promotions()
            
        except Exception as e:
            print(f"[Scheduler] Error in scheduler loop: {e}")
        
        # Wait 5 minutes before next check
            print(f"[Scheduler] Error in scheduler loop: {e}")
        
        # Wait 5 minutes before next check
        await asyncio.sleep(5 * 60)  # 5 minutes


# Function to start scheduler as a background task
def start_scheduler(app):
    """
    Start the scheduler as a background task when the app starts.
    Call this from main.py lifespan.
    """
    asyncio.create_task(scheduler_loop())
    print("[Scheduler] Background scheduler started")

