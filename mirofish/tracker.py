"""
Agent Performance Tracker
- Records each agent's probability estimates vs actual market outcomes
- Calculates accuracy scores (Brier score) per agent
- Provides market-type-specific weights for consensus calculation
"""

import json
import os
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timezone

DATA_DIR = "data"
TRACKER_FILE = os.path.join(DATA_DIR, "agent_tracker.json")

# Base market-type weights: boost specialists for their domain
# Data-driven personas: DataAnalyst, CalibrationExpert, RiskAssessor, MarketAnalyst, Contrarian
MARKET_TYPE_WEIGHTS = {
    "crypto": {
        "DataAnalyst": 1.8,
        "MarketAnalyst": 1.5,
        "RiskAssessor": 1.3,
    },
    "weather": {
        "DataAnalyst": 2.0,
        "CalibrationExpert": 1.5,
        "RiskAssessor": 1.2,
    },
    "sports": {
        "DataAnalyst": 1.5,
        "CalibrationExpert": 1.3,
        "Contrarian": 1.2,
    },
    "politics": {
        "CalibrationExpert": 1.5,
        "MarketAnalyst": 1.5,
        "Contrarian": 1.3,
    },
}


class AgentTracker:
    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.data = self._load()

    def _load(self) -> dict:
        if os.path.exists(TRACKER_FILE):
            try:
                with open(TRACKER_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {"agents": {}, "predictions": []}

    def _save(self):
        try:
            with open(TRACKER_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False, default=str)
        except IOError as e:
            print(f"[Tracker] Save error: {e}")

    def record_prediction(
        self,
        market_id: str,
        market_question: str,
        market_type: str,
        agent_estimates: Dict[str, float],
        market_price: float,
    ):
        """Record agents' probability estimates for a market."""
        prediction = {
            "market_id": market_id,
            "market_question": market_question[:80],
            "market_type": market_type,
            "agent_estimates": agent_estimates,
            "market_price": market_price,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "resolved": False,
            "outcome": None,
        }
        self.data["predictions"].append(prediction)
        # Keep last 500 predictions
        if len(self.data["predictions"]) > 500:
            self.data["predictions"] = self.data["predictions"][-500:]
        self._save()

    def resolve_market(self, market_id: str, outcome_yes: bool):
        """Mark a market as resolved and update agent accuracy scores."""
        outcome = 1.0 if outcome_yes else 0.0
        updated = 0

        for pred in self.data["predictions"]:
            if pred["market_id"] == market_id and not pred["resolved"]:
                pred["resolved"] = True
                pred["outcome"] = outcome

                # Calculate Brier score for each agent
                for agent_name, estimate in pred["agent_estimates"].items():
                    prob = estimate / 100.0  # Convert 0-100 to 0-1
                    brier = (prob - outcome) ** 2  # 0 = perfect, 1 = worst

                    if agent_name not in self.data["agents"]:
                        self.data["agents"][agent_name] = {
                            "total_predictions": 0,
                            "brier_sum": 0.0,
                            "brier_by_type": {},
                            "accuracy_score": 1.0,
                        }

                    agent = self.data["agents"][agent_name]
                    agent["total_predictions"] += 1
                    agent["brier_sum"] += brier

                    # Track by market type
                    mtype = pred.get("market_type", "general")
                    if mtype not in agent["brier_by_type"]:
                        agent["brier_by_type"][mtype] = {"count": 0, "sum": 0.0}
                    agent["brier_by_type"][mtype]["count"] += 1
                    agent["brier_by_type"][mtype]["sum"] += brier

                    # Accuracy score: 1.0 - avg_brier (higher = better, range 0-1)
                    avg_brier = agent["brier_sum"] / agent["total_predictions"]
                    agent["accuracy_score"] = round(1.0 - avg_brier, 4)

                updated += 1

        if updated > 0:
            self._save()
            print(f"[Tracker] Resolved market {market_id}: "
                  f"{'YES' if outcome_yes else 'NO'}, updated {updated} predictions")
        return updated

    def get_weights(
        self, agent_names: List[str], market_type: str
    ) -> Dict[str, float]:
        """
        Calculate combined weights for each agent based on:
        1. Historical accuracy (Brier score)
        2. Market-type specialization bonus

        Returns: {agent_name: weight} where weights are normalized
        """
        weights = {}
        type_bonuses = MARKET_TYPE_WEIGHTS.get(market_type, {})

        for name in agent_names:
            # Base weight from historical accuracy
            agent_data = self.data["agents"].get(name)
            if agent_data and agent_data["total_predictions"] >= 3:
                # Use accuracy_score (0-1, higher=better)
                accuracy_weight = 0.5 + agent_data["accuracy_score"]

                # Type-specific accuracy if available
                type_data = agent_data["brier_by_type"].get(market_type)
                if type_data and type_data["count"] >= 2:
                    type_brier = type_data["sum"] / type_data["count"]
                    type_accuracy = 1.0 - type_brier
                    accuracy_weight = 0.5 + type_accuracy
            else:
                # Not enough data yet: neutral weight
                accuracy_weight = 1.0

            # Market-type specialization bonus
            type_bonus = type_bonuses.get(name, 1.0)

            # Combined weight
            weights[name] = round(accuracy_weight * type_bonus, 3)

        # Normalize so average weight = 1.0
        if weights:
            avg = sum(weights.values()) / len(weights)
            if avg > 0:
                weights = {k: round(v / avg, 3) for k, v in weights.items()}

        return weights

    def get_agent_stats(self) -> List[dict]:
        """Return agent stats for dashboard display."""
        stats = []
        for name, data in self.data["agents"].items():
            stats.append({
                "name": name,
                "predictions": data["total_predictions"],
                "accuracy": data["accuracy_score"],
                "brier_avg": round(
                    data["brier_sum"] / data["total_predictions"], 4
                ) if data["total_predictions"] > 0 else None,
                "by_type": {
                    t: {
                        "count": d["count"],
                        "accuracy": round(1.0 - d["sum"] / d["count"], 4)
                    }
                    for t, d in data.get("brier_by_type", {}).items()
                    if d["count"] > 0
                },
            })
        stats.sort(key=lambda x: x["accuracy"], reverse=True)
        return stats
