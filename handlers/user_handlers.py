import csv
import io
from datetime import datetime, timezone
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from database.repository import Repository, async_session
from services.scraper import fetch_prices_batch, fetch_top_movers, format_usd, resolve_coin

router = Router()


class AlertFSM(StatesGroup):
    waiting_for_coin = State()
    waiting_for_target = State()


def get_main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Market Overview"), KeyboardButton(text="🔍 Check Coin")],
            [KeyboardButton(text="🔔 Set Price Alert"), KeyboardButton(text="📋 My Alerts")],
            [KeyboardButton(text="📥 Export CSV")],
        ],
        resize_keyboard=True,
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    async with async_session() as session:
        repo = Repository(session)
        await repo.get_or_create_user(message.from_user.id, message.from_user.username)

    await message.answer(
        "⚡ <b>Crypto Market Sentinel</b>\n\n"
        "Real-time cryptocurrency tracker and automated price alert engine:\n"
        "• <b>Market Overview</b> — live top coins & 24h performance\n"
        "• <b>Check Coin</b> — instant quote by ticker or name (e.g., <code>BTC</code>, <code>Solana</code>)\n"
        "• <b>Set Price Alert</b> — automated notifications when a coin crosses your target\n"
        "• <b>Export CSV</b> — download a live spreadsheet report of your alerts\n\n"
        "💡 <i>Tip: Type any coin ticker directly in chat at any time.</i>",
        parse_mode="HTML",
        reply_markup=get_main_kb(),
    )


@router.message(Command("cancel"))
@router.message(F.text.casefold() == "cancel")
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Action canceled.", reply_markup=get_main_kb())


@router.message(F.text == "📊 Market Overview")
async def market_overview(message: Message, state: FSMContext) -> None:
    await state.clear()
    wait_msg = await message.answer("⏳ Fetching live crypto market data...")
    ok, data = await fetch_top_movers()
    if not ok:
        await wait_msg.edit_text(f"❌ {data}")
        return

    lines = ["📊 <b>Top Cryptocurrencies (24h)</b>\n"]
    for coin in data:
        symbol = coin["symbol"].upper()
        price = format_usd(float(coin["current_price"]))
        change = float(coin.get("price_change_percentage_24h") or 0.0)
        trend = "🟢" if change >= 0 else "🔴"
        lines.append(f"{trend} <b>{symbol}</b>: <code>{price}</code> ({change:+.2f}%)")

    await wait_msg.edit_text("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "🔍 Check Coin")
async def ask_coin_check(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Send any coin ticker or name (e.g., <code>BTC</code>, <code>ETH</code>, <code>TON</code>, <code>Pepe</code>):",
        parse_mode="HTML",
    )


@router.message(F.text == "🔔 Set Price Alert")
async def start_set_alert(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AlertFSM.waiting_for_coin)
    await message.answer(
        "🪙 Which cryptocurrency do you want to track?\n"
        "Enter ticker or name (e.g., <code>BTC</code>, <code>SOL</code>, <code>Ethereum</code>):",
        parse_mode="HTML",
    )


@router.message(AlertFSM.waiting_for_coin)
async def process_alert_coin(message: Message, state: FSMContext) -> None:
    if not message.text:
        return
    query = message.text.strip()
    wait_msg = await message.answer(f"🔎 Looking up <b>{query}</b>...", parse_mode="HTML")

    ok, info = await resolve_coin(query)
    if not ok:
        await wait_msg.edit_text(
            f"❌ {info}\n\nTry another ticker or type <b>Cancel</b>.",
            parse_mode="HTML",
        )
        return

    await state.update_data(
        coin_id=info["id"],
        symbol=info["symbol"],
        coin_name=info["name"],
        initial_price=info["price"],
    )
    await state.set_state(AlertFSM.waiting_for_target)

    await wait_msg.edit_text(
        f"🪙 <b>{info['name']} ({info['symbol']})</b>\n"
        f"💵 Current Price: <code>{format_usd(info['price'])}</code>\n\n"
        f"🎯 Enter your <b>target price in USD</b> (e.g., <code>105000</code> or <code>2.5</code>):",
        parse_mode="HTML",
    )


@router.message(AlertFSM.waiting_for_target)
async def process_alert_target(message: Message, state: FSMContext) -> None:
    if not message.text:
        return
    raw_val = message.text.strip().replace("$", "").replace(",", ".")
    try:
        target_price = float(raw_val)
        if target_price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Please enter a valid positive number (e.g., <code>95000</code>).", parse_mode="HTML")
        return

    data = await state.get_data()
    initial_price = data["initial_price"]
    condition = "above" if target_price > initial_price else "below"
    cond_text = "rises above" if condition == "above" else "drops below"

    async with async_session() as session:
        repo = Repository(session)
        await repo.add_alert(
            tg_id=message.from_user.id,
            coin_id=data["coin_id"],
            symbol=data["symbol"],
            coin_name=data["coin_name"],
            condition=condition,
            target_price=target_price,
            initial_price=initial_price,
        )

    await state.clear()
    await message.answer(
        f"✅ <b>Alert Activated!</b>\n\n"
        f"🪙 <b>Asset:</b> {data['coin_name']} ({data['symbol']})\n"
        f"💵 <b>Current:</b> <code>{format_usd(initial_price)}</code>\n"
        f"🎯 <b>Trigger:</b> Notify when price {cond_text} <code>{format_usd(target_price)}</code>",
        parse_mode="HTML",
        reply_markup=get_main_kb(),
    )


@router.message(F.text == "📋 My Alerts")
async def list_alerts(message: Message, state: FSMContext) -> None:
    await state.clear()
    async with async_session() as session:
        repo = Repository(session)
        alerts = await repo.get_user_alerts(message.from_user.id)

    if not alerts:
        await message.answer("You have no active price alerts.")
        return

    for alert in alerts:
        arrow = "📈 Above" if alert.condition == "above" else "📉 Below"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🗑 Remove Alert", callback_data=f"del_alert:{alert.id}")]
            ]
        )
        text = (
            f"🔔 <b>{alert.coin_name} ({alert.symbol})</b>\n"
            f"🎯 Condition: <b>{arrow}</b> <code>{format_usd(alert.target_price)}</code>\n"
            f"📌 Set at price: <code>{format_usd(alert.initial_price)}</code>"
        )
        await message.answer(text, parse_mode="HTML", reply_markup=kb)


