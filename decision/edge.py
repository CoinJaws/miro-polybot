from pydantic import BaseModel


class EdgeResult(BaseModel):
    has_edge: bool
    direction: str  # "BUY_YES", "BUY_NO", or "PASS"
    edge: float
    p_swarm: float
    market_price: float
    confidence: float


def detect_edge(
    p_swarm: float, market_price: float, confidence: float, threshold: float = 0.10
) -> EdgeResult:
    edge = abs(p_swarm - market_price)

    # Confidence-adjusted threshold: low confidence requires bigger edge
    # At 100% confidence: use base threshold
    # At 50% confidence: need 2x the threshold
    # Below 40% confidence: never trade
    if confidence < 0.4:
        return EdgeResult(
            has_edge=False, direction="PASS", edge=edge,
            p_swarm=p_swarm, market_price=market_price, confidence=confidence,
        )

    adjusted_threshold = threshold / max(0.3, confidence)

    if edge < adjusted_threshold:
        return EdgeResult(
            has_edge=False, direction="PASS", edge=edge,
            p_swarm=p_swarm, market_price=market_price, confidence=confidence,
        )

    # Avoid extreme market prices (near 0% or 100%) - unreliable
    if market_price < 0.05 or market_price > 0.95:
        return EdgeResult(
            has_edge=False, direction="PASS", edge=edge,
            p_swarm=p_swarm, market_price=market_price, confidence=confidence,
        )

    direction = "BUY_YES" if p_swarm > market_price else "BUY_NO"

    return EdgeResult(
        has_edge=True, direction=direction, edge=edge,
        p_swarm=p_swarm, market_price=market_price, confidence=confidence,
    )
