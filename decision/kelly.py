from config import settings


def calculate_position_size(
    p_swarm: float,
    market_price: float,
    direction: str,
    confidence: float = 1.0,
    bankroll: float = None,
    kelly_fraction: float = None,
    max_position: float = None,
) -> float:
    bankroll = bankroll or settings.BANKROLL
    kelly_fraction = kelly_fraction or settings.KELLY_FRACTION
    max_position = max_position or settings.MAX_POSITION_USD

    if direction == "BUY_YES":
        price = market_price
        p = p_swarm
    elif direction == "BUY_NO":
        price = 1.0 - market_price
        p = 1.0 - p_swarm
    else:
        return 0.0

    if price <= 0 or price >= 1:
        return 0.0

    # b = net decimal odds (payout per dollar risked)
    b = (1.0 / price) - 1.0
    q = 1.0 - p

    # Kelly fraction: f* = (bp - q) / b
    f_star = (b * p - q) / b

    if f_star <= 0:
        return 0.0

    # Scale by confidence: low confidence = smaller position
    confidence_scale = max(0.2, min(1.0, confidence))

    position = bankroll * f_star * kelly_fraction * confidence_scale
    position = min(position, max_position)
    position = round(position, 2)

    return position
