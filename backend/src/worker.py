"""ARQ worker settings and background task definitions."""

from __future__ import annotations

import logging
from arq import cron
from arq.connections import RedisSettings
from src.core.config import settings

logger = logging.getLogger(__name__)


async def check_price_drops(ctx: dict) -> None:
    """Periodic task to check price changes and notify users."""
    logger.info("Executing price drops check task...")


async def refresh_deals(ctx: dict) -> None:
    """Periodic task to refresh deals and discounts."""
    logger.info("Executing refresh deals task...")


async def deliver_password_resets(ctx: dict) -> None:
    # Register ORM relationship targets before opening a worker DB session.
    from src.ai import models as ai_models  # noqa: F401
    from src.budgets import models as budget_models  # noqa: F401
    from src.categories import models as category_models  # noqa: F401
    from src.deals import models as deal_models  # noqa: F401
    from src.transactions import models as transaction_models  # noqa: F401
    from src.auth.password_resets import deliver_pending

    await deliver_pending()


async def startup(ctx: dict) -> None:
    logger.info("ARQ worker started.")


async def shutdown(ctx: dict) -> None:
    logger.info("ARQ worker shutting down.")


class WorkerSettings:
    """ARQ Worker configuration."""

    functions = [check_price_drops, refresh_deals]
    cron_jobs = [cron(deliver_password_resets, second={0, 15, 30, 45}, run_at_startup=True, timeout=90)] if settings.SMTP_HOST else []
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
