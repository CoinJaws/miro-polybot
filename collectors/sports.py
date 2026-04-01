"""
Sports Data Collector — TheSportsDB + Statistical Baselines
Provides data-driven probability estimates for sports markets.
"""

import re
import asyncio
import aiohttp
from dataclasses import dataclass, field
from typing import Optional, List, Tuple
from datetime import datetime, timezone

API_BASE = "https://www.thesportsdb.com/api/v1/json/3"

# League average goals/runs per game (historical baselines)
LEAGUE_BASELINES = {
    # Soccer: avg total goals per match
    "la liga": {"avg_goals": 2.65, "btts_pct": 0.52},
    "spanish la liga": {"avg_goals": 2.65, "btts_pct": 0.52},
    "premier league": {"avg_goals": 2.85, "btts_pct": 0.55},
    "english premier league": {"avg_goals": 2.85, "btts_pct": 0.55},
    "bundesliga": {"avg_goals": 3.05, "btts_pct": 0.58},
    "german bundesliga": {"avg_goals": 3.05, "btts_pct": 0.58},
    "serie a": {"avg_goals": 2.70, "btts_pct": 0.53},
    "italian serie a": {"avg_goals": 2.70, "btts_pct": 0.53},
    "ligue 1": {"avg_goals": 2.60, "btts_pct": 0.50},
    "french ligue 1": {"avg_goals": 2.60, "btts_pct": 0.50},
    "eredivisie": {"avg_goals": 3.15, "btts_pct": 0.60},
    "champions league": {"avg_goals": 2.95, "btts_pct": 0.56},
    "europa league": {"avg_goals": 2.75, "btts_pct": 0.52},
    "j1 league": {"avg_goals": 2.70, "btts_pct": 0.53},
    "j-league": {"avg_goals": 2.70, "btts_pct": 0.53},
    "mls": {"avg_goals": 2.95, "btts_pct": 0.55},
    "world cup qualification": {"avg_goals": 2.50, "btts_pct": 0.48},
    # Baseball: avg total runs per game
    "mlb": {"avg_runs": 8.6},
    "mlb spring training": {"avg_runs": 9.2},
    # Tennis: rough upset rates
    "wta": {"upset_rate": 0.30},
    "atp": {"upset_rate": 0.25},
    # Default
    "default_soccer": {"avg_goals": 2.75, "btts_pct": 0.53},
    "default_baseball": {"avg_runs": 8.8},
}


@dataclass
class SportsData:
    home_team: str = ""
    away_team: str = ""
    league: str = ""
    sport: str = ""
    home_team_id: str = ""
    away_team_id: str = ""
    # Recent form
    home_last_results: List[dict] = field(default_factory=list)
    away_last_results: List[dict] = field(default_factory=list)
    h2h_results: List[dict] = field(default_factory=list)
    # Computed stats
    home_win_pct: float = 0.5
    away_win_pct: float = 0.5
    avg_total_goals: float = 2.75
    btts_pct: float = 0.53
    data_confidence: float = 0.0  # 0 = no data, 1 = strong data


_team_cache: dict = {}
_session: Optional[aiohttp.ClientSession] = None


async def _get_session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15)
        )
    return _session


async def search_team(name: str) -> Optional[dict]:
    """Search for a team by name, return {idTeam, strTeam, strLeague, strSport}."""
    if name.lower() in _team_cache:
        return _team_cache[name.lower()]

    session = await _get_session()
    try:
        url = f"{API_BASE}/searchteams.php"
        async with session.get(url, params={"t": name}) as resp:
            if resp.status == 200:
                data = await resp.json()
                teams = data.get("teams") or []
                if teams:
                    t = teams[0]
                    result = {
                        "idTeam": t.get("idTeam", ""),
                        "strTeam": t.get("strTeam", ""),
                        "strLeague": t.get("strLeague", ""),
                        "strSport": t.get("strSport", ""),
                    }
                    _team_cache[name.lower()] = result
                    return result
    except Exception:
        pass
    return None


async def get_h2h(team1: str, team2: str) -> List[dict]:
    """Get head-to-head results between two teams."""
    session = await _get_session()
    try:
        query = f"{team1} vs {team2}"
        url = f"{API_BASE}/searchevents.php"
        async with session.get(url, params={"e": query}) as resp:
            if resp.status == 200:
                data = await resp.json()
                events = data.get("event") or []
                results = []
                for e in events:
                    home_score = e.get("intHomeScore")
                    away_score = e.get("intAwayScore")
                    if home_score is not None and away_score is not None:
                        try:
                            results.append({
                                "home": e.get("strHomeTeam", ""),
                                "away": e.get("strAwayTeam", ""),
                                "home_score": int(home_score),
                                "away_score": int(away_score),
                                "date": e.get("dateEvent", ""),
                                "league": e.get("strLeague", ""),
                            })
                        except (ValueError, TypeError):
                            pass
                return results[:10]
    except Exception:
        pass
    return []


