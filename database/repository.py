from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload
from config import settings
from database.models import Base, PriceAlert, User

engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


class Repository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_or_create_user(self, tg_id: int, username: str | None) -> User:
        stmt = select(User).where(User.tg_id == tg_id)
        user = await self.session.scalar(stmt)
        if not user:
            user = User(tg_id=tg_id, username=username)
            self.session.add(user)
            await self.session.commit()
            await self.session.refresh(user)
        return user

    async def add_alert(
        self,
        tg_id: int,
        coin_id: str,
        symbol: str,
        coin_name: str,
        condition: str,
        target_price: float,
        initial_price: float,
    ) -> PriceAlert:
        user = await self.get_or_create_user(tg_id, None)
        alert = PriceAlert(
            user_id=user.id,
            coin_id=coin_id,
            symbol=symbol.upper(),
            coin_name=coin_name,
            condition=condition,
            target_price=target_price,
            initial_price=initial_price,
        )
        self.session.add(alert)
        await self.session.commit()
        await self.session.refresh(alert)
        return alert

    async def get_user_alerts(self, tg_id: int) -> list[PriceAlert]:
        stmt = (
            select(PriceAlert)
            .join(User)
            .where(User.tg_id == tg_id, PriceAlert.is_active.is_(True))
            .order_by(PriceAlert.id.desc())
        )
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def delete_alert(self, alert_id: int, tg_id: int) -> bool:
        stmt = (
            select(PriceAlert)
            .join(User)
            .where(PriceAlert.id == alert_id, User.tg_id == tg_id)
        )
        alert = await self.session.scalar(stmt)
        if alert:
            await self.session.delete(alert)
            await self.session.commit()
            return True
        return False

    async def get_all_active_alerts(self) -> list[PriceAlert]:
        stmt = (
            select(PriceAlert)
            .options(selectinload(PriceAlert.user))
            .where(PriceAlert.is_active.is_(True))
        )
        result = await self.session.scalars(stmt)
        return list(result.all())

    async def deactivate_alert(self, alert_id: int) -> None:
        stmt = select(PriceAlert).where(PriceAlert.id == alert_id)
        alert = await self.session.scalar(stmt)
        if alert:
            alert.is_active = False
            await self.session.commit()
