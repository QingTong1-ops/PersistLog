from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import redis
import redis.asyncio as redis_async

from app.core.config import get_settings

logger = logging.getLogger(__name__)
CHANNEL_PREFIX = "ai:job:"
_sync_client: redis.Redis | None = None


def channel_name(job_id: str) -> str:
    return f"{CHANNEL_PREFIX}{job_id}"


def publish_job_event(job_id: str, event: dict[str, Any]) -> None:
    """Best-effort realtime event for a review job.

    Streaming is an observability aid: if Redis is unavailable the review must
    still complete, so publish failures are logged and ignored.
    """

    payload = json.dumps(event, ensure_ascii=False, default=str)
    global _sync_client
    try:
        if _sync_client is None:
            _sync_client = redis.Redis.from_url(
                get_settings().redis_url, decode_responses=True
            )
        _sync_client.publish(channel_name(job_id), payload)
    except Exception:  # noqa: BLE001
        logger.warning("failed to publish AI job event", exc_info=True)


async def stream_job_events(job_id: str, heartbeat_seconds: float = 15.0) -> AsyncIterator[dict[str, Any]]:
    """Yield published job events, with heartbeats while the job is idle."""

    import asyncio

    client = redis_async.Redis.from_url(get_settings().redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(channel_name(job_id))
    try:
        while True:
            try:
                message = await asyncio.wait_for(
                    pubsub.get_message(ignore_subscribe_messages=True, timeout=heartbeat_seconds),
                    timeout=heartbeat_seconds + 1,
                )
            except TimeoutError:
                yield {"type": "heartbeat"}
                continue
            if message is None:
                yield {"type": "heartbeat"}
                continue
            data = message.get("data")
            if not isinstance(data, str):
                continue
            try:
                event = json.loads(data)
            except ValueError:
                continue
            if isinstance(event, dict):
                yield event
    finally:
        await pubsub.unsubscribe(channel_name(job_id))
        await pubsub.aclose()
        await client.aclose()
