"""
API Budget Tracker - Anthropic API 사용량 추적 및 예산 초과 시 거래 중지

토큰 사용량을 실시간 추적하고, 예산 소진 시 새로운 거래를 차단.
기존 포지션 관리(업데이트/청산)는 계속 허용.
"""

import os
import json
import time
from datetime import datetime, timezone
from config import DATA_DIR

# Haiku 4.5 pricing (per 1M tokens)
PRICING = {
    "claude-haiku-4-5-20251001": {"input": 1.00, "output": 5.00},
    "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
    # Fallback for unknown models
    "default": {"input": 1.00, "output": 5.00},
}

STATE_FILE = os.path.join(DATA_DIR, "api_budget.json")


class APIBudgetTracker:
    """Track API token usage and enforce budget limits."""

    def __init__(self, daily_budget_usd: float = 5.0, monthly_budget_usd: float = 50.0):
        self.daily_budget = daily_budget_usd
        self.monthly_budget = monthly_budget_usd

        # Running totals
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cost_usd = 0.0
        self.daily_cost_usd = 0.0
        self.monthly_cost_usd = 0.0
        self.api_calls = 0
        self.daily_calls = 0

        # Date tracking for resets
        self._current_day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self._current_month = datetime.now(timezone.utc).strftime("%Y-%m")

        # Budget exhaustion state
        self._budget_exhausted = False
        self._exhaustion_reason = ""

        # Load persisted state
        self._load_state()

    def _load_state(self):
        """Load persisted budget state from disk."""
        if not os.path.exists(STATE_FILE):
            return
        try:
            with open(STATE_FILE, "r") as f:
                state = json.load(f)

            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            month = datetime.now(timezone.utc).strftime("%Y-%m")

            self.total_input_tokens = state.get("total_input_tokens", 0)
            self.total_output_tokens = state.get("total_output_tokens", 0)
            self.total_cost_usd = state.get("total_cost_usd", 0.0)
            self.api_calls = state.get("api_calls", 0)

            # Reset daily if new day
            if state.get("current_day") == today:
                self.daily_cost_usd = state.get("daily_cost_usd", 0.0)
                self.daily_calls = state.get("daily_calls", 0)
            else:
                self.daily_cost_usd = 0.0
                self.daily_calls = 0

            # Reset monthly if new month
            if state.get("current_month") == month:
                self.monthly_cost_usd = state.get("monthly_cost_usd", 0.0)
            else:
                self.monthly_cost_usd = 0.0

            self._current_day = today
            self._current_month = month

        except Exception as e:
            print(f"[Budget] Failed to load state: {e}")

    def _save_state(self):
        """Persist budget state to disk."""
        state = {
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_cost_usd": round(self.total_cost_usd, 6),
            "daily_cost_usd": round(self.daily_cost_usd, 6),
            "monthly_cost_usd": round(self.monthly_cost_usd, 6),
            "api_calls": self.api_calls,
            "daily_calls": self.daily_calls,
            "current_day": self._current_day,
            "current_month": self._current_month,
            "budget_exhausted": self._budget_exhausted,
            "exhaustion_reason": self._exhaustion_reason,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
        try:
            with open(STATE_FILE, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            print(f"[Budget] Failed to save state: {e}")

    def _check_day_rollover(self):
        """Reset daily counters if a new day started."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        month = datetime.now(timezone.utc).strftime("%Y-%m")

        if today != self._current_day:
            print(f"[Budget] New day: {today} - resetting daily counters "
                  f"(yesterday: ${self.daily_cost_usd:.4f}, {self.daily_calls} calls)")
            self.daily_cost_usd = 0.0
            self.daily_calls = 0
            self._current_day = today
            # Clear exhaustion if it was daily limit
            if self._budget_exhausted and "daily" in self._exhaustion_reason.lower():
                self._budget_exhausted = False
                self._exhaustion_reason = ""
                print("[Budget] Daily budget reset - trading resumed")

        if month != self._current_month:
            print(f"[Budget] New month: {month} - resetting monthly counters")
            self.monthly_cost_usd = 0.0
            self._current_month = month
            if self._budget_exhausted and "monthly" in self._exhaustion_reason.lower():
                self._budget_exhausted = False
                self._exhaustion_reason = ""
                print("[Budget] Monthly budget reset - trading resumed")

    def record_usage(self, model: str, input_tokens: int, output_tokens: int):
        """Record token usage from an API call and update costs."""
        self._check_day_rollover()

        # Calculate cost
        pricing = PRICING.get(model, PRICING["default"])
        cost = (input_tokens * pricing["input"] + output_tokens * pricing["output"]) / 1_000_000

        # Update counters
        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cost_usd += cost
        self.daily_cost_usd += cost
        self.monthly_cost_usd += cost
        self.api_calls += 1
        self.daily_calls += 1

        # Check budget limits
        if self.daily_cost_usd >= self.daily_budget:
            self._budget_exhausted = True
            self._exhaustion_reason = f"Daily budget exceeded: ${self.daily_cost_usd:.4f} >= ${self.daily_budget:.2f}"
            print(f"\n[Budget] WARNING: {self._exhaustion_reason}")
            print(f"[Budget] Trading PAUSED until next day (UTC)")

        if self.monthly_cost_usd >= self.monthly_budget:
            self._budget_exhausted = True
            self._exhaustion_reason = f"Monthly budget exceeded: ${self.monthly_cost_usd:.4f} >= ${self.monthly_budget:.2f}"
            print(f"\n[Budget] WARNING: {self._exhaustion_reason}")
            print(f"[Budget] Trading PAUSED until next month (UTC)")

        # Save every 10 calls
        if self.api_calls % 10 == 0:
            self._save_state()

    def can_trade(self) -> bool:
        """Check if we're within budget and allowed to make new trades."""
        self._check_day_rollover()
        return not self._budget_exhausted

    @property
    def budget_exhausted(self) -> bool:
        self._check_day_rollover()
        return self._budget_exhausted

    @property
    def exhaustion_reason(self) -> str:
        return self._exhaustion_reason

    @property
    def daily_remaining(self) -> float:
        return max(0, self.daily_budget - self.daily_cost_usd)

    @property
    def monthly_remaining(self) -> float:
        return max(0, self.monthly_budget - self.monthly_cost_usd)

    def get_stats(self) -> dict:
        """Return budget statistics for dashboard/logging."""
        self._check_day_rollover()
        return {
            "daily_cost": round(self.daily_cost_usd, 4),
            "daily_budget": self.daily_budget,
            "daily_remaining": round(self.daily_remaining, 4),
            "daily_pct": round(self.daily_cost_usd / self.daily_budget * 100, 1) if self.daily_budget > 0 else 0,
            "monthly_cost": round(self.monthly_cost_usd, 4),
            "monthly_budget": self.monthly_budget,
            "monthly_remaining": round(self.monthly_remaining, 4),
            "total_cost": round(self.total_cost_usd, 4),
            "api_calls_today": self.daily_calls,
            "api_calls_total": self.api_calls,
            "budget_exhausted": self._budget_exhausted,
            "exhaustion_reason": self._exhaustion_reason,
        }

    def force_save(self):
        """Force save state (call on shutdown)."""
        self._save_state()

    def __repr__(self):
        return (
            f"APIBudget(today=${self.daily_cost_usd:.4f}/{self.daily_budget:.2f}, "
            f"month=${self.monthly_cost_usd:.4f}/{self.monthly_budget:.2f}, "
            f"calls={self.daily_calls}/{self.api_calls})"
        )


# Singleton instance
_budget_tracker: APIBudgetTracker = None


def get_budget_tracker(daily_budget: float = 5.0, monthly_budget: float = 50.0) -> APIBudgetTracker:
    """Get or create the singleton budget tracker."""
    global _budget_tracker
    if _budget_tracker is None:
        _budget_tracker = APIBudgetTracker(daily_budget, monthly_budget)
    return _budget_tracker
