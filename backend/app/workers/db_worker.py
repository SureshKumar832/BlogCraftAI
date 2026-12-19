"""Dedicated PostgreSQL-backed background worker for Render Worker services.

Run with:
    python -m app.workers.db_worker

Claims pending GenerationTask rows safely and executes them end-to-end with
resumable DB checkpointing. Works without requiring Redis.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import socket
import time

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.models import GenerationTask
from app.orchestration.pipeline import BlogPipelineOrchestrator

logger = logging.getLogger("blogcraft.worker")

_WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"
_shutdown = False


def _handle_signal(signum: int, _frame: object) -> None:
    global _shutdown
    logger.info("Received signal %s; shutting down gracefully after current task.", signum)
    _shutdown = True


def _claim_next_task() -> str | None:
    db = SessionLocal()
    try:
        query = (
            db.query(GenerationTask)
            .filter(GenerationTask.status == "pending", GenerationTask.locked_by.is_(None))
            .order_by(GenerationTask.created_at.asc())
        )
        # Use row-level SKIP LOCKED on PostgreSQL for multi-worker safety
        if db.bind and db.bind.dialect.name == "postgresql":
            query = query.with_for_update(skip_locked=True)
        task = query.first()
        if task is None:
            return None
        task.locked_by = _WORKER_ID
        task.status = "analyzing"
        task.status_message = f"Claimed by worker {_WORKER_ID}."
        db.add(task)
        db.commit()
        return task.id
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main(poll_interval: float = 2.0) -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=settings.is_production)
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info("BlogCraft AI DB worker started (worker_id=%s).", _WORKER_ID)
    orchestrator = BlogPipelineOrchestrator()

    while not _shutdown:
        try:
            task_id = _claim_next_task()
            if task_id is None:
                time.sleep(poll_interval)
                continue

            logger.info("Processing generation task %s...", task_id)
            db = SessionLocal()
            try:
                asyncio.run(orchestrator.run_full_pipeline(db, task_id))
            finally:
                # Release worker lock regardless of outcome
                t = db.query(GenerationTask).filter(GenerationTask.id == task_id).first()
                if t:
                    t.locked_by = None
                    db.add(t)
                    db.commit()
                db.close()
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            time.sleep(poll_interval)

    logger.info("BlogCraft AI DB worker stopped cleanly.")


if __name__ == "__main__":
    main()
