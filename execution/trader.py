import re
import asyncio
from datetime import datetime, timezone, timedelta
from config import settings
from collectors.gamma import Market


def _mask_key(key: str) -> str:
    """Mask private key for safe logging: show first 6 and last 4 chars only."""
    if not key or len(key) < 12:
        return "***"
    return f"{key[:6]}...{key[-4:]}"


class PolyTrader:
    def __init__(self):
        self._client = None
        self._initialized = False

    async def _init_client(self):
        if self._initialized:
            return
        if not settings.is_live_trading:
            print("[Trader] DRY_RUN mode - no real trades will be placed")
            self._initialized = True
            return

        # Validate key format before attempting connection
        key = settings.POLY_PRIVATE_KEY
        if not key.startswith("0x") or len(key) < 42:
            print(f"[Trader] WARNING: Private key format looks invalid")
            print("[Trader] Falling back to DRY_RUN mode")
            self._client = None
            self._initialized = True
            return

        try:
            from py_clob_client.client import ClobClient
            from py_clob_client.clob_types import ApiCreds

            masked = _mask_key(key)
            print(f"[Trader] Connecting with key {masked}...")

            funder = settings.POLY_FUNDER_ADDRESS if settings.POLY_FUNDER_ADDRESS else None
            self._client = await asyncio.to_thread(
                ClobClient,
                "https://clob.polymarket.com",
                key=key,
                chain_id=settings.POLY_CHAIN_ID,
                signature_type=settings.POLY_SIGNATURE_TYPE,
                funder=funder,
            )
            creds = await asyncio.to_thread(self._client.create_or_derive_api_creds)
            self._client.set_api_creds(creds)
            self._initialized = True
            print(f"[Trader] LIVE mode - connected to Polymarket CLOB")
            print(f"[Trader] Funder: {settings.POLY_FUNDER_ADDRESS[:10]}...{settings.POLY_FUNDER_ADDRESS[-6:]}")
        except ImportError:
            print("[Trader] py_clob_client not installed. Run: pip install py-clob-client")
            print("[Trader] Falling back to DRY_RUN mode")
            self._client = None
            self._initialized = True
        except Exception as e:
            print(f"[Trader] Failed to initialize CLOB client: {str(e)[:200]}")
            print("[Trader] Falling back to DRY_RUN mode")
            self._client = None
            self._initialized = True

    async def place_order(
        self, market: Market, direction: str, size_usd: float
    ) -> dict:
        await self._init_client()

        token_idx = 0 if direction == "BUY_YES" else 1
        if token_idx >= len(market.clob_token_ids):
            return {
                "status": "FAILED",
                "error": "No CLOB token ID available",
                "direction": direction,
                "size_usd": size_usd,
            }

        token_id = market.clob_token_ids[token_idx]
        price = market.outcome_prices[token_idx]

        order_info = {
            "market_id": market.id,
            "market_question": market.question,
            "token_id": token_id,
            "direction": direction,
            "size_usd": size_usd,
            "price": price,
        }

        if not settings.is_live_trading or not self._client:
            order_info["status"] = "DRY_RUN"
            print(f"[Trader] DRY_RUN: {direction} ${size_usd:.2f} on '{market.question[:40]}' @ {price:.3f}")
            return order_info

        try:
            from py_clob_client.order_builder.constants import BUY, SELL
            from py_clob_client.clob_types import MarketOrderArgs, OrderType

            order_args = MarketOrderArgs(
                token_id=token_id,
                amount=size_usd,
                side=BUY,
            )
            signed_order = await asyncio.to_thread(
                self._client.create_market_order, order_args
            )
            result = await asyncio.to_thread(
                self._client.post_order, signed_order, OrderType.FOK
            )
            order_info["status"] = "FILLED"
            order_info["result"] = str(result)
            print(f"[Trader] FILLED: {direction} ${size_usd:.2f} on '{market.question[:40]}'")
            return order_info
        except Exception as e:
            order_info["status"] = "FAILED"
            order_info["error"] = str(e)[:200]
            print(f"[Trader] FAILED: {str(e)[:150]}")
            return order_info

    async def place_sell_order(
        self, token_id: str, shares: float, market_question: str = ""
    ) -> dict:
        """Sell shares to exit a position. Amount is in SHARES (not USD)."""
        await self._init_client()

        sell_info = {
            "token_id": token_id,
            "shares": shares,
            "market_question": market_question,
            "action": "SELL",
        }

        if not settings.is_live_trading or not self._client:
            sell_info["status"] = "DRY_RUN"
            print(f"[Trader] DRY_RUN SELL: {shares:.2f} shares of '{market_question[:40]}'")
            return sell_info

        try:
            from py_clob_client.order_builder.constants import SELL
            from py_clob_client.clob_types import MarketOrderArgs, OrderType, BalanceAllowanceParams, AssetType

            # Ensure allowance for this specific token before selling
            try:
                params = BalanceAllowanceParams(asset_type=AssetType.CONDITIONAL, token_id=token_id)
                await asyncio.to_thread(self._client.update_balance_allowance, params)
            except Exception as ae:
                print(f"[Trader] Allowance update note: {str(ae)[:100]}")

            # Check actual token balance on exchange to avoid over-selling
            try:
                bal_params = BalanceAllowanceParams(asset_type=AssetType.CONDITIONAL, token_id=token_id)
                bal_result = await asyncio.to_thread(self._client.get_balance_allowance, bal_params)
                actual_balance = int(bal_result.get("balance", "0")) / 1_000_000
                if actual_balance < shares:
                    print(f"[Trader] Adjusting sell: requested {shares:.4f} but only {actual_balance:.4f} available")
                    shares = actual_balance
                if shares < 0.01:
                    sell_info["status"] = "FAILED"
                    sell_info["error"] = f"Insufficient token balance: {actual_balance:.4f}"
                    print(f"[Trader] SELL SKIP: no shares on exchange for {market_question[:40]}")
                    return sell_info
            except Exception as be:
                print(f"[Trader] Balance check note: {str(be)[:100]}")

            order_args = MarketOrderArgs(
                token_id=token_id,
                amount=shares,
                side=SELL,
            )
            signed_order = await asyncio.to_thread(
                self._client.create_market_order, order_args
            )
            result = await asyncio.to_thread(
                self._client.post_order, signed_order, OrderType.FOK
            )
            sell_info["status"] = "FILLED"
            sell_info["result"] = str(result)
            print(f"[Trader] SELL FILLED: {shares:.2f} shares of '{market_question[:40]}'")
            return sell_info
        except Exception as e:
            sell_info["status"] = "FAILED"
            sell_info["error"] = str(e)[:200]
            print(f"[Trader] SELL FAILED: {str(e)[:150]}")
            return sell_info

    async def get_recent_trades(self, since_hours: int = 24) -> list:
        """Fetch recent trades from Polymarket CLOB API with pagination for reconciliation."""
        await self._init_client()
        if not self._client:
            return []
        try:
            from py_clob_client.clob_types import TradeParams
            after_ts = int((datetime.now(timezone.utc) - timedelta(hours=since_hours)).timestamp())
            all_trades = []
            cursor = None
            max_pages = 10  # Safety limit

            for page in range(max_pages):
                params = TradeParams(maker_address=settings.POLY_FUNDER_ADDRESS, after=str(after_ts))
                if cursor:
                    params.id = cursor  # pagination cursor
                result = await asyncio.to_thread(self._client.get_trades, params)

                if isinstance(result, list):
                    trades = result
                    all_trades.extend(trades)
                    break  # No pagination info
                else:
                    trades = result.get("data", [])
                    all_trades.extend(trades)
                    next_cursor = result.get("next_cursor", "")
                    if not next_cursor or next_cursor == "LTE" or len(trades) == 0:
                        break
                    cursor = next_cursor

            print(f"[Reconcile] Fetched {len(all_trades)} trades from last {since_hours}h ({page+1} pages)")
            return all_trades
        except Exception as e:
            print(f"[Reconcile] Failed to fetch trades: {str(e)[:150]}")
            return []

    async def get_balance_usdc(self) -> float:
        """Fetch real USDC balance from Polymarket Exchange (not on-chain).
        Polymarket holds USDC inside its exchange contract, not in the wallet."""
        await self._init_client()

        # Method 1: CLOB API (Exchange internal balance — the real available USDC)
        if self._client and self._client.creds:
            try:
                from py_clob_client.clob_types import BalanceAllowanceParams, AssetType
                result = await asyncio.to_thread(
                    self._client.get_balance_allowance,
                    BalanceAllowanceParams(asset_type=AssetType.COLLATERAL),
                )
                raw_balance = int(result.get("balance", "0"))
                balance = raw_balance / 1_000_000  # USDC 6 decimals
                return round(balance, 2)
            except Exception as e:
                print(f"[Trader] Exchange balance failed, falling back to on-chain: {e}")

        # Method 2: Fallback to on-chain USDC (may show $0 if funds are in exchange)
        if not settings.POLY_FUNDER_ADDRESS:
            return -1.0
        try:
            import aiohttp
            usdc_contract = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"
            wallet = settings.POLY_FUNDER_ADDRESS

            # ERC20 balanceOf(address) call data
            fn_selector = "0x70a08231"
            padded_address = wallet.lower().replace("0x", "").zfill(64)
            call_data = fn_selector + padded_address

            payload = {
                "jsonrpc": "2.0",
                "method": "eth_call",
                "params": [{"to": usdc_contract, "data": call_data}, "latest"],
                "id": 1,
            }
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://polygon-rpc.com",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    result = await resp.json()
                    hex_balance = result.get("result", "0x0")
                    balance_raw = int(hex_balance, 16)
                    # USDC has 6 decimals
                    balance = balance_raw / 1_000_000
                    return round(balance, 2)
        except Exception as e:
            print(f"[Trader] Balance fetch failed: {e}")
            return -1.0

    async def get_token_balance(self, token_id: str) -> float:
        """Check how many shares of a specific token we actually hold on exchange."""
        await self._init_client()
        if not self._client or not self._client.creds:
            return -1.0
        try:
            from py_clob_client.clob_types import BalanceAllowanceParams, AssetType
            params = BalanceAllowanceParams(asset_type=AssetType.CONDITIONAL, token_id=token_id)
            result = await asyncio.to_thread(
                self._client.get_balance_allowance, params
            )
            raw = int(result.get("balance", "0"))
            # Conditional tokens have 6 decimals like USDC
            return raw / 1_000_000
        except Exception as e:
            return -1.0

    async def get_token_balances_batch(self, token_ids: list) -> dict:
        """Check balances for multiple tokens. Returns {token_id: shares}."""
        results = {}
        for tid in token_ids:
            bal = await self.get_token_balance(tid)
            if bal >= 0:
                results[tid] = bal
        return results

    async def get_open_orders(self) -> list:
        """Fetch open orders from Polymarket."""
        await self._init_client()
        if not self._client:
            return []
        try:
            result = await asyncio.to_thread(self._client.get_orders)
            orders = result if isinstance(result, list) else result.get("data", [])
            print(f"[Reconcile] Found {len(orders)} open orders")
            return orders
        except Exception as e:
            print(f"[Reconcile] Failed to fetch orders: {str(e)[:150]}")
            return []
