"""Create durable episode jobs for scheduled briefings."""

import logging
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.database import supabase

logger = logging.getLogger(__name__)


def _parse_created_at(value: str | None, tz: ZoneInfo) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(tz)
    except (TypeError, ValueError):
        logger.warning("Could not parse briefing created_at=%r", value)
        return None


def enqueue_episode(episode_id: str, briefing_id: str, topic: str) -> None:
    """Insert a durable queue record. Unique episode_id prevents duplicate jobs."""
    supabase.table("episode_jobs").upsert(
        {
            "episode_id": episode_id,
            "briefing_id": briefing_id,
            "topic": topic,
            "status": "queued",
            "run_after": datetime.now(timezone.utc).isoformat(),
        },
        on_conflict="episode_id",
        ignore_duplicates=True,
    ).execute()


def create_episode_for_briefing(briefing: dict) -> str | None:
    """Atomically create today's scheduled episode and its durable job."""
    timezone_name = briefing.get("timezone") or "Asia/Kolkata"
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        logger.exception("Invalid timezone on briefing %s", briefing.get("id"))
        return None

    now_local = datetime.now(tz)
    scheduled_clock = time.fromisoformat(str(briefing["scheduled_time"])[:8])
    scheduled_local = datetime.combine(now_local.date(), scheduled_clock, tzinfo=tz)

    if now_local < scheduled_local:
        return None

    # A briefing created after today's scheduled time should start tomorrow,
    # not immediately on creation. Older briefings are eligible for catch-up.
    created_local = _parse_created_at(briefing.get("created_at"), tz)
    if (
        created_local
        and created_local.date() == now_local.date()
        and created_local > scheduled_local
    ):
        return None

    scheduled_for_utc = scheduled_local.astimezone(timezone.utc).isoformat()
    result = supabase.rpc(
        "enqueue_scheduled_episode",
        {
            "p_briefing_id": briefing["id"],
            "p_user_id": briefing["user_id"],
            "p_topic": briefing["topic"],
            "p_scheduled_for": scheduled_for_utc,
        },
    ).execute()

    episode_id = result.data
    if isinstance(episode_id, list):
        episode_id = episode_id[0] if episode_id else None
    if isinstance(episode_id, dict):
        episode_id = episode_id.get("enqueue_scheduled_episode") or episode_id.get("id")

    if episode_id:
        logger.info("Scheduled episode enqueued: %s", episode_id)
        return str(episode_id)

    logger.warning("No episode ID returned for briefing %s", briefing["id"])
    return None


def check_scheduled_briefings() -> None:
    """Check active briefings and recover today's missed scheduled run."""
    logger.info("Checking scheduled briefings")
    response = (
        supabase.table("briefings")
        .select("id,user_id,topic,scheduled_time,timezone,created_at")
        .eq("active", True)
        .execute()
    )

    for briefing in response.data or []:
        try:
            create_episode_for_briefing(briefing)
        except Exception:
            logger.exception("Could not enqueue briefing %s", briefing.get("id"))