def extract_teams_from_question(question: str) -> Tuple[str, str, str]:
    """
    Extract home team, away team, and market type from question.
    Returns: (home_team, away_team, market_type)
    market_type: 'ou' (over/under), 'btts' (both teams to score),
                 'winner' (match winner), 'unknown'
    """
    q = question.strip()

    # Detect market type
    market_type = "unknown"
    if re.search(r"O/U\s*\d", q, re.IGNORECASE):
        market_type = "ou"
    elif re.search(r"over.?under|total.?goals|total.?runs", q, re.IGNORECASE):
        market_type = "ou"
    elif re.search(r"both teams? to score|btts", q, re.IGNORECASE):
        market_type = "btts"
    elif re.search(r"(win|beat|defeat|winner)", q, re.IGNORECASE):
        market_type = "winner"

    # Extract team names: "Team A vs. Team B: ..."
    patterns = [
        r"^(.+?)\s+vs\.?\s+(.+?)[\s:]+",      # "Team A vs Team B:"
        r"^(.+?)\s+vs\.?\s+(.+?)$",             # "Team A vs Team B"
        r"^Will\s+(.+?)\s+(?:beat|defeat)\s+(.+?)[\s?]",  # "Will X beat Y?"
    ]

    for pattern in patterns:
        m = re.match(pattern, q, re.IGNORECASE)
        if m:
            home = m.group(1).strip()
            away = m.group(2).strip()
            # Clean up common suffixes
            for suffix in [": O/U", ": Both", ": Winner", "?"]:
                away = away.split(suffix)[0].strip()
            # Remove "FC", "CF" etc. for cleaner search
            return home, away, market_type

    return "", "", market_type


def extract_ou_line(question: str) -> Optional[float]:
    """Extract Over/Under line from question. e.g., 'O/U 2.5' -> 2.5"""
    m = re.search(r"O/U\s*(\d+\.?\d*)", question, re.IGNORECASE)
    if m:
        return float(m.group(1))
    m = re.search(r"(?:over|under)\s*(\d+\.?\d*)", question, re.IGNORECASE)
    if m:
        return float(m.group(1))
    return None


def estimate_ou_probability(
    line: float, avg_total: float, sport: str = "soccer"
) -> float:
    """
    Estimate P(Over) for a given O/U line using Poisson-like approximation.
    Based on league average total goals/runs.
    """
    if sport == "baseball":
        # Baseball: roughly normal distribution around avg
        # Use simple z-score approximation, std ~3.0 runs
        std = 3.0
        z = (line - avg_total) / std
        # P(over) = P(total > line) ≈ 1 - Phi(z)
        # Simple sigmoid approximation
        import math
        p_over = 1.0 / (1.0 + math.exp(1.7 * z))
    else:
        # Soccer: Poisson-like, std ~1.3 goals
        std = 1.3
        import math
        z = (line - avg_total) / std
        p_over = 1.0 / (1.0 + math.exp(1.7 * z))

    return max(0.05, min(0.95, p_over))


def estimate_btts_probability(btts_pct: float, h2h_results: list) -> float:
    """Estimate P(Both Teams to Score) from league baseline + H2H."""
    if not h2h_results:
        return btts_pct

    # Count BTTS in H2H
    btts_count = sum(
        1 for r in h2h_results
        if r.get("home_score", 0) > 0 and r.get("away_score", 0) > 0
    )
    h2h_btts = btts_count / len(h2h_results) if h2h_results else 0.5

    # Blend: 60% H2H, 40% league baseline
    weight = min(0.6, len(h2h_results) * 0.15)  # More H2H data = more weight
    return weight * h2h_btts + (1 - weight) * btts_pct


