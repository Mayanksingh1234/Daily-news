import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler

from app.services.background_jobs import check_scheduled_briefings

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler(timezone="UTC")


def start_scheduler() -> None:
    if scheduler.running:
        return
    interval = max(15, int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "60")))
    scheduler.add_job(
        check_scheduled_briefings,
        "interval",
        seconds=interval,
        id="briefing_scheduler",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=300,
    )
    scheduler.start()
    # Run once on startup so briefings missed during downtime can be recovered.
    scheduler.add_job(
        check_scheduled_briefings,
        id="briefing_startup_recovery",
        replace_existing=True,
    )
    logger.info("Briefing scheduler started (interval=%ss)", interval)


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Briefing scheduler stopped")