@router.message(Command("export"))
@router.message(F.text == "📥 Export CSV")
async def export_alerts_csv(message: Message, state: FSMContext) -> None:
    await state.clear()
    async with async_session() as session:
        repo = Repository(session)
        alerts = await repo.get_user_alerts(message.from_user.id)

    if not alerts:
        await message.answer("No active alerts to export.")
        return

    live_prices = await fetch_prices_batch([a.coin_id for a in alerts])

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Alert ID",
        "Symbol",
        "Asset Name",
        "Condition",
        "Target Price (USD)",
        "Initial Price (USD)",
        "Live Price (USD)",
        "Distance to Target (%)",
        "Created At (UTC)",
    ])

    for a in alerts:
        live = live_prices.get(a.coin_id)
        dist_pct = f"{((a.target_price - live) / live) * 100:+.2f}%" if live else "N/A"
        writer.writerow([
            a.id,
            a.symbol,
            a.coin_name,
            a.condition.upper(),
            f"{a.target_price:.6f}",
            f"{a.initial_price:.6f}",
            f"{live:.6f}" if live else "N/A",
            dist_pct,
            a.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    csv_bytes = buffer.getvalue().encode("utf-8-sig")
    doc = BufferedInputFile(csv_bytes, filename=f"crypto_alerts_{timestamp}.csv")

    await message.answer_document(
        document=doc,
        caption=f"📊 Exported <b>{len(alerts)}</b> active price alert(s).",
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("del_alert:"))
async def delete_alert_callback(callback: CallbackQuery) -> None:
    alert_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        repo = Repository(session)
        deleted = await repo.delete_alert(alert_id, callback.from_user.id)

    if deleted:
        await callback.message.edit_text("🗑 Alert removed.")
    else:
        await callback.answer("Alert not found.", show_alert=True)


@router.callback_query(F.data.startswith("quick_alert:"))
async def quick_alert_callback(callback: CallbackQuery, state: FSMContext) -> None:
    _, coin_id, symbol, coin_name, price_str = callback.data.split(":", 4)
    current_price = float(price_str)
    await state.update_data(
        coin_id=coin_id,
        symbol=symbol,
        coin_name=coin_name,
        initial_price=current_price,
    )
    await state.set_state(AlertFSM.waiting_for_target)
    await callback.message.answer(
        f"🎯 Enter target USD price for <b>{coin_name} ({symbol})</b> "
        f"(current: <code>{format_usd(current_price)}</code>):",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(F.text)
async def instant_coin_lookup(message: Message) -> None:
    query = message.text.strip()
    if len(query) > 30:
        return

    wait_msg = await message.answer(f"🔎 Checking <b>{query}</b>...", parse_mode="HTML")
    ok, info = await resolve_coin(query)
    if not ok:
        await wait_msg.edit_text(f"❌ {info}")
        return

    change = info["change_24h"]
    trend = "🟢" if change >= 0 else "🔴"
    vol_m = info["vol_24h"] / 1_000_000
    mcap_b = info["mcap"] / 1_000_000_000

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔔 Set Alert for {info['symbol']}",
                    callback_data=f"quick_alert:{info['id']}:{info['symbol']}:{info['name']}:{info['price']}",
                )
            ]
        ]
    )

    text = (
        f"🪙 <b>{info['name']} ({info['symbol']})</b>\n\n"
        f"💵 <b>Price:</b> <code>{format_usd(info['price'])}</code>\n"
        f"{trend} <b>24h Change:</b> <code>{change:+.2f}%</code>\n"
        f"📊 <b>24h Volume:</b> <code>${vol_m:,.1f}M</code>\n"
        f"🏦 <b>Market Cap:</b> <code>${mcap_b:,.2f}B</code>"
    )
    await wait_msg.edit_text(text, parse_mode="HTML", reply_markup=kb)