async def analyze_sports_market(question: str) -> Optional[SportsData]:
    """
    Full sports analysis pipeline for a market question.
    Returns SportsData with probability estimates, or None if not a sports market.
    """
    home_name, away_name, market_type = extract_teams_from_question(question)
    if not home_name or not away_name:
        return None

    data = SportsData(home_team=home_name, away_team=away_name)

    # 1. Look up teams
    home_info, away_info = await asyncio.gather(
        search_team(home_name),
        search_team(away_name),
    )

    if home_info:
        data.home_team_id = home_info.get("idTeam", "")
        data.league = home_info.get("strLeague", "")
        data.sport = home_info.get("strSport", "Soccer")
    if away_info:
        data.away_team_id = away_info.get("idTeam", "")
        if not data.league:
            data.league = away_info.get("strLeague", "")

    # 2. Get H2H history
    await asyncio.sleep(0.5)  # Rate limit
    h2h = await get_h2h(home_name, away_name)
    data.h2h_results = h2h

    # 3. Compute stats from H2H
    if h2h:
        total_goals_list = [r["home_score"] + r["away_score"] for r in h2h]
        data.avg_total_goals = sum(total_goals_list) / len(total_goals_list)

        home_wins = sum(1 for r in h2h if r["home_score"] > r["away_score"])
        away_wins = sum(1 for r in h2h if r["away_score"] > r["home_score"])
        total = len(h2h)
        data.home_win_pct = home_wins / total if total > 0 else 0.5
        data.away_win_pct = away_wins / total if total > 0 else 0.5

        btts_count = sum(
            1 for r in h2h if r["home_score"] > 0 and r["away_score"] > 0
        )
        data.btts_pct = btts_count / total if total > 0 else 0.53

        data.data_confidence = min(0.6, len(h2h) * 0.15)

    # 4. Blend with league baselines
    league_key = data.league.lower() if data.league else ""
    baseline = LEAGUE_BASELINES.get(league_key)
    if not baseline:
        # Try partial match
        for k, v in LEAGUE_BASELINES.items():
            if k in league_key or league_key in k:
                baseline = v
                break
    if not baseline:
        sport_lower = data.sport.lower() if data.sport else "soccer"
        if "baseball" in sport_lower:
            baseline = LEAGUE_BASELINES["default_baseball"]
        else:
            baseline = LEAGUE_BASELINES["default_soccer"]

    # Blend H2H with baseline
    if h2h:
        w = data.data_confidence
        if "avg_goals" in baseline:
            data.avg_total_goals = (
                w * data.avg_total_goals + (1 - w) * baseline["avg_goals"]
            )
        elif "avg_runs" in baseline:
            data.avg_total_goals = (
                w * data.avg_total_goals + (1 - w) * baseline["avg_runs"]
            )
        if "btts_pct" in baseline:
            data.btts_pct = w * data.btts_pct + (1 - w) * baseline["btts_pct"]
    else:
        # No H2H — use pure baseline
        data.avg_total_goals = baseline.get(
            "avg_goals", baseline.get("avg_runs", 2.75)
        )
        data.btts_pct = baseline.get("btts_pct", 0.53)
        data.data_confidence = 0.25  # Baseline only = low confidence

    return data


def estimate_probability(
    sports_data: SportsData, question: str
) -> Tuple[float, float]:
    """
    Estimate P(YES) for the sports market question.
    Returns: (probability, confidence)
    """
    market_type = extract_teams_from_question(question)[2]
    sport = sports_data.sport.lower() if sports_data.sport else "soccer"

    if market_type == "ou":
        line = extract_ou_line(question)
        if line is not None:
            sport_type = "baseball" if "baseball" in sport else "soccer"
            p_over = estimate_ou_probability(
                line, sports_data.avg_total_goals, sport_type
            )
            # The market question asks "Over" = YES
            return round(p_over, 3), sports_data.data_confidence
        return 0.5, 0.0

    elif market_type == "btts":
        p_btts = sports_data.btts_pct
        return round(p_btts, 3), sports_data.data_confidence

    elif market_type == "winner":
        # Check which team the question asks about
        q_lower = question.lower()
        if sports_data.home_team.lower() in q_lower:
            return round(sports_data.home_win_pct, 3), sports_data.data_confidence
        elif sports_data.away_team.lower() in q_lower:
            return round(sports_data.away_win_pct, 3), sports_data.data_confidence
        return 0.5, 0.0

    return 0.5, 0.0


def format_sports_context(sports_data: SportsData, question: str) -> str:
    """Format sports data into context string for the debate agents."""
    lines = []
    lines.append(f"=== SPORTS DATA MODEL ===")
    lines.append(f"Home: {sports_data.home_team} | Away: {sports_data.away_team}")
    lines.append(f"League: {sports_data.league} | Sport: {sports_data.sport}")

    if sports_data.h2h_results:
        lines.append(f"\nHead-to-Head (last {len(sports_data.h2h_results)} matches):")
        for r in sports_data.h2h_results[:5]:
            lines.append(
                f"  {r['home']} {r['home_score']}-{r['away_score']} {r['away']}"
                f" ({r.get('date', '')})"
            )
        lines.append(f"  H2H avg total: {sports_data.avg_total_goals:.1f}")
        lines.append(f"  Home win: {sports_data.home_win_pct:.0%} | "
                      f"Away win: {sports_data.away_win_pct:.0%}")
        lines.append(f"  BTTS rate: {sports_data.btts_pct:.0%}")

    prob, conf = estimate_probability(sports_data, question)
    lines.append(f"\nDATA MODEL ESTIMATE: {prob:.0%} (confidence: {conf:.0%})")
    lines.append(f"=== END SPORTS DATA ===")

    return "\n".join(lines)
