"""Optional Redis RQ worker entrypoint (for GENERATION_EXECUTOR=rq).

Run with:
    python -m app.workers.rq_worker
"""

from __future__ import annotations

import logging

from app.core.config import get_settings
from app.core.logging import configure_logging

logger = logging.getLogger("blogcraft.rq_worker")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=settings.is_production)
    if not settings.redis_url:
        raise RuntimeError("REDIS_URL must be configured to run the RQ worker.")

    from redis import Redis
    from rq import Worker

    conn = Redis.from_url(settings.redis_url)
    logger.info("Starting BlogCraft AI RQ worker on queue 'blogcraft'...")
    worker = Worker(["blogcraft"], connection=conn)
    worker.work(with_scheduler=False)


if __name__ == "__main__":
    main()
