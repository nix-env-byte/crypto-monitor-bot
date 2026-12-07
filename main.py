import asyncio
import logging
from aiogram import Bot, Dispatcher
from config import settings
from database.repository import init_db
from handlers.user_handlers import router as user_router
from services.scheduler import setup_scheduler
from services.scraper import crypto_client


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    )

    await init_db()

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    dp.include_router(user_router)

    scheduler = setup_scheduler(bot)
    scheduler.start()

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown()
        await crypto_client.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
