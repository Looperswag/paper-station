"""APScheduler 定时任务：白天多次增量采集 + 每晚 22:00 出 Top5 并推送。

本机休眠错过触发时，靠 misfire_grace_time + coalesce 在下次启动补跑一次。
"""
from __future__ import annotations

import logging

from app.persistence.store import Store
from app.services.pipeline_service import PipelineService
from app.utils.config import Config

logger = logging.getLogger(__name__)


def start_scheduler(config: Config, store: Store):
    """注册并启动后台调度器，返回 scheduler（供 FastAPI 生命周期管理）。"""
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        logger.warning("未安装 APScheduler，定时任务未启动。`pip install APScheduler` 可启用。")
        return None

    tz = config.get("SCHEDULE_TIMEZONE", "Asia/Shanghai")
    service = PipelineService(config, store)
    scheduler = BackgroundScheduler(timezone=tz)

    collect_hours = ",".join(config.get_list("COLLECT_HOURS", ["9", "15", "21"]))
    scheduler.add_job(
        service.collect_only,
        CronTrigger(hour=collect_hours, minute=0, timezone=tz),
        id="collect",
        misfire_grace_time=3600,
        coalesce=True,
        replace_existing=True,
    )

    scheduler.add_job(
        service.rebuild_profile,
        CronTrigger(
            hour=config.get_int("PROFILE_REBUILD_HOUR", 21),
            minute=config.get_int("PROFILE_REBUILD_MINUTE", 30),
            timezone=tz,
        ),
        id="profile_rebuild",
        misfire_grace_time=3600,
        coalesce=True,
        replace_existing=True,
    )

    scheduler.add_job(
        lambda: service.run(push=True),
        CronTrigger(
            hour=config.get_int("DIGEST_PUSH_HOUR", 22),
            minute=config.get_int("DIGEST_PUSH_MINUTE", 0),
            timezone=tz,
        ),
        id="digest",
        misfire_grace_time=3600,
        coalesce=True,
        replace_existing=True,
    )

    scheduler.start()
    logger.info("调度器已启动：采集 @%s 时，推送 @%02d:%02d（%s）", collect_hours,
                config.get_int("DIGEST_PUSH_HOUR", 22), config.get_int("DIGEST_PUSH_MINUTE", 0), tz)
    return scheduler
