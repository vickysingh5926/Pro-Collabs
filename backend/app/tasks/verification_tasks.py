
from app.tasks.celery_app import celery_app
from app.core.database import async_session_maker
from app.services.twitter import twitter_service
from app.services.instagram import instagram_service
from app.models.promotion import Promotion, PromotionStatus
from app.models.user import User
from app.core.websockets import promotion_ws_manager
from sqlalchemy import select
from datetime import datetime, timedelta
import asyncio
import re

@celery_app.task
def verify_promotion_initial(promotion_id: str, proof_url: str):
    """
    Perform initial verification of a submitted promotion (Twitter/Instagram).
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_verify_initial(promotion_id, proof_url))
    finally:
        loop.close()

async def _verify_initial(promotion_id: str, proof_url: str):
    async with async_session_maker() as db:
        # Fetch promotion with relations
        result = await db.execute(
            select(Promotion).where(Promotion.id == promotion_id)
        )
        promotion = result.scalar_one_or_none()
        
        if not promotion or not promotion.promoter_id:
            return "Promotion invalid"

        # Fetch requester and promoter
        requester = await db.get(User, promotion.requester_id)
        promoter = await db.get(User, promotion.promoter_id)

        # Determine Platform and Verify
        if promotion.platform == PlatformEnum.TWITTER:
             # ... (Keep existing Twitter logic, indented if necessary, but here we just branch)
             # Reuse existing extraction logic but ensure it's safe
             tweet_id_match = re.search(r'(?:twitter|x)\.com\/\w+\/status\/(\d+)', proof_url)
             if not tweet_id_match:
                  await _fail_verification(db, promotion, "Invalid Tweet URL format")
                  return "Invalid URL"
             tweet_id = tweet_id_match.group(1)
             
             # ... [Simplified for brevity - assuming we keep the block or replace it? 
             # The tool requires precise replacement. Let's wrap the existing logic or simpler: use a helper]
             
             # Actually, to avoid massive indentation changes/conflicts, let's keep the existing flow but add a check at the top.
             pass # Logic continues below
        
        # New: Instagram Logic
        if promotion.platform == PlatformEnum.INSTAGRAM:
            is_valid_format = await instagram_service.validate_post_url(proof_url)
            if not is_valid_format:
                 await _fail_verification(db, promotion, "Invalid Instagram URL format")
                 return "Invalid URL"
            
            # Basic existence check
            exists = await instagram_service.verify_post_exists(proof_url)
            if exists:
                await _mark_verified(db, promotion, {"url": proof_url, "verified": True}, "Instagram Post")
                return "Verification Successful"
            else:
                await _fail_verification(db, promotion, "Instagram post verification failed")
                return "Verification Failed"

        # Twitter Logic (Original) - Only run if platform is Twitter
        if promotion.platform == PlatformEnum.TWITTER:
            tweet_id_match = re.search(r'(?:twitter|x)\.com\/\w+\/status\/(\d+)', proof_url)
            if not tweet_id_match:
                 await _fail_verification(db, promotion, "Invalid Tweet URL format")
                 return "Invalid URL"
            
            tweet_id = tweet_id_match.group(1)
            promotion_type = promotion.content_type

            is_valid = False
            
            if "Direct Tweet" in promotion_type:
                is_valid = await twitter_service.verify_direct_tweet(
                    tweet_id, promoter.username, requester.username
                )
            elif "Retweet" in promotion_type:
                 original_match = re.search(r'status\/(\d+)', promotion.content_url)
                 if original_match:
                     is_valid = await twitter_service.verify_retweet(
                         tweet_id, original_match.group(1), promoter.username
                     )
            elif "Quote Tweet" in promotion_type:
                 original_match = re.search(r'status\/(\d+)', promotion.content_url)
                 if original_match:
                     is_valid = await twitter_service.verify_quote_tweet(
                         tweet_id, original_match.group(1), promoter.username
                     )
            else:
                 data = await twitter_service.verify_tweet_exists(tweet_id)
                 is_valid = data is not None

            if is_valid:
                await _mark_verified(db, promotion, {'tweet_id': tweet_id}, "Twitter Promotion")
                # Schedule re-check
                verify_promotion_scheduled.apply_async(args=[promotion_id], countdown=7.5 * 3600)
                return "Verification Successful"
            else:
                await _fail_verification(db, promotion, "Twitter API verification failed")
                return "Verification Failed"

async def _mark_verified(db, promotion, meta_data, description):
    promotion.status = PromotionStatus.PENDING_REVIEW
    meta = promotion.meta_data or {}
    meta['verification'] = {
        'verified_at': datetime.utcnow().isoformat(),
        'status': 'verified',
        'data': meta_data
    }
    promotion.meta_data = meta
    promotion.assignment.status = "submitted"
    
    # Note: Not sending notification here to avoid duplicates.
    # The submit_proof endpoint already notifies the requester.
    await db.commit()

async def _fail_verification(db, promotion, reason):
    # Reject submission? Or just warn?
    # Logic: Keep in started state, notify promoter
    await promotion_ws_manager.send_notification(
        str(promotion.promoter_id),
        "Verification Failed ❌",
        f"Your specific proof could not be verified: {reason}",
        "error"
    )
    # Could revert status if needed
    
@celery_app.task
def verify_promotion_scheduled(promotion_id: str):
    """
    Re-verify valid existence at 7.5h and 15h.
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_verify_scheduled(promotion_id))
    finally:
        loop.close()

async def _verify_scheduled(promotion_id: str):
    async with async_session_maker() as db:
        result = await db.execute(select(Promotion).where(Promotion.id == promotion_id))
        promotion = result.scalar_one_or_none()
        
        if not promotion or not promotion.meta_data: return

        tweet_data = promotion.meta_data.get('twitter_verification')
        if not tweet_data or tweet_data.get('status') != 'verified': return

        tweet_id = tweet_data.get('tweet_id')
        
        # Check existence only
        exists = await twitter_service.verify_tweet_exists(tweet_id)
        
        if not exists:
            # Mark invalid?
            tweet_data['status'] = 'failed_recheck'
            tweet_data['failed_at'] = datetime.utcnow().isoformat()
            promotion.meta_data = tweet_data
            
            # Notify
            await promotion_ws_manager.send_notification(
                str(promotion.promoter_id),
                "Promotion Issue ⚠️",
                "Your verified tweet seems to have been deleted.",
                "warning"
            )
        else:
            tweet_data['check_count'] += 1
            tweet_data['last_checked'] = datetime.utcnow().isoformat()
            promotion.meta_data = tweet_data
            
            # Schedule next if this was the 7.5h check
            if tweet_data['check_count'] == 2: # 1st initial, 2nd is 7.5h
                 verify_promotion_scheduled.apply_async(args=[promotion_id], countdown=7.5 * 3600)

        await db.commit()

