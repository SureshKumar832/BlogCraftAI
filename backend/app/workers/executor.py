"""Task dispatcher choosing between inline async execution, dedicated DB worker, or Redis RQ."""

from __future__ import annotations

import asyncio
import logging

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.orchestration.pipeline import BlogPipelineOrchestrator

logger = logging.getLogger(__name__)


async def execute_generation_task_async(task_id: str) -> None:
    """Execute one generation task using its own fresh database session."""
    db = SessionLocal()
    try:
        orchestrator = BlogPipelineOrchestrator()
        await orchestrator.run_full_pipeline(db, task_id)
    finally:
        db.close()


def execute_generation_task_sync(task_id: str) -> None:
    """Synchronous entrypoint used by standalone worker processes and RQ."""
    asyncio.run(execute_generation_task_async(task_id))


def dispatch_generation_task(task_id: str) -> str:
    """Enqueue a GenerationTask according to GENERATION_EXECUTOR setting.

    Returns the execution mode used: 'inline', 'worker', or 'rq'.
    """
    settings = get_settings()
    mode = settings.generation_executor

    if mode == "rq":
        if not settings.redis_url:
            logger.warning("GENERATION_EXECUTOR=rq set without REDIS_URL; falling back to DB worker queue.")
            return "worker"
        try:
            from redis import Redis
            from rq import Queue

            conn = Redis.from_url(settings.redis_url)
            q = Queue("blogcraft", connection=conn, default_timeout=1800)
            q.enqueue(execute_generation_task_sync, task_id, job_id=f"blogcraft-{task_id}")
            logger.info("Enqueued task %s onto Redis RQ queue 'blogcraft'.", task_id)
            return "rq"
        except Exception as exc:
            logger.error("Failed to enqueue task %s on RQ (%s); leaving pending for DB worker.", task_id, exc)
            return "worker"

    if mode == "worker":
        # Dedicated worker polls PostgreSQL for status='pending' tasks with locked_by IS NULL
        logger.info("Task %s queued in database for dedicated background worker.", task_id)
        return "worker"

    return "inline"
