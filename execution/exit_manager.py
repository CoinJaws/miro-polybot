"""
Exit Manager — evaluates open positions and generates sell signals.

Exit conditions (priority order):
1. Profit Target:  unrealized ROI >= 50% → lock in gains
2. Edge Reversal:  market moved past our entry in wrong direction → thesis broken
3. Stop Loss:      unrealized ROI <= -60% AND held 2+ cycles → cut losses
4. Stale Position: held 7+ days with no meaningful edge → free capital
"""

from datetime import datetime, timezone
from typing import List, Optional
from dataclasses import dataclass
from config import settings


@dataclass
class ExitSignal:
    market_id: str
    token_id: str
    shares: float
    market_question: str
    reason: str          # "profit_target", "edge_reversal", "stop_loss", "stale"
    priority: int        # 1=highest
    unrealized_pnl: float
    roi_pct: float       # unrealized_pnl / size_usd * 100


class ExitManager:
    def evaluate_exits(self, positions: List[dict]) -> List[ExitSignal]:
        """Evaluate all open positions and return list of exit signals."""
        signals = []

        for pos in positions:
            if pos.get("status") != "OPEN":
                continue

            # Need token_id to sell
            token_id = pos.get("token_id", "")
            if not token_id:
                continue

            shares = pos.get("shares", 0)
            if shares <= 0:
                continue

            size_usd = pos.get("size_usd", 0)
            if size_usd <= 0:
                continue

            unrealized_pnl = pos.get("unrealized_pnl", 0) or 0
            roi_pct = (unrealized_pnl / size_usd * 100) if size_usd > 0 else 0
            cycles_held = pos.get("cycles_held", 0)
            market_id = pos.get("market_id", "")
            question = pos.get("market_question", "")

            # Calculate current edge direction
            entry_price = pos.get("entry_price", 0.5)
            current_price = pos.get("current_price", 0.5)
            direction = pos.get("direction", "")
            original_edge = pos.get("edge", 0)

            signal = self._check_exit(
                market_id, token_id, shares, question,
                roi_pct, unrealized_pnl, cycles_held, size_usd,
                direction, entry_price, current_price, original_edge
            )

            if signal:
                # Check minimum proceeds gate
                estimated_proceeds = self._estimate_sell_proceeds(
                    shares, current_price, direction
                )
                if estimated_proceeds >= settings.EXIT_MIN_SELL_PROCEEDS:
                    signals.append(signal)

        # Sort by priority (1 = most urgent)
        signals.sort(key=lambda s: s.priority)
        return signals

    def _check_exit(
        self, market_id, token_id, shares, question,
        roi_pct, unrealized_pnl, cycles_held, size_usd,
        direction, entry_price, current_price, original_edge
    ) -> Optional[ExitSignal]:
        """Check exit conditions in priority order. Return first match."""

        base = dict(
            market_id=market_id, token_id=token_id, shares=shares,
            market_question=question, unrealized_pnl=unrealized_pnl,
            roi_pct=roi_pct,
        )

        # 1. Profit Target — lock in gains when ROI >= 50%
        if roi_pct >= settings.EXIT_PROFIT_TARGET * 100:
            return ExitSignal(**base, reason="profit_target", priority=1)

        # Must hold minimum cycles before other exits
        if cycles_held < settings.EXIT_MIN_HOLD_CYCLES:
            return None

        # 2. Edge Reversal — the market has moved AGAINST our thesis significantly
        #    BUY_YES: we bet YES at entry_price, now price dropped → edge grew (good, hold)
        #             but if price rose past p_swarm → market agrees, edge gone
        #    BUY_NO:  we bet NO at entry_price, now price rose → our NO is losing
        #             if price dropped → our NO is winning (hold)
        if direction == "BUY_YES":
            # We bought YES. If price dropped well below entry, edge reversed
            current_edge = current_price - entry_price  # positive = price rose (good for YES)
            if current_edge < -settings.EXIT_EDGE_FLIP_THRESHOLD and original_edge > 0:
                return ExitSignal(**base, reason="edge_reversal", priority=2)
        elif direction == "BUY_NO":
            # We bought NO. If yes_price rose, our NO is losing
            # Edge reversal: yes_price went UP significantly from entry
            price_move = current_price - entry_price  # positive = yes rose = bad for NO
            if price_move > settings.EXIT_EDGE_FLIP_THRESHOLD and original_edge > 0:
                return ExitSignal(**base, reason="edge_reversal", priority=2)

        # 3. Stop Loss — cut catastrophic losses
        if roi_pct <= settings.EXIT_STOP_LOSS * 100:
            return ExitSignal(**base, reason="stop_loss", priority=3)

        # 4. Stale Position — 7+ days, no meaningful movement
        opened_at = None
        try:
            opened_str = question  # This should be pos.opened_at but we don't pass it
            # Use cycles_held as proxy: ~12 cycles/hour × 168 hours = ~2016 cycles
            # But with 10min cycles: 6/hour × 168 = 1008
            hours_held = cycles_held * (settings.CYCLE_INTERVAL / 3600)
            if hours_held >= settings.EXIT_STALE_HOURS and abs(roi_pct) < 15:
                return ExitSignal(**base, reason="stale", priority=4)
        except (ValueError, TypeError):
            pass

        return None

    def _estimate_sell_proceeds(
        self, shares: float, current_price: float, direction: str
    ) -> float:
        """Estimate USD proceeds from selling shares at current market price."""
        if direction == "BUY_YES":
            return shares * current_price
        elif direction == "BUY_NO":
            no_price = 1.0 - current_price
            return shares * no_price
        return 0
