"""Poll the Supabase-backed durable queue and process episode jobs."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.database import supabase
from app.services.episode_service import EmailDeliveryError, generate_episode

logger = logging.getLogger(__name__)
POLL_SECONDS = 5
MAX_ATTEMPTS = 3
RETRY_DELAYS_SECONDS = (60, 300)
LEASE_HEARTBEAT_SECONDS = 60


def _claim_job() -> dict | None:
    response = supabase.rpc("claim_episode_job").execute()
    data = response.data
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _heartbeat(job_id: str) -> None:
    supabase.rpc("renew_episode_job_lease", {"p_job_id": job_id}).execute()


def _mark_completed(job_id: str) -> None:
    supabase.table("episode_jobs").update({
        "status": "completed",
        "locked_at": None,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "last_error": None,
    }).eq("id", job_id).execute()


def _mark_failed_or_retry(job: dict, error: Exception) -> None:
    attempts = int(job.get("attempts") or 1)
    now = datetime.now(timezone.utc)
    if attempts < MAX_ATTEMPTS:
        delay = RETRY_DELAYS_SECONDS[min(attempts - 1, len(RETRY_DELAYS_SECONDS) - 1)]
        supabase.table("episode_jobs").update({
            "status": "queued",
            "run_after": (now + timedelta(seconds=delay)).isoformat(),
            "locked_at": None,
            "last_error": str(error)[:4000],
            "updated_at": now.isoformat(),
        }).eq("id", job["id"]).execute()
        # Keep the UI in a queued state for generation retries. If only email
        # delivery failed, preserve the already-generated episode as ready.
        if not isinstance(error, EmailDeliveryError):
            supabase.table("episodes").update({
                "status": "pending",
                "error_message": "A temporary error occurred. This episode will be retried.",
            }).eq("id", job["episode_id"]).execute()
        logger.warning("Episode job %s scheduled for retry %s/%s: %s", job["id"], attempts, MAX_ATTEMPTS, error)
        return

    supabase.table("episode_jobs").update({
        "status": "failed",
        "locked_at": None,
        "last_error": str(error)[:4000],
        "finished_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }).eq("id", job["id"]).execute()
    logger.error(
        "Episode job %s exhausted retries: %s",
        job["id"],
        error,
        exc_info=(type(error), error, error.__traceback__),
    )


async def _lease_heartbeat(job_id: str, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=LEASE_HEARTBEAT_SECONDS)
        except asyncio.TimeoutError:
            try:
                await asyncio.to_thread(_heartbeat, job_id)
            except Exception:
                logger.exception("Could not renew lease for job %s", job_id)


async def _process_job(job: dict) -> None:
    if int(job.get("attempts") or 0) > MAX_ATTEMPTS:
        await asyncio.to_thread(
            _mark_failed_or_retry,
            job,
            RuntimeError("Worker lease expired after the maximum number of attempts"),
        )
        return

    stop_heartbeat = asyncio.Event()
    heartbeat_task = asyncio.create_task(_lease_heartbeat(job["id"], stop_heartbeat))
    try:
        await asyncio.to_thread(
            generate_episode,
            episode_id=str(job["episode_id"]),
            briefing_id=str(job["briefing_id"]),
            topic=job["topic"],
        )
        await asyncio.to_thread(_mark_completed, job["id"])
        logger.info("Episode job completed: %s", job["id"])
    except Exception as error:
        await asyncio.to_thread(_mark_failed_or_retry, job, error)
    finally:
        stop_heartbeat.set()
        await heartbeat_task


async def run_episode_worker(stop_event: asyncio.Event) -> None:
    """Long-running worker. Database RPC locking allows multiple worker instances."""
    logger.info("Episode worker started")
    while not stop_event.is_set():
        try:
            job = await asyncio.to_thread(_claim_job)
            if job:
                await _process_job(job)
                continue
        except Exception:
            logger.exception("Episode worker polling failed")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=POLL_SECONDS)
        except asyncio.TimeoutError:
            pass
    logger.info("Episode worker stopped")
