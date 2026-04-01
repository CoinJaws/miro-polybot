"""
Real crypto price data collector using CoinGecko (free, no API key).
Provides actual price, 24h change, 7d trend, and volatility for
data-driven probability estimation in crypto markets.
"""
import aiohttp
import asyncio
import re
import time
from typing import Optional, Dict

# Map common Polymarket coin names to CoinGecko IDs
COIN_MAP = {
    "bitcoin": "bitcoin", "btc": "bitcoin",
    "ethereum": "ethereum", "eth": "ethereum",
    "solana": "solana", "sol": "solana",
    "xrp": "ripple",
    "dogecoin": "dogecoin", "doge": "dogecoin",
    "cardano": "cardano", "ada": "cardano",
    "litecoin": "litecoin", "ltc": "litecoin",
    "polkadot": "polkadot", "dot": "polkadot",
    "avalanche": "avalanche-2", "avax": "avalanche-2",
    "bnb": "binancecoin",
    "toncoin": "the-open-network", "ton": "the-open-network",
    "chainlink": "chainlink", "link": "chainlink",
    "polygon": "matic-network", "matic": "matic-network",
}

COINGECKO_BASE = "https://api.coingecko.com/api/v3"


class CryptoDataCollector:
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._cache: Dict[str, tuple] = {}  # coin_id -> (data, timestamp)
        self._cache_ttl = 120  # 2 min cache

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def get_price_data(self, coin_id: str) -> Optional[dict]:
        """Get current price, 24h change, 7d sparkline for a coin."""
        # Normalize
        coin_id = COIN_MAP.get(coin_id.lower(), coin_id.lower())

        # Check cache
        if coin_id in self._cache:
            data, ts = self._cache[coin_id]
            if time.time() - ts < self._cache_ttl:
                return data

        session = await self._get_session()
        try:
            url = f"{COINGECKO_BASE}/coins/{coin_id}"
            params = {
                "localization": "false",
                "tickers": "false",
                "community_data": "false",
                "developer_data": "false",
                "sparkline": "true",
            }
            async with session.get(url, params=params,
                                   timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status == 429:
                    print(f"[Crypto] CoinGecko rate limited, skipping {coin_id}")
                    return None
                if resp.status != 200:
                    return None
                raw = await resp.json()

            market = raw.get("market_data", {})
            sparkline = market.get("sparkline_7d", {}).get("price", [])

            result = {
                "coin_id": coin_id,
                "symbol": raw.get("symbol", "").upper(),
                "price_usd": market.get("current_price", {}).get("usd", 0),
                "price_change_24h_pct": market.get("price_change_percentage_24h", 0),
                "price_change_7d_pct": market.get("price_change_percentage_7d", 0),
                "price_change_30d_pct": market.get("price_change_percentage_30d", 0),
                "ath": market.get("ath", {}).get("usd", 0),
                "ath_change_pct": market.get("ath_change_percentage", {}).get("usd", 0),
                "high_24h": market.get("high_24h", {}).get("usd", 0),
                "low_24h": market.get("low_24h", {}).get("usd", 0),
                "market_cap_usd": market.get("market_cap", {}).get("usd", 0),
                "total_volume_usd": market.get("total_volume", {}).get("usd", 0),
                "sparkline_7d": sparkline[-48:] if sparkline else [],  # Last 2 days hourly
            }

            # Calculate volatility from sparkline
            if len(sparkline) >= 24:
                returns = []
                for i in range(1, len(sparkline)):
                    if sparkline[i - 1] > 0:
                        returns.append((sparkline[i] - sparkline[i - 1]) / sparkline[i - 1])
                if returns:
                    import statistics
                    result["volatility_7d"] = statistics.stdev(returns) * (24 ** 0.5)  # Annualized hourly
                else:
                    result["volatility_7d"] = 0
            else:
                result["volatility_7d"] = 0

            # Trend direction: simple moving average comparison
            if len(sparkline) >= 48:
                recent_avg = sum(sparkline[-24:]) / 24
                older_avg = sum(sparkline[-48:-24]) / 24
                result["trend"] = "UP" if recent_avg > older_avg else "DOWN"
                result["trend_strength"] = abs(recent_avg - older_avg) / older_avg if older_avg > 0 else 0
            else:
                result["trend"] = "NEUTRAL"
                result["trend_strength"] = 0

            self._cache[coin_id] = (result, time.time())
            return result

        except Exception as e:
            print(f"[Crypto] Error fetching {coin_id}: {e}")
            return None

    def estimate_price_probability(self, data: dict, target_price: float,
                                    comparison: str = "above",
                                    timeframe_hours: int = 24) -> float:
        """
        Estimate probability of price reaching target based on current data.
        Uses price distance, volatility, and trend as inputs.

        Returns probability 0.0 to 1.0
        """
        if not data or data["price_usd"] <= 0:
            return 0.5

        current = data["price_usd"]
        pct_move_needed = (target_price - current) / current

        # Volatility-based estimate
        vol = data.get("volatility_7d", 0.03)
        if vol <= 0:
            vol = 0.03  # Default 3% daily vol

        # Scale volatility by timeframe (sqrt of time)
        time_scale = (timeframe_hours / 24) ** 0.5
        expected_range = vol * time_scale

        if expected_range <= 0:
            expected_range = 0.03

        # Z-score: how many standard deviations is the move?
        z = abs(pct_move_needed) / expected_range

        # Normal distribution approximation for probability
        # P(price > target) when current < target
        import math
        prob_move = 0.5 * math.erfc(z / (2 ** 0.5))

        # Trend adjustment: if trending toward target, increase probability
        trend = data.get("trend", "NEUTRAL")
        trend_strength = data.get("trend_strength", 0)

        if comparison == "above":
            if pct_move_needed <= 0:
                # Already above target
                base_prob = 0.5 + (0.5 * min(1.0, abs(pct_move_needed) / expected_range))
            else:
                base_prob = prob_move

            # Trend adjustment
            if trend == "UP":
                base_prob = min(0.95, base_prob * (1 + trend_strength * 2))
            elif trend == "DOWN":
                base_prob = max(0.05, base_prob * (1 - trend_strength))

        elif comparison == "below":
            if pct_move_needed >= 0:
                # Already below target
                base_prob = 0.5 + (0.5 * min(1.0, abs(pct_move_needed) / expected_range))
            else:
                base_prob = prob_move

            if trend == "DOWN":
                base_prob = min(0.95, base_prob * (1 + trend_strength * 2))
            elif trend == "UP":
                base_prob = max(0.05, base_prob * (1 - trend_strength))

        else:
            base_prob = prob_move

        return max(0.02, min(0.98, base_prob))

    @staticmethod
    def extract_crypto_info(question: str) -> Optional[dict]:
        """Extract coin, target price, and comparison from a market question."""
        q = question.lower()

        # Find coin
        coin = None
        for key in COIN_MAP:
            # Match as whole word (avoid "sol" matching "resolve")
            if re.search(rf'\b{re.escape(key)}\b', q):
                coin = key
                break

        if not coin:
            return None

        # Extract target price
        price_match = re.search(r'\$\s*([\d,]+(?:\.\d+)?)', question)
        if not price_match:
            price_match = re.search(r'([\d,]+(?:\.\d+)?)\s*(?:USD|dollars?)', question, re.IGNORECASE)
        target_price = float(price_match.group(1).replace(",", "")) if price_match else None

        # Determine comparison
        comp = "above"
        if any(kw in q for kw in ["below", "under", "drop below", "fall below"]):
            comp = "below"
        elif any(kw in q for kw in ["above", "over", "hit", "reach", "exceed", "close above"]):
            comp = "above"

        # Try to infer timeframe
        timeframe_hours = 24  # Default
        if "end of day" in q or "eod" in q:
            timeframe_hours = 12
        elif "end of week" in q or "this week" in q:
            timeframe_hours = 168
        elif "end of month" in q or "this month" in q:
            timeframe_hours = 720

        return {
            "coin": coin,
            "coin_id": COIN_MAP.get(coin, coin),
            "target_price": target_price,
            "comparison": comp,
            "timeframe_hours": timeframe_hours,
        }
