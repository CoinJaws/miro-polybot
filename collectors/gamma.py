import aiohttp
import asyncio
import json
from typing import List, Optional
from pydantic import BaseModel, Field


class Market(BaseModel):
    id: str = ""
    question: str = ""
    description: str = ""
    outcomes: List[str] = Field(default_factory=lambda: ["Yes", "No"])
    outcome_prices: List[float] = Field(default_factory=lambda: [0.5, 0.5])
    volume: float = 0.0
    liquidity: float = 0.0
    end_date: str = ""
    clob_token_ids: List[str] = Field(default_factory=list)
    category: str = ""
    active: bool = True
    closed: bool = False
    condition_id: str = ""
    slug: str = ""

    @property
    def yes_price(self) -> float:
        return self.outcome_prices[0] if self.outcome_prices else 0.5

    @property
    def no_price(self) -> float:
        return self.outcome_prices[1] if len(self.outcome_prices) > 1 else 1.0 - self.yes_price


GAMMA_BASE = "https://gamma-api.polymarket.com"


class GammaClient:
    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def _parse_market(self, raw: dict) -> Market:
        outcome_prices = [0.5, 0.5]
        raw_prices = raw.get("outcomePrices")
        if raw_prices:
            try:
                if isinstance(raw_prices, str):
                    parsed = json.loads(raw_prices)
                else:
                    parsed = raw_prices
                outcome_prices = [float(p) for p in parsed]
            except (json.JSONDecodeError, ValueError, TypeError):
                pass

        clob_ids = []
        raw_clob = raw.get("clobTokenIds")
        if raw_clob:
            try:
                if isinstance(raw_clob, str):
                    clob_ids = json.loads(raw_clob)
                else:
                    clob_ids = raw_clob
            except (json.JSONDecodeError, ValueError):
                pass

        outcomes = raw.get("outcomes", ["Yes", "No"])
        if isinstance(outcomes, str):
            try:
                outcomes = json.loads(outcomes)
            except (json.JSONDecodeError, ValueError):
                outcomes = ["Yes", "No"]

        return Market(
            id=str(raw.get("id", "")),
            question=raw.get("question", ""),
            description=raw.get("description", "")[:500],
            outcomes=outcomes,
            outcome_prices=outcome_prices,
            volume=float(raw.get("volume", 0) or 0),
            liquidity=float(raw.get("liquidity", 0) or 0),
            end_date=raw.get("endDate", "") or "",
            clob_token_ids=clob_ids,
            category=raw.get("category", "") or "",
            active=bool(raw.get("active", True)),
            closed=bool(raw.get("closed", False)),
            condition_id=raw.get("conditionId", "") or "",
            slug=raw.get("slug", "") or "",
        )

    async def _fetch_crypto_markets(self, session: aiohttp.ClientSession) -> List[Market]:
        """Fetch crypto-specific markets from large pool."""
        CRYPTO_COINS = [
            "bitcoin", "btc", "ethereum", "eth ", "solana", "sol ",
            "xrp", "dogecoin", "doge", "cardano", "ada ",
            "litecoin", "ltc", "polkadot", "bnb", "avalanche",
            "toncoin", "crypto"
        ]
        crypto_markets = []
        # Fetch large pool and filter for crypto by question text
        try:
            params = {
                "active": "true",
                "closed": "false",
                "limit": "200",
                "order": "volume",
                "ascending": "false",
            }
            async with session.get(f"{GAMMA_BASE}/markets", params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for raw in data:
                        if not raw.get("enableOrderBook"):
                            continue
                        q = (raw.get("question", "") or "").lower()
                        if any(kw in q for kw in CRYPTO_COINS):
                            m = self._parse_market(raw)
                            # Wider range for crypto: 8% to 92%
                            if 0.08 <= m.yes_price <= 0.92:
                                crypto_markets.append(m)
        except Exception as e:
            print(f"[Gamma] Crypto fetch error: {e}")

        # Deduplicate by market ID
        seen = set()
        unique = []
        for m in crypto_markets:
            if m.id not in seen:
                seen.add(m.id)
                unique.append(m)
        # Sort by volume
        unique.sort(key=lambda x: -x.volume)
        print(f"[Gamma] Found {len(unique)} crypto markets")
        return unique

    async def fetch_active_markets(self, limit: int = 10, exclude_crypto: bool = False) -> List[Market]:
        session = await self._get_session()

        # Fetch general markets + dedicated crypto search in parallel
        general_task = self._fetch_general_markets(session, limit)
        if not exclude_crypto:
            crypto_task = self._fetch_crypto_markets(session)
            general_filtered, crypto_extra = await asyncio.gather(general_task, crypto_task)
        else:
            general_filtered = await general_task
            crypto_extra = []
            print("[Gamma] Crypto markets EXCLUDED by config")

        # DATA-DRIVEN PRIORITY: weather first (we have forecast data),
        # then crypto with price targets (we have price data),
        # minimize crypto "up or down" (no edge)
        import re

        # Tag all markets
        seen_ids = set()
        weather_markets = []
        crypto_price_target = []  # Crypto with specific price targets (data-driven)
        crypto_direction = []     # Crypto up/down (no edge, skip)
        other_markets = []

        for m in general_filtered:
            seen_ids.add(m.id)
            if getattr(m, '_is_weather', False):
                weather_markets.append(m)
            elif getattr(m, '_is_crypto', False):
                if exclude_crypto:
                    continue  # Skip all crypto markets
                q = m.question.lower()
                if any(kw in q for kw in ["up or down", "上升还是下降"]):
                    crypto_direction.append(m)
                else:
                    crypto_price_target.append(m)
            else:
                other_markets.append(m)

        # Add crypto markets from dedicated search (only if not excluded)
        if not exclude_crypto:
            for m in crypto_extra:
                if m.id not in seen_ids:
                    seen_ids.add(m.id)
                    m._priority = 2
                    m._is_weather = False
                    m._is_crypto = True
                    q = m.question.lower()
                    if any(kw in q for kw in ["up or down", "上升还是下降"]):
                        crypto_direction.append(m)
                    else:
                        crypto_price_target.append(m)

        # Sort by volume
        crypto_price_target.sort(key=lambda x: -x.volume)

        # Build final list: weather first (ALL), then crypto price targets, then others
        # Skip crypto direction markets entirely (no edge)
        result = []
        result.extend(weather_markets)  # All weather markets get priority

        # Add crypto price-target markets (max 2, we have limited edge)
        if not exclude_crypto:
            result.extend(crypto_price_target[:2])

        # Fill remaining with other markets
        remaining = limit - len(result)
        if remaining > 0:
            result.extend(other_markets[:remaining])

        result = result[:limit]

        categories = {}
        for m in result:
            cat = "weather" if getattr(m, '_is_weather', False) else \
                  "crypto" if getattr(m, '_is_crypto', False) else "general"
            categories[cat] = categories.get(cat, 0) + 1
        print(f"[Gamma] Selected: {', '.join(f'{v} {k}' for k, v in categories.items())} (total {len(result)})")

        return result

    async def _fetch_general_markets(self, session: aiohttp.ClientSession, limit: int) -> List[Market]:
        """Fetch and filter general markets. Fetch more to find weather markets."""
        params = {
            "active": "true",
            "closed": "false",
            "limit": str(max(limit * 8, 50)),  # Fetch more to find weather markets
            "order": "volume",
            "ascending": "false",
        }
        try:
            async with session.get(f"{GAMMA_BASE}/markets", params=params) as resp:
                if resp.status != 200:
                    print(f"[Gamma] HTTP {resp.status}")
                    return []
                data = await resp.json()
                all_markets = [self._parse_market(m) for m in data if m.get("enableOrderBook")]

                filtered = []
                for m in all_markets:
                    q = m.question.lower()
                    yes_p = m.yes_price

                    # Tighter price range: 10%-90% (extremes have unreliable edges)
                    if yes_p < 0.10 or yes_p > 0.90:
                        continue
                    if "exact score" in q:
                        continue
                    # Minimum liquidity filter: skip thinly-traded markets
                    if m.liquidity < 500:
                        continue

                    import re
                    WEATHER_PATTERNS = [
                        r"temperature", r"highest temp", r"lowest temp",
                        r"\brain\b", r"\bsnow\b", r"\bweather\b", r"precipitation",
                        r"\bforecast\b", r"celsius", r"\b\d+\s*°[cfCF]\b"
                    ]
                    is_weather = any(re.search(pat, q) for pat in WEATHER_PATTERNS)

                    CRYPTO_COINS = [
                        "bitcoin", "btc", "ethereum", "eth", "solana", "sol",
                        "xrp", "dogecoin", "doge", "cardano", "ada",
                        "polygon", "matic", "avalanche", "avax", "chainlink",
                        "litecoin", "ltc", "polkadot", "dot", "bnb",
                        "toncoin", "ton coin"
                    ]
                    CRYPTO_ACTIONS = [
                        "above", "below", "price", "hit $", "reach $",
                        "end of day", "close above", "close below",
                        "trading above", "trading below", "market cap"
                    ]
                    has_coin = any(kw in q for kw in CRYPTO_COINS)
                    has_action = any(kw in q for kw in CRYPTO_ACTIONS) or "crypto" in q
                    is_crypto = has_coin and has_action

                    is_sports_ml = any(kw in q for kw in [
                        " vs ", " vs. ", "winner", "win the",
                        "beat", "defeat"
                    ]) and "exact score" not in q

                    priority = 0
                    if is_weather:
                        priority = 3
                    elif is_crypto:
                        priority = 2
                    elif is_sports_ml:
                        priority = 1

                    m._priority = priority
                    m._is_weather = is_weather
                    m._is_crypto = is_crypto
                    filtered.append(m)

                filtered.sort(key=lambda x: (-x._priority, -x.volume))
                return filtered
        except Exception as e:
            print(f"[Gamma] Error: {e}")
            return []

    async def search_markets(self, query: str, limit: int = 5) -> List[Market]:
        session = await self._get_session()
        try:
            async with session.get(f"{GAMMA_BASE}/markets", params={"tag": query, "limit": str(limit), "active": "true", "closed": "false"}) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                return [self._parse_market(m) for m in data]
        except Exception as e:
            print(f"[Gamma] Search error: {e}")
            return []

    async def fetch_market_by_id(self, market_id: str) -> Optional[Market]:
        session = await self._get_session()
        try:
            async with session.get(f"{GAMMA_BASE}/markets/{market_id}") as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                return self._parse_market(data)
        except Exception as e:
            print(f"[Gamma] Fetch error: {e}")
            return None

    def _enrich_market_resolution(self, m: Market, data: dict) -> Market:
        """Add resolution status fields to a Market from raw API data."""
        is_closed = bool(data.get("closed", False))
        resolution_source = data.get("resolutionSource", "") or ""
        m._resolution = resolution_source

        # Only mark as resolved if BOTH closed AND has a resolution source
        # Markets can be "closed" (trading halted) but not yet resolved (payout pending)
        m._resolved = is_closed and len(resolution_source) > 0

        raw_prices = data.get("outcomePrices", "")
        if m._resolved and raw_prices:
            try:
                prices = json.loads(raw_prices) if isinstance(raw_prices, str) else raw_prices
                yes_p = float(prices[0])
                m._resolved_yes = yes_p > 0.9
                m._resolved_no = yes_p < 0.1
            except Exception:
                m._resolved_yes = False
                m._resolved_no = False
        else:
            m._resolved_yes = False
            m._resolved_no = False
        return m

    async def fetch_markets_by_ids(self, market_ids: List[str]) -> dict[str, Market]:
        """Fetch multiple markets by ID or conditionId, return dict keyed by input ID."""
        result = {}
        session = await self._get_session()
        for mid in market_ids:
            try:
                if mid.startswith("0x"):
                    # conditionId — use query param
                    async with session.get(f"{GAMMA_BASE}/markets", params={"conditionId": mid}) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if isinstance(data, list) and data:
                                m = self._parse_market(data[0])
                                m = self._enrich_market_resolution(m, data[0])
                                result[mid] = m
                else:
                    # numeric Gamma ID
                    async with session.get(f"{GAMMA_BASE}/markets/{mid}") as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            m = self._parse_market(data)
                            m = self._enrich_market_resolution(m, data)
                            result[mid] = m
                await asyncio.sleep(0.3)  # Rate limit
            except Exception as e:
                print(f"[Gamma] Fetch {mid[:20]} error: {e}")
        return result

    async def fetch_markets_by_token_ids(self, token_ids: List[str]) -> dict[str, Market]:
        """Fetch markets by CLOB token ID. Returns dict keyed by token_id."""
        result = {}
        session = await self._get_session()
        for tid in token_ids:
            try:
                async with session.get(f"{GAMMA_BASE}/markets", params={"clob_token_ids": tid}) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if isinstance(data, list) and data:
                            m = self._parse_market(data[0])
                            m = self._enrich_market_resolution(m, data[0])
                            result[tid] = m
                await asyncio.sleep(0.3)
            except Exception as e:
                print(f"[Gamma] Fetch token {tid[:20]} error: {e}")
        return result
