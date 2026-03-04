"""
Celery application configuration.
Uses Redis as broker and result backend with separate queues for different task types.
"""
from celery import Celery
from celery.schedules import crontab
from kombu import Exchange, Queue

from app.config import settings

# Create Celery app
celery_app = Celery(
    "aria",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.ingestion_worker",
        "app.workers.submission_worker",
    ],
)

# ── Queue Configuration ────────────────────────────────────────────────────

default_exchange = Exchange("default", type="direct")
ingestion_exchange = Exchange("ingestion", type="direct")
coding_exchange = Exchange("coding", type="direct")
submission_exchange = Exchange("submission", type="direct")

celery_app.conf.task_queues = (
    Queue("default", default_exchange, routing_key="default"),
    Queue("ingestion", ingestion_exchange, routing_key="ingestion"),
    Queue("coding", coding_exchange, routing_key="coding"),
    Queue("submission", submission_exchange, routing_key="submission"),
)

celery_app.conf.task_default_queue = "default"
celery_app.conf.task_default_exchange = "default"
celery_app.conf.task_default_routing_key = "default"

# ── Task Routing ───────────────────────────────────────────────────────────

celery_app.conf.task_routes = {
    "app.workers.ingestion_worker.process_fhir_pull": {"queue": "ingestion"},
    "app.workers.ingestion_worker.process_file_upload": {"queue": "ingestion"},
    "app.workers.ingestion_worker.run_coding_pipeline": {"queue": "coding"},
    "app.workers.submission_worker.submit_approved_claim": {"queue": "submission"},
    "app.workers.submission_worker.check_claim_statuses": {"queue": "submission"},
    "app.workers.submission_worker.process_eras": {"queue": "submission"},
}

# ── Celery Settings ────────────────────────────────────────────────────────

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Task behavior
    task_acks_late=True,  # Acknowledge after completion (safer for critical tasks)
    task_reject_on_worker_lost=True,
    task_track_started=True,
    # Result expiry (24 hours)
    result_expires=86400,
    # Retry settings
    task_max_retries=3,
    task_default_retry_delay=60,  # 60 seconds
    # Worker settings
    worker_prefetch_multiplier=1,  # One task at a time per worker (important for AI tasks)
    worker_max_tasks_per_child=100,  # Restart worker after 100 tasks (memory management)
    # Rate limiting for AI API calls
    task_annotations={
        "app.workers.ingestion_worker.run_coding_pipeline": {
            "rate_limit": "10/m"  # 10 coding tasks per minute
        },
    },
    # Beat schedule for periodic tasks
    beat_schedule={
        "check-claim-statuses-every-hour": {
            "task": "app.workers.submission_worker.check_claim_statuses",
            "schedule": crontab(minute=0),  # Every hour on the hour
            "options": {"queue": "submission"},
        },
        "process-eras-daily": {
            "task": "app.workers.submission_worker.process_eras",
            "schedule": crontab(hour=6, minute=0),  # 6 AM UTC daily
            "options": {"queue": "submission"},
        },
        "fhir-pull-every-4-hours": {
            "task": "app.workers.ingestion_worker.process_all_fhir_agencies",
            "schedule": crontab(minute=0, hour="*/4"),  # Every 4 hours
            "options": {"queue": "ingestion"},
        },
        "upload-reminder-check-daily": {
            "task": "app.workers.ingestion_worker.check_upload_reminders",
            "schedule": crontab(hour=9, minute=0),  # 9 AM UTC daily
            "options": {"queue": "ingestion"},
        },
    },
)
