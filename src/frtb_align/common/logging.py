from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import structlog


def configure_logging() -> str:
    run_id = uuid.uuid4().hex[:12]
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ]
    )
    return run_id


@contextmanager
def stage_timer(stage: str, **context: object) -> Iterator[None]:
    logger = structlog.get_logger().bind(stage=stage, **context)
    start = time.perf_counter()
    logger.info("stage_started")
    try:
        yield
    except Exception:
        logger.exception("stage_failed", elapsed_seconds=round(time.perf_counter() - start, 3))
        raise
    logger.info("stage_finished", elapsed_seconds=round(time.perf_counter() - start, 3))
