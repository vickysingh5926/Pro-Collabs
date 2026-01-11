"""
Celery application configuration.
"""
from celery import Celery
from celery.schedules import crontab

from app.core.config import settings


# Create Celery app
celery_app = Celery(
    "pro_collabs",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.tasks.promotion_tasks",
        "app.tasks.notification_tasks",
        "app.tasks.discovery_tasks"
    ]
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes
    worker_prefetch_multiplier=1,
    result_expires=3600,  # 1 hour
)

# Celery Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    # Check for promotion timeouts every 5 minutes
    "check-promotion-timeouts": {
        "task": "app.tasks.promotion_tasks.check_promotion_timeouts",
        "schedule": 300.0,  # 5 minutes
    },
    
    # Send midpoint reminders every 30 minutes
    "send-midpoint-reminders": {
        "task": "app.tasks.notification_tasks.send_midpoint_reminders",
        "schedule": 1800.0,  # 30 minutes
    },
    
    # Refresh trending content every 6 hours
    "refresh-trending": {
        "task": "app.tasks.discovery_tasks.refresh_trending_cache",
        "schedule": crontab(minute=0, hour="*/6"),
    },
    
    # Recalculate confidence scores daily at 3 AM
    "recalculate-confidence-scores": {
        "task": "app.tasks.promotion_tasks.recalculate_confidence_scores",
        "schedule": crontab(minute=0, hour=3),
    },
    
    # Reset monthly refund counts on 1st of each month
    "reset-monthly-refund-counts": {
        "task": "app.tasks.promotion_tasks.reset_monthly_refund_counts",
        "schedule": crontab(minute=0, hour=0, day_of_month=1),
    },
}
