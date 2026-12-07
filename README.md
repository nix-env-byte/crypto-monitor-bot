# Crypto Market Sentinel Bot

## English

An asynchronous Telegram bot that retrieves cryptocurrency prices from CoinGecko, monitors USD price targets, and exports active alerts to CSV. Built with aiogram 3, aiohttp, SQLAlchemy, SQLite and APScheduler. The bot interface is in English.

### Features

- Look up a ticker or name (BTC, ETH, Solana): price, 24-hour change, volume and market capitalization.
- View the top seven coins by market capitalization.
- Create and remove price alerts; the direction is chosen from the current and target prices.
- Check active targets every 60 seconds with a batched request and deactivate triggered alerts.
- Export active alerts using `/export`, including current prices and distance to target.

### Installation (Linux/macOS)

Use Python 3.12 with pip and venv, or Docker with Compose. Create a Telegram bot through @BotFather and obtain its token.

```bash
git clone https://github.com/nix-env-byte/crypto-monitor-bot.git
cd crypto-monitor-bot
cp .env.example .env
```

Edit `.env`: replace `BOT_TOKEN` with your token and keep the default `DATABASE_URL` for local SQLite storage. Never commit your token.

```bash
python3.12 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python main.py
```

The database tables are created automatically. Open your bot in Telegram and send `/start`. Use the menu to create alerts, `/export` to download a report, and `/cancel` to cancel input. Keep the process running; stop it with Ctrl+C. Run only one instance per bot token.

### Docker

After creating and editing `.env`:

```bash
docker compose up -d --build
docker compose logs -f bot
# Stop:
docker compose down
```

Compose stores the database in `./data/bot_database.db`, which persists after stopping containers.

### Configuration and limitations

`BOT_TOKEN` and `DATABASE_URL` are required. `CHECK_INTERVAL_MINUTES` is currently unused: the scheduler uses `seconds=60` in `services/scheduler.py`. Quotes are cached and depend on CoinGecko availability and rate limits; this is periodic monitoring, not a streaming feed. An alert is deactivated before notification delivery, so failed delivery is not retried.

### Project structure

- `main.py`: startup, Telegram polling and shutdown.
- `config.py`: environment settings.
- `handlers/`: commands, menus, alert creation and CSV export.
- `services/`: CoinGecko HTTP client, cache and background price checks.
- `database/`: user/alert models and database operations.

## Русский

Асинхронный Telegram-бот получает котировки криптовалют из CoinGecko, отслеживает целевые цены в долларах и экспортирует активные уведомления в CSV. Использует aiogram 3, aiohttp, SQLAlchemy, SQLite и APScheduler. Интерфейс самого бота — английский.

### Возможности

- Поиск по тикеру или названию (BTC, ETH, Solana): цена, изменение за сутки, объём и капитализация.
- Обзор семи крупнейших монет по капитализации.
- Создание и удаление уведомлений; направление определяется по текущей и целевой цене.
- Проверка целей раз в 60 секунд пакетным запросом; сработавшие уведомления отключаются.
- `/export`: CSV с активными уведомлениями, текущими ценами и расстоянием до цели.

### Установка (Linux/macOS)

Нужен Python 3.12 с pip и venv либо Docker с Compose. Создайте бота через @BotFather в Telegram и получите токен.

```bash
git clone https://github.com/nix-env-byte/crypto-monitor-bot.git
cd crypto-monitor-bot
cp .env.example .env
```

Откройте `.env`: укажите токен в `BOT_TOKEN`, а `DATABASE_URL` оставьте стандартным для локальной SQLite. Не публикуйте токен.

```bash
python3.12 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
./venv/bin/python main.py
```

Таблицы базы создаются автоматически. Отправьте боту `/start`, создайте уведомление через меню. `/export` скачивает отчёт, `/cancel` отменяет ввод. Для работы уведомлений процесс должен оставаться запущенным. Остановка — Ctrl+C. Запускайте только один экземпляр с одним токеном.

### Docker

После создания и заполнения `.env`:

```bash
docker compose up -d --build
docker compose logs -f bot
# Остановка:
docker compose down
```

База хранится в `./data/bot_database.db` и сохраняется после остановки контейнеров.

### Настройки и ограничения

Обязательны `BOT_TOKEN` и `DATABASE_URL`. Параметр `CHECK_INTERVAL_MINUTES` сейчас не используется: интервал задан как `seconds=60` в `services/scheduler.py`. Котировки кэшируются и зависят от доступности и лимитов CoinGecko: это периодические проверки, а не поток цен. Уведомление отключается до отправки сообщения; при ошибке доставки повторной отправки нет.

### Структура проекта

- `main.py`: запуск, получение сообщений Telegram и завершение работы.
- `config.py`: настройки из окружения.
- `handlers/`: команды, меню, создание уведомлений и CSV.
- `services/`: HTTP-клиент CoinGecko, кэш и фоновые проверки.
- `database/`: модели пользователей/уведомлений и операции с базой.
