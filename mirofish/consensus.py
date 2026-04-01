import statistics
from typing import Dict, List, Optional, Tuple


def calculate_p_swarm(
    probabilities: List[float],
    agent_names: Optional[List[str]] = None,
    weights: Optional[Dict[str, float]] = None,
    outlier_count: int = 0,
) -> Tuple[float, float]:
    """
    Calculate consensus probability and confidence from agent probabilities.

    If weights are provided, uses weighted median instead of simple median.
    Weights come from AgentTracker (accuracy + market-type bonuses).
    outlier_count: number of agents flagged as outliers — reduces confidence.

    Returns:
        (p_swarm, confidence) where p_swarm is 0.0-1.0 and confidence is 0.0-1.0
    """
    if not probabilities:
        return 0.5, 0.0

    # Use weighted median if weights available
    if weights and agent_names and len(agent_names) == len(probabilities):
        p_swarm = _weighted_median(probabilities, agent_names, weights) / 100.0
    else:
        p_swarm = statistics.median(probabilities) / 100.0

    p_swarm = max(0.0, min(1.0, p_swarm))

    # Confidence = 1 - normalized std dev
    if len(probabilities) > 1:
        std = statistics.stdev(probabilities)
        confidence = max(0.0, min(1.0, 1.0 - (std / 50.0)))
    else:
        confidence = 0.5

    # Outlier penalty: each outlier reduces confidence by 5%
    # Strong outliers signal genuine uncertainty the consensus may miss
    if outlier_count > 0 and len(probabilities) > 0:
        penalty = 0.05 * outlier_count
        confidence = max(0.1, confidence - penalty)

    return p_swarm, confidence


def _weighted_median(
    values: List[float],
    names: List[str],
    weights: Dict[str, float],
) -> float:
    """
    Weighted median: sorts values by magnitude, accumulates weights,
    picks the value where cumulative weight crosses 50%.
    """
    # Pair values with their weights
    pairs = []
    for val, name in zip(values, names):
        w = weights.get(name, 1.0)
        pairs.append((val, w))

    # Sort by value
    pairs.sort(key=lambda x: x[0])

    total_weight = sum(w for _, w in pairs)
    if total_weight <= 0:
        return statistics.median(values)

    cumulative = 0.0
    half = total_weight / 2.0

    for val, w in pairs:
        cumulative += w
        if cumulative >= half:
            return val

    return pairs[-1][0]
