import logging
import time
from urllib.parse import quote_plus
import aiohttp

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "CryptoMarketSentinelBot/1.0",
    "Accept": "application/json",
}

POPULAR_COINS = {
    "btc": ("bitcoin", "BTC", "Bitcoin"),
    "bitcoin": ("bitcoin", "BTC", "Bitcoin"),
    "eth": ("ethereum", "ETH", "Ethereum"),
    "ethereum": ("ethereum", "ETH", "Ethereum"),
    "sol": ("solana", "SOL", "Solana"),
    "solana": ("solana", "SOL", "Solana"),
    "ton": ("the-open-network", "TON", "Toncoin"),
    "toncoin": ("the-open-network", "TON", "Toncoin"),
    "xrp": ("ripple", "XRP", "XRP"),
    "ripple": ("ripple", "XRP", "XRP"),
    "bnb": ("binancecoin", "BNB", "BNB"),
    "doge": ("dogecoin", "DOGE", "Dogecoin"),
    "dogecoin": ("dogecoin", "DOGE", "Dogecoin"),
    "ada": ("cardano", "ADA", "Cardano"),
    "trx": ("tron", "TRX", "TRON"),
    "avax": ("avalanche-2", "AVAX", "Avalanche"),
    "link": ("chainlink", "LINK", "Chainlink"),
    "dot": ("polkadot", "DOT", "Polkadot"),
    "sui": ("sui", "SUI", "Sui"),
    "pepe": ("pepe", "PEPE", "Pepe"),
}


class TTLCache:
    """Lightweight in-memory TTL cache to prevent upstream rate-limiting (HTTP 429)."""

    def __init__(self, ttl_seconds: int = 45):
        self.ttl = ttl_seconds
        self._store: dict[str, tuple[float, object]] = {}

    def get(self, key: str):
        entry = self._store.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: object, ttl: int | None = None) -> None:
        self._store[key] = (time.monotonic() + (ttl or self.ttl), value)


class CryptoClient:
    """Shared async HTTP client with connection pooling and TTL caching."""

    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None
        self._cache = TTLCache(ttl_seconds=45)

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=12)
            connector = aiohttp.TCPConnector(limit=20)
            self._session = aiohttp.ClientSession(
                headers=HEADERS, timeout=timeout, connector=connector
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def resolve_coin(self, query: str) -> tuple[bool, dict | str]:
        norm = query.strip().lower()
        if not norm:
            return False, "Empty query."

        cache_key = f"coin:{norm}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return True, cached

        coin_info = POPULAR_COINS.get(norm)
        try:
            session = await self._get_session()
            if not coin_info:
                search_url = f"https://api.coingecko.com/api/v3/search?query={quote_plus(norm)}"
                async with session.get(search_url) as resp:
                    if resp.status == 429:
                        return False, "Rate limit reached on CoinGecko API. Try again in 30 seconds."
                    if resp.status != 200:
                        return False, f"Search API error: HTTP {resp.status}"
                    data = await resp.json()
                    coins = data.get("coins", [])
                    if not coins:
                        return False, f"No cryptocurrency found matching '{query}'."
                    top = coins[0]
                    coin_info = (top["id"], top["symbol"].upper(), top["name"])

            coin_id, symbol, name = coin_info
            price_url = (
                f"https://api.coingecko.com/api/v3/simple/price"
                f"?ids={quote_plus(coin_id)}&vs_currencies=usd"
                f"&include_24hr_change=true&include_24hr_vol=true&include_market_cap=true"
            )
            async with session.get(price_url) as resp:
                if resp.status == 429:
                    return False, "Rate limit reached on CoinGecko API. Try again in 30 seconds."
                if resp.status != 200:
                    return False, f"Market API error: HTTP {resp.status}"
                pdata = await resp.json()

            stats = pdata.get(coin_id)
            if not stats or "usd" not in stats:
                return False, f"Price data unavailable for {name}."

            result = {
                "id": coin_id,
                "symbol": symbol,
                "name": name,
                "price": float(stats["usd"]),
                "change_24h": float(stats.get("usd_24h_change") or 0.0),
                "vol_24h": float(stats.get("usd_24h_vol") or 0.0),
                "mcap": float(stats.get("usd_market_cap") or 0.0),
            }
            self._cache.set(cache_key, result, ttl=30)
            return True, result

        except Exception as e:
            logger.error(f"Error resolving coin '{query}': {e}")
            return False, f"Network error: {type(e).__name__}"

    async def fetch_prices_batch(self, coin_ids: list[str]) -> dict[str, float]:
        if not coin_ids:
            return {}
        unique_ids = ",".join(sorted(set(coin_ids)))
        cache_key = f"batch:{unique_ids}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        url = f"https://api.coingecko.com/api/v3/simple/price?ids={unique_ids}&vs_currencies=usd"
        try:
            session = await self._get_session()
            async with session.get(url) as resp:
                if resp.status != 200:
                    logger.warning(f"Batch price fetch failed: HTTP {resp.status}")
                    return {}
                data = await resp.json()
                result = {
                    cid: float(info["usd"])
                    for cid, info in data.items()
                    if isinstance(info, dict) and "usd" in info
                }
                self._cache.set(cache_key, result, ttl=25)
                return result
        except Exception as e:
            logger.error(f"Batch price fetch error: {e}")
            return {}

    async def fetch_top_movers(self) -> tuple[bool, list[dict] | str]:
        cache_key = "top_movers"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return True, cached

        url = (
            "https://api.coingecko.com/api/v3/coins/markets"
            "?vs_currency=usd&order=market_cap_desc&per_page=7&page=1&sparkline=false"
        )
        try:
            session = await self._get_session()
            async with session.get(url) as resp:
                if resp.status == 429:
                    return False, "API rate limit reached. Wait a moment and retry."
                if resp.status != 200:
                    return False, f"Market overview unavailable (HTTP {resp.status})."
                data = await resp.json()
                self._cache.set(cache_key, data, ttl=60)
                return True, data
        except Exception as e:
            logger.error(f"Top movers fetch error: {e}")
            return False, f"Network error: {type(e).__name__}"


crypto_client = CryptoClient()


def format_usd(price: float) -> str:
    if price >= 1000:
        return f"${price:,.2f}"
    if price >= 1:
        return f"${price:,.4f}"
    return f"${price:.6f}"


async def resolve_coin(query: str) -> tuple[bool, dict | str]:
    return await crypto_client.resolve_coin(query)


async def fetch_prices_batch(coin_ids: list[str]) -> dict[str, float]:
    return await crypto_client.fetch_prices_batch(coin_ids)


async def fetch_top_movers() -> tuple[bool, list[dict] | str]:
    return await crypto_client.fetch_top_movers()
