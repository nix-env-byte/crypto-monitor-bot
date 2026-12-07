import logging
from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database.repository import Repository, async_session
from services.scraper import fetch_prices_batch, format_usd

logger = logging.getLogger(__name__)


async def check_price_alerts_job(bot: Bot) -> None:
    async with async_session() as session:
        repo = Repository(session)
        alerts = await repo.get_all_active_alerts()
        if not alerts:
            return

        coin_ids = [a.coin_id for a in alerts]
        prices = await fetch_prices_batch(coin_ids)
        if not prices:
            return

        for alert in alerts:
            current_price = prices.get(alert.coin_id)
            if current_price is None:
                continue

            triggered = (
                (alert.condition == "above" and current_price >= alert.target_price)
                or (alert.condition == "below" and current_price <= alert.target_price)
            )

            if triggered:
                await repo.deactivate_alert(alert.id)
                direction_emoji = "🚀" if alert.condition == "above" else "🔻"
                condition_label = "reached or exceeded" if alert.condition == "above" else "dropped to or below"

                text = (
                    f"{direction_emoji} <b>Price Alert Triggered!</b>\n\n"
                    f"🪙 <b>Asset:</b> {alert.coin_name} ({alert.symbol})\n"
                    f"🎯 <b>Target:</b> {condition_label} <code>{format_usd(alert.target_price)}</code>\n"
                    f"💵 <b>Current Price:</b> <code>{format_usd(current_price)}</code>\n"
                    f"📌 <i>Alert has been completed and deactivated.</i>"
                )
                try:
                    await bot.send_message(
                        chat_id=alert.user.tg_id,
                        text=text,
                        parse_mode="HTML",
                    )
                except Exception as e:
                    logger.error(f"Failed to send alert to {alert.user.tg_id}: {e}")


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    # Check crypto prices every 60 seconds using a single batched request
    scheduler.add_job(
        check_price_alerts_job,
        trigger="interval",
        seconds=60,
        kwargs={"bot": bot},
        max_instances=1,
    )
    return scheduler
