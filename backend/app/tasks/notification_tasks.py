"""
Notification-related Celery tasks.
"""
from datetime import datetime, timedelta
from app.tasks.celery_app import celery_app
from app.core.config import settings


@celery_app.task
def send_midpoint_reminders():
    """
    Send midpoint reminder notifications for promotions at 7.5 hours.
    """
    import asyncio
    from sqlalchemy import select, and_
    from app.core.database import async_session_maker
    from app.models.promotion import Promotion, PromotionStatus
    from app.models.notification import Notification, NotificationType
    
    async def _send_reminders():
        async with async_session_maker() as db:
            # Find promotions at midpoint (7-8 hours)
            min_time = datetime.utcnow() - timedelta(hours=8)
            max_time = datetime.utcnow() - timedelta(hours=7)
            
            result = await db.execute(
                select(Promotion).where(
                    and_(
                        Promotion.status == PromotionStatus.IN_PROGRESS,
                        Promotion.started_at > min_time,
                        Promotion.started_at < max_time
                    )
                )
            )
            promotions = result.scalars().all()
            
            sent_count = 0
            for promotion in promotions:
                # Check if reminder already sent
                result = await db.execute(
                    select(Notification).where(
                        and_(
                            Notification.reference_id == promotion.id,
                            Notification.type == NotificationType.PROMOTION_MIDPOINT
                        )
                    )
                )
                if result.scalar_one_or_none():
                    continue
                
                # Send to requester
                notification = Notification(
                    user_id=promotion.requester_id,
                    type=NotificationType.PROMOTION_MIDPOINT,
                    title="Promotion Midpoint",
                    body=f"Your promotion '{promotion.title}' is halfway through!",
                    reference_id=promotion.id,
                    reference_type="promotion"
                )
                db.add(notification)
                sent_count += 1
                
                # Also send to promoter
                if promotion.promoter_id:
                    notification = Notification(
                        user_id=promotion.promoter_id,
                        type=NotificationType.PROMOTION_MIDPOINT,
                        title="Promotion Midpoint",
                        body=f"Your promotion for '{promotion.title}' is halfway through!",
                        reference_id=promotion.id,
                        reference_type="promotion"
                    )
                    db.add(notification)
                
                # TODO: Send push notification via FCM
            
            await db.commit()
            return sent_count
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        count = loop.run_until_complete(_send_reminders())
        return f"Sent {count} midpoint reminders"
    finally:
        loop.close()


@celery_app.task
def send_push_notification(user_id: str, title: str, body: str, data: dict = None):
    """
    Send a push notification via Firebase Cloud Messaging.
    """
    import asyncio
    from uuid import UUID
    from sqlalchemy import select
    from app.core.database import async_session_maker
    from app.models.user import User
    from app.core.config import settings
    
    async def _send():
        # Check if Firebase is configured
        if not settings.FIREBASE_CREDENTIALS_PATH:
            return "Firebase not configured"
        
        async with async_session_maker() as db:
            result = await db.execute(
                select(User).where(User.id == UUID(user_id))
            )
            user = result.scalar_one_or_none()
            
            if not user or not user.fcm_token:
                return "User has no FCM token"
            
            try:
                import firebase_admin
                from firebase_admin import credentials, messaging
                
                # Initialize Firebase if not already done
                if not firebase_admin._apps:
                    cred = credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
                    firebase_admin.initialize_app(cred)
                
                message = messaging.Message(
                    notification=messaging.Notification(
                        title=title,
                        body=body
                    ),
                    data=data or {},
                    token=user.fcm_token
                )
                
                response = messaging.send(message)
                return f"Sent: {response}"
                
            except Exception as e:
                return f"FCM error: {str(e)}"
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_send())
    finally:
        loop.close()


@celery_app.task
def create_and_send_notification(
    user_id: str,
    notification_type: str,
    title: str,
    body: str,
    reference_id: str = None,
    reference_type: str = None,
    send_push: bool = True
):
    """
    Create a notification in database and optionally send push.
    """
    import asyncio
    from uuid import UUID
    from app.core.database import async_session_maker
    from app.models.notification import Notification, NotificationType
    
    async def _create():
        async with async_session_maker() as db:
            notification = Notification(
                user_id=UUID(user_id),
                type=NotificationType(notification_type),
                title=title,
                body=body,
                reference_id=UUID(reference_id) if reference_id else None,
                reference_type=reference_type
            )
            db.add(notification)
            await db.commit()
            
            # Send push notification
            if send_push:
                send_push_notification.delay(user_id, title, body, {
                    "notification_id": str(notification.id),
                    "type": notification_type,
                    "reference_id": reference_id or "",
                    "reference_type": reference_type or ""
                })
            
            return str(notification.id)
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(_create())
    finally:
        loop.close()
