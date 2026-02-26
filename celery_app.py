from __future__ import annotations

from celery import Celery

from core.config import settings


def make_celery() -> Celery:
    broker = settings.redis_url or "redis://localhost:6379/0"
    backend = settings.redis_url or "redis://localhost:6379/1"
    celery = Celery(
        "legalmind_tasks",
        broker=broker,
        backend=backend,
    )
    celery.conf.update(task_track_started=True, task_serializer="json", result_serializer="json")
    return celery


celery_app = make_celery()
