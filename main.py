import asyncio
import signal
import sys
from datetime import datetime, timezone

# Fix Windows cp949 encoding issue - force UTF-8 output
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Prevent uvicorn from killing the process via sys.exit
_original_exit = sys.exit
def _safe_exit(code=0):
    if code != 0:
        print(f"[Safety] Blocked sys.exit({code}) - pipeline continues")
        raise SystemExit(code)
    _original_exit(code)
sys.exit = _safe_exit

from config import settings
from collectors.gamma import GammaClient
from collectors.news import NewsCollector
from collectors.weather import WeatherCollector
from collectors.crypto_data import CryptoDataCollector
from collectors.sports import (
    analyze_sports_market, estimate_probability as sports_estimate,
    format_sports_context,
)
from mirofish.debate import DebateEngine
from mirofish.consensus import calculate_p_swarm
from mirofish.tracker import AgentTracker
from decision.edge import detect_edge
from decision.claude_judge import ClaudeJudge
from decision.kelly import calculate_position_size
from execution.trader import PolyTrader
from execution.logger import TradeLogger
from execution.exit_manager import ExitManager
from execution.api_budget import get_budget_tracker
import re as _re_global


def parse_resolve_info(question: str) -> tuple:
    """Parse resolution type and estimated date from market question.
    Returns (resolve_type, resolve_date, days_estimate)."""
    ql = question.lower()

    # Weather: "temperature in X on April 6" → resolves that day
    if any(kw in ql for kw in ['temperature', 'highest temp', 'lowest temp']):
        m = _re_global.search(r'(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d+)', ql)
        if m:
            month_str, day = m.group(1).title(), m.group(2)
            return "WEATHER", f"{month_str} {day}", 3

    # Sports: "X vs Y" → resolves after match (same day)
    if any(kw in ql for kw in [' vs.', ' vs ', 'o/u ', 'both teams', 'sets o/u', 'map 1 winner', 'map 2 winner']):
        return "SPORTS", "After match", 1

    # Tweet/post counts with date ranges
    if any(kw in ql for kw in ['tweet', 'post ']):
        m = _re_global.search(r'(april|march|may)\s+(\d+)', ql)
        if m:
            return "EVENT", f"{m.group(1).title()} {m.group(2)}", 5

    # Specific known long-term markets
    if 'fields medal' in ql:
        return "LONG-TERM", "Jul 2026", 120
    if 'wimbledon' in ql:
        return "LONG-TERM", "Jul 2026", 120
    if 'senate' in ql or 'election' in ql:
        return "LONG-TERM", "Nov 2026", 240
    if 'by june' in ql:
        return "MEDIUM", "Jun 2026", 60
    if 'by may' in ql or 'end of may' in ql:
        return "MEDIUM", "May 2026", 30
    if 'by december' in ql or 'by dec' in ql:
        return "LONG-TERM", "Dec 2026", 270
    if 'end of april' in ql or 'in april' in ql:
        return "SHORT", "Apr 2026", 30
    if 'end of day' in ql or 'close above' in ql or 'close below' in ql:
        return "DAILY", "Today/Tomorrow", 2

    return "UNKNOWN", "", 30


# Global state for dashboard
current_state = {
    "phase": "STARTING",
    "cycle_count": 0,
    "last_cycle": None,
    "last_signal": None,
    "active_positions": [],
    "start_time": datetime.now(timezone.utc).isoformat(),
}

# WebSocket broadcast function (set by dashboard server)
_broadcast_fn = None


def set_broadcast(fn):
    global _broadcast_fn
    _broadcast_fn = fn


async def broadcast(msg_type: str, data: dict):
    if _broadcast_fn:
        await _broadcast_fn({"type": msg_type, "data": data})


async def run_cycle(
    gamma: GammaClient,
    news: NewsCollector,
    weather: WeatherCollector,
    crypto_data: CryptoDataCollector,
    debate_engine: DebateEngine,
    judge: ClaudeJudge,
    trader: PolyTrader,
    logger: TradeLogger,
    tracker: AgentTracker = None,
    exit_manager: ExitManager = None,
):
    cycle_start = datetime.now(timezone.utc)
    current_state["cycle_count"] += 1
    cycle_num = current_state["cycle_count"]
    print(f"\n{'='*60}")
    print(f"[Cycle {cycle_num}] {cycle_start.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"{'='*60}")

    # ── PRE-CYCLE RECONCILIATION ─────────────────────────
    # Quick sync before each cycle to catch any drift
    if settings.is_live_trading:
        try:
            exchange_trades = await trader.get_recent_trades(since_hours=168)  # 7 days
            logger.reconcile_with_exchange(exchange_trades)
        except Exception as e:
            print(f"[Cycle {cycle_num}] Pre-cycle reconcile failed (non-fatal): {e}")

    # Fetch real Polymarket USDC balance
    real_balance = -1.0
    try:
        real_balance = await trader.get_balance_usdc()
        if real_balance >= 0:
            current_state["real_balance_usdc"] = real_balance
            print(f"[Balance] Polymarket USDC: ${real_balance:.2f}")
            if real_balance < 2.0 and settings.is_live_trading:
                print(f"[Balance] WARNING: USDC too low (${real_balance:.2f}) - trades will be skipped this cycle")
    except Exception as e:
        print(f"[Balance] Failed to fetch: {e}")

    # ── BALANCE-BASED RESOLUTION DETECTION ───────────────
    # Check actual token balances on exchange to detect resolved positions
    # (Resolution doesn't show up in trade history — only share balances change)
    if settings.is_live_trading:
        open_tokens = [
            p.get("token_id", "") for p in logger.open_positions
            if p["status"] == "OPEN" and p.get("token_id")
        ]
        if open_tokens:
            try:
                token_balances = await trader.get_token_balances_batch(open_tokens)
                if token_balances:
                    resolved = logger.resolve_by_exchange_balances(token_balances)
                    if resolved > 0:
                        # Refresh balance after resolution (USDC may have increased)
                        real_balance = await trader.get_balance_usdc()
                        if real_balance >= 0:
                            current_state["real_balance_usdc"] = real_balance
                            print(f"[Balance] Updated after resolution: ${real_balance:.2f}")
            except Exception as e:
                print(f"[Balance-Resolve] Check failed (non-fatal): {e}")

    # STEP 0: Update open positions with current market prices (token_id based — reliable)
    open_pos = [p for p in logger.open_positions if p["status"] == "OPEN"]
    if open_pos:
        current_state["phase"] = "UPDATING"
        await broadcast("status_update", {"phase": "UPDATING", "cycle": cycle_num})
        open_tokens = list(set(
            p.get("token_id", "") for p in open_pos if p.get("token_id")
        ))
        print(f"[Step 0] Updating {len(open_pos)} positions via {len(open_tokens)} token IDs...")
        if open_tokens:
            token_data = await gamma.fetch_markets_by_token_ids(open_tokens)
            updated = logger.update_positions_by_token(token_data)
            print(f"[Step 0] Updated {updated} positions (token lookup: {len(token_data)}/{len(open_tokens)} found)")
        else:
            # Fallback: positions without token_id (shouldn't happen normally)
            open_ids = list(set(p["market_id"] for p in open_pos))
            market_data = await gamma.fetch_markets_by_ids(open_ids)
            updated = logger.update_positions(market_data)
            print(f"[Step 0] Updated {updated} positions (fallback conditionId lookup)")

        # Update tracker with resolved markets
        if tracker:
            for p in logger.open_positions:
                if p["status"] in ("RESOLVED_WIN", "RESOLVED_LOSS"):
                    outcome_yes = (p["direction"] == "BUY_YES" and p["status"] == "RESOLVED_WIN") or \
                                  (p["direction"] == "BUY_NO" and p["status"] == "RESOLVED_LOSS")
                    tracker.resolve_market(p["market_id"], outcome_yes)

        # Broadcast position updates (with resolution info)
        for p in logger.open_positions:
            await broadcast("position_update", {
                "market_id": p["market_id"],
                "market_question": p.get("market_question", "")[:50],
                "direction": p["direction"],
                "entry_price": p["entry_price"],
                "current_price": p["current_price"],
                "size_usd": p["size_usd"],
                "unrealized_pnl": p.get("unrealized_pnl", 0),
                "realized_pnl": p.get("realized_pnl"),
                "status": p["status"],
                "resolve_type": p.get("resolve_type", ""),
                "resolve_date": p.get("resolve_date", ""),
            })

    # STEP 0.5: Evaluate exits on open positions
    if exit_manager and open_pos:
        # EXIT DISABLED — 매도 판단 중지 (포지션은 만기 resolution까지 보유)
        exit_signals = exit_manager.evaluate_exits(logger.open_positions)
        if exit_signals:
            print(f"[Exit] DISABLED - {len(exit_signals)} signal(s) detected but selling is OFF")
            for sig in exit_signals:
                print(f"[Exit] (LOG ONLY) {sig.reason} | {sig.market_question[:40]} | "
                      f"ROI: {sig.roi_pct:+.1f}% | PNL: ${sig.unrealized_pnl:+.2f}")

    # STEP 1: Data Collection
    current_state["phase"] = "COLLECTING"
    await broadcast("status_update", {"phase": "COLLECTING", "cycle": cycle_num})

    markets = await gamma.fetch_active_markets(
        limit=settings.MAX_MARKETS,
        exclude_crypto=getattr(settings, 'EXCLUDE_CRYPTO', False),
    )
    if not markets:
        print("[Cycle] No markets found, skipping")
        return

    news_items = await news.fetch_rss_feeds(settings.rss_feed_list)
    print(f"[Step 1] Fetched {len(markets)} markets, {len(news_items)} news items")

    trade_count = 0
    pass_count = 0

    for idx, market in enumerate(markets):
        if idx > 0:
            await asyncio.sleep(3)  # Rate limit between markets

        # Pre-filter: skip long-term markets (>90 days to resolution)
        _rtype, _rdate, _rdays = parse_resolve_info(market.question)
        if _rdays > 90:
            print(f"[Filter] SKIP long-term ({_rtype}, ~{_rdays}d): {market.question[:50].encode('ascii', 'replace').decode('ascii')}")
            pass_count += 1
            continue

        # Pre-filter: skip low-quality market types before wasting API calls
        q_lower = market.question.lower()
        if any(p in q_lower for p in ["up or down", "上升还是下降"]):
            print(f"[Filter] SKIP short-term direction: {market.question[:50].encode('ascii', 'replace').decode('ascii')}")
            pass_count += 1
            continue

        # Pre-filter: skip "between X-Y" exact range weather markets (very low hit rate)
        import re as _re
        if _re.search(r'between\s+\d+[\-–]\d+', q_lower) and any(
            kw in q_lower for kw in ["temperature", "temp", "highest", "lowest"]
        ):
            print(f"[Filter] SKIP exact-range weather (low probability): {market.question[:50].encode('ascii', 'replace').decode('ascii')}")
            pass_count += 1
            continue

        # Pre-filter: skip "exact score" markets
        if "exact score" in q_lower:
            pass_count += 1
            continue

        # Generate seed document with weather data if applicable
        seed_doc = news.generate_seed_document(market, news_items)

        # DATA-FIRST: Collect real data before debate
        data_model_prob = None  # Data-driven probability estimate (if available)
        data_confidence = 0.0   # How much we trust the data model

        # Inject weather forecast for weather markets
        weather_info = WeatherCollector.extract_weather_info(market.question)
        if weather_info and weather_info.get("city"):
            forecast = await weather.get_forecast(weather_info["city"])
            if forecast:
                weather_seed = (
                    f"\n\n=== REAL WEATHER FORECAST DATA ===\n"
                    f"City: {weather_info['city'].title()}\n"
                    f"Current: {forecast['current_temp_c']}C "
                    f"(feels like {forecast['current_feels_c']}C)\n"
                    f"Humidity: {forecast['current_humidity']}%\n"
                )
                for fd in forecast.get("forecasts", [])[:3]:
                    weather_seed += (
                        f"  {fd['date']}: High {fd['max_c']}C, Low {fd['min_c']}C, "
                        f"Avg {fd['avg_c']}C, Hourly: {fd.get('hourly_temps', [])}\n"
                    )
                if weather_info.get("temp_c") is not None:
                    date_idx = weather_info.get("target_date_idx", 0)
                    prob = weather.estimate_temp_probability(
                        forecast, weather_info["temp_c"],
                        weather_info.get("comparison", "exact"),
                        target_date_idx=date_idx,
                    )
                    weather_seed += (
                        f"\nTarget date index: {date_idx} (0=today, 1=tomorrow, 2=day after)\n"
                        f"DATA MODEL ESTIMATE: {prob:.0%} probability of "
                        f"{weather_info['comparison']} {weather_info['temp_c']}C\n"
                        f"=== END WEATHER DATA ===\n"
                    )
                    data_model_prob = prob * 100  # Convert to 0-100 scale
                    # Confidence decreases with forecast distance
                    data_confidence = max(0.4, 0.8 - date_idx * 0.15)
                seed_doc = weather_seed + seed_doc
                print(f"[Weather] Data model: {data_model_prob:.0f}% for {weather_info['city']}")

        # Inject crypto price data for crypto markets
        crypto_info = CryptoDataCollector.extract_crypto_info(market.question)
        if crypto_info and crypto_info.get("coin"):
            price_data = await crypto_data.get_price_data(crypto_info["coin_id"])
            if price_data:
                crypto_seed = (
                    f"\n\n=== REAL CRYPTO PRICE DATA ===\n"
                    f"Coin: {price_data['symbol']}\n"
                    f"Current Price: ${price_data['price_usd']:,.2f}\n"
                    f"24h High/Low: ${price_data['high_24h']:,.2f} / ${price_data['low_24h']:,.2f}\n"
                    f"24h Change: {price_data['price_change_24h_pct']:+.1f}%\n"
                    f"7d Change: {price_data['price_change_7d_pct']:+.1f}%\n"
                    f"30d Change: {price_data['price_change_30d_pct']:+.1f}%\n"
                    f"7d Volatility: {price_data.get('volatility_7d', 0):.1%}\n"
                    f"Trend (24h SMA vs 48h SMA): {price_data.get('trend', 'N/A')} "
                    f"(strength: {price_data.get('trend_strength', 0):.2%})\n"
                    f"Market Cap: ${price_data['market_cap_usd']:,.0f}\n"
                    f"24h Volume: ${price_data['total_volume_usd']:,.0f}\n"
                )
                if crypto_info.get("target_price") is not None:
                    prob = crypto_data.estimate_price_probability(
                        price_data, crypto_info["target_price"],
                        crypto_info.get("comparison", "above"),
                        crypto_info.get("timeframe_hours", 24),
                    )
                    pct_move = ((crypto_info["target_price"] - price_data["price_usd"])
                                / price_data["price_usd"] * 100)
                    crypto_seed += (
                        f"\nTarget: ${crypto_info['target_price']:,.2f} "
                        f"({crypto_info['comparison']})\n"
                        f"Move needed: {pct_move:+.1f}%\n"
                        f"DATA MODEL ESTIMATE: {prob:.0%} probability\n"
                    )
                    data_model_prob = prob * 100
                    data_confidence = 0.5  # Crypto is inherently less predictable
                crypto_seed += f"=== END CRYPTO DATA ===\n"
                seed_doc = crypto_seed + seed_doc
                _dm = f"{data_model_prob:.0f}%" if data_model_prob is not None else "N/A"
                print(f"[Crypto] {price_data.get('symbol','?')} ${price_data.get('price_usd',0):,.0f} | "
                      f"Model: {_dm} | Trend: {price_data.get('trend','?')}")

        # Inject sports data for sports markets (if no weather/crypto data already)
        if data_model_prob is None:
            try:
                sports_data = await analyze_sports_market(market.question)
                if sports_data and sports_data.data_confidence > 0:
                    sports_prob, sports_conf = sports_estimate(sports_data, market.question)
                    sports_seed = format_sports_context(sports_data, market.question)
                    seed_doc = sports_seed + "\n" + seed_doc
                    if sports_prob != 0.5 or sports_conf > 0.2:
                        data_model_prob = sports_prob * 100
                        data_confidence = sports_conf
                        _sp = f"{data_model_prob:.0f}%"
                        print(f"[Sports] {sports_data.home_team} vs {sports_data.away_team} | "
                              f"Model: {_sp} | Conf: {sports_conf:.0%} | "
                              f"H2H: {len(sports_data.h2h_results)} matches")
            except Exception as e:
                print(f"[Sports] Data error (non-fatal): {str(e)[:60]}")

        # Track whether this market has a data model backing
        has_data_model = data_model_prob is not None

        # STEP 2: MiroFish Simulation
        current_state["phase"] = "DEBATING"
        await broadcast("status_update", {
            "phase": "DEBATING",
            "cycle": cycle_num,
            "market": market.question[:60],
            "market_idx": idx + 1,
            "market_total": len(markets),
        })

        # CHECK API BUDGET - skip debate if budget exhausted
        budget = get_budget_tracker(settings.API_DAILY_BUDGET, settings.API_MONTHLY_BUDGET)
        if not budget.can_trade():
            print(f"[Budget] SKIP {market.question[:40]}... - {budget.exhaustion_reason}")
            pass_count += 1
            continue

        # Pre-flight budget check: estimate cost before spending
        # ~(agents * rounds * 2) calls per market at ~$0.001/call for Haiku
        est_calls = settings.AGENT_COUNT * settings.DEBATE_ROUNDS * 2 + 2  # +2 for judge
        est_cost = est_calls * 0.001  # rough estimate
        remaining = budget.daily_remaining
        if remaining < est_cost:
            print(f"[Budget] SKIP {market.question[:40]}... - est ${est_cost:.3f} > remaining ${remaining:.3f}")
            pass_count += 1
            continue

        # Build extra evidence for Round 3 (weather forecast + recent news)
        extra_evidence = ""
        if weather_info and weather_info.get("city"):
            extra_evidence += f"Weather data available for {weather_info['city']}. "
        relevant_news = [n for n in news_items if any(
            w.lower() in (n.title + " " + n.summary).lower()
            for w in market.question.split()[:3]
        )][:3]
        if relevant_news:
            extra_evidence += "Recent news: " + "; ".join(
                n.title[:80] for n in relevant_news
            )

        debate_result = await debate_engine.run_debate(
            market_id=market.id,
            market_question=market.question,
            seed_doc=seed_doc,
            yes_price=market.yes_price,
            extra_evidence=extra_evidence[:500] if extra_evidence else "",
        )

        # Broadcast debate rounds for visualization
        round_labels = ["Independent", "Evidence", "Consensus", "Rebuttal", "Final"]
        debate_viz = {
            "market_id": market.condition_id or market.id,
            "market": market.question[:60],
            "market_price": market.yes_price,
            "rounds": [
                [
                    {
                        "name": r.name,
                        "probability": r.probability,
                        "reasoning": r.reasoning[:80],
                        "round_type": r.round_type,
                        "rebuttal_target": r.rebuttal_target,
                    }
                    for r in round_agents
                ]
                for round_agents in debate_result.rounds
            ],
            "round_labels": round_labels[:len(debate_result.rounds)],
            "outliers": [
                {
                    "agent": o.agent_name,
                    "prob": o.probability,
                    "median": o.consensus_median,
                    "deviation": o.deviation,
                    "justification": o.justification[:120],
                }
                for o in debate_result.outliers
            ],
            "evidence_queries": debate_result.evidence_queries[:4],
        }
        current_state["last_debate"] = debate_viz
        # Store debate per market for hover lookups
        if "debate_history" not in current_state:
            current_state["debate_history"] = {}
        mid = market.condition_id or market.id
        current_state["debate_history"][mid] = debate_viz
        # Keep max 30 entries to limit memory
        if len(current_state["debate_history"]) > 30:
            oldest_key = next(iter(current_state["debate_history"]))
            del current_state["debate_history"][oldest_key]
        await broadcast("debate_update", debate_viz)

        # Determine market type for weighted consensus
        is_weather = hasattr(market, '_is_weather') and market._is_weather
        is_crypto = hasattr(market, '_is_crypto') and market._is_crypto
        market_type = "weather" if is_weather else "crypto" if is_crypto else "general"

        # Check debate quality: require at least 3 successful agents
        valid_agents = [r for r in debate_result.rounds[-1] if r.probability >= 0]
        if len(valid_agents) < 3:
            print(f"[Step 2] SKIP - Only {len(valid_agents)} agents succeeded (need 3+)")
            pass_count += 1
            continue

        # Get agent names and weights from tracker (only valid agents)
        agent_names = [r.name for r in valid_agents]
        agent_weights = None
        if tracker:
            agent_weights = tracker.get_weights(agent_names, market_type)
            # Record prediction for future accuracy tracking
            agent_estimates = {r.name: r.probability for r in valid_agents}
            tracker.record_prediction(
                market.id, market.question, market_type,
                agent_estimates, market.yes_price,
            )

        p_swarm, confidence = calculate_p_swarm(
            debate_result.final_probabilities,
            agent_names=agent_names,
            weights=agent_weights,
            outlier_count=len(debate_result.outliers),
        )

        # DATA-FIRST BLENDING: If we have a data model estimate, blend it with debate
        if data_model_prob is not None:
            p_debate = p_swarm
            p_data = data_model_prob / 100.0
            # Weight: data_confidence determines how much we trust data vs debate
            # Higher data_confidence = more weight on data model
            blend_weight = data_confidence  # 0.0 = all debate, 1.0 = all data
            p_swarm = (blend_weight * p_data) + ((1 - blend_weight) * p_debate)
            # Confidence boost: having real data increases overall confidence
            confidence = min(1.0, confidence + data_confidence * 0.2)
            print(f"[Blend] Data: {p_data:.1%} (w={blend_weight:.1f}) + "
                  f"Debate: {p_debate:.1%} → Blended: {p_swarm:.1%}")

        # Log weights if applied
        weight_info = ""
        if agent_weights:
            top = sorted(agent_weights.items(), key=lambda x: -x[1])[:3]
            weight_info = f" | Weights: {', '.join(f'{n}:{w:.1f}x' for n,w in top)}"

        # Log outlier info
        outlier_info = ""
        if debate_result.outliers:
            outlier_info = f" | Outliers: {', '.join(o.agent_name for o in debate_result.outliers)}"

        # Data model info
        data_info = ""
        if data_model_prob is not None:
            data_info = f" | DataModel: {data_model_prob:.0f}%"

        q_safe = market.question[:50].encode('ascii', 'replace').decode('ascii')
        print(f"\n[Step 2] '{q_safe}' | "
              f"P_swarm: {p_swarm:.1%} | Market: {market.yes_price:.1%} | "
              f"Conf: {confidence:.1%} | Valid: {len(valid_agents)}/{len(debate_result.rounds[-1])}"
              f"{data_info}{weight_info}{outlier_info}")

        # Guard: reject truly indecisive consensus — but use EDGE, not absolute p_swarm
        # p_swarm=55% with market=80% has 25% edge — that's a great trade!
        # Only skip if both p_swarm AND market are near 50% (no directional signal)
        raw_edge = abs(p_swarm - market.yes_price)
        if 0.45 <= p_swarm <= 0.55 and raw_edge < 0.05:
            print(f"[Step 2] SKIP - p_swarm {p_swarm:.1%} indecisive, edge only {raw_edge:.1%}")
            logger.log_pass(
                market.id, market.question, "indecisive_consensus",
                p_swarm, market.yes_price, raw_edge,
            )
            pass_count += 1
            continue

        # STEP 3: Decision
        current_state["phase"] = "JUDGING"
        # Use edge threshold from config (DATA-DRIVEN gets lower threshold)
        if has_data_model:
            effective_threshold = 0.01  # 1% for data-backed markets
        else:
            effective_threshold = settings.EDGE_THRESHOLD  # .env default for opinion-only

        edge_result = detect_edge(
            p_swarm, market.yes_price, confidence, effective_threshold
        )

        if not edge_result.has_edge:
            print(f"[Step 3] PASS - Edge {edge_result.edge:.1%} < {effective_threshold:.1%}")
            logger.log_pass(
                market.id, market.question, "edge_below_threshold",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            _sig = {"signal": "HOLD", "market": market.question[:60], "confidence": confidence * 100, "reasoning": f"Edge {edge_result.edge:.1%} below threshold"}
            current_state["last_signal"] = _sig
            await broadcast("signal_update", _sig)
            continue

        # Opinion-only edge sanity check: if edge > 25% without data model,
        # our agents are probably wrong — the market (thousands of participants) is more likely correct
        if not has_data_model and edge_result.edge > 0.25:
            print(f"[Step 3] PASS - Opinion edge {edge_result.edge:.1%} too large (>25%), likely bot error")
            logger.log_pass(
                market.id, market.question, "opinion_edge_too_large",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            continue

        # Edge detected - ask Claude for judgment
        await broadcast("status_update", {
            "phase": "JUDGING",
            "cycle": cycle_num,
            "market": market.question[:60],
        })

        judgment = await judge.evaluate(market.question, edge_result, seed_doc, has_data_model)
        print(f"[Step 3] Claude: {judgment.decision} | "
              f"Conf: {judgment.confidence:.0f}% | {judgment.reasoning[:80]}")

        # Respect Claude's judgment — PASS means don't trade
        if judgment.decision == "PASS":
            logger.log_pass(
                market.id, market.question,
                f"claude_pass: {judgment.reasoning[:100]}",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            _sig = {"signal": "HOLD", "market": market.question[:60], "confidence": judgment.confidence, "reasoning": judgment.reasoning[:100]}
            current_state["last_signal"] = _sig
            await broadcast("signal_update", _sig)
            print(f"[Step 3] PASS - Claude says no")
            continue

        # Also skip if Claude confidence is too low
        if judgment.confidence < 60:
            logger.log_pass(
                market.id, market.question,
                f"low_judge_confidence: {judgment.confidence:.0f}%",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            print(f"[Step 3] PASS - Claude confidence {judgment.confidence:.0f}% < 60%")
            continue

        # ── RISK GUARDS ──────────────────────────────────────
        # Guard 0: 한번 판 마켓은 영구 재진입 금지 (사고팔고 반복 원천 차단)
        if logger.is_on_cooldown(market.question, cooldown_hours=9999):
            logger.log_pass(
                market.id, market.question, "sold_permanently_blocked",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            print(f"[Step 3] SKIP - Previously sold: re-entry permanently blocked")
            continue

        # Guard 1: 같은 마켓 누적 베팅 허용 (방향 동일할 때만)
        # 기존 포지션과 같은 방향이면 추가 베팅 OK, 반대 방향이면 차단
        market_ids_to_check = {market.id, market.condition_id}
        market_tokens = set(market.clob_token_ids) if market.clob_token_ids else set()
        existing = [p for p in logger.open_positions
                    if p["status"] == "OPEN" and (
                        p["market_id"] in market_ids_to_check or
                        p.get("token_id", "") in market_tokens
                    )]
        if existing:
            # 같은 방향이면 누적 베팅 허용 (최대 3회)
            same_dir = [p for p in existing if p.get("direction") == edge_result.direction]
            diff_dir = [p for p in existing if p.get("direction") != edge_result.direction]
            if diff_dir:
                logger.log_pass(
                    market.id, market.question, "opposite_direction_blocked",
                    p_swarm, market.yes_price, edge_result.edge,
                )
                pass_count += 1
                print(f"[Step 3] SKIP - Existing position in opposite direction")
                continue
            if len(same_dir) >= 3:
                logger.log_pass(
                    market.id, market.question, "max_accumulation",
                    p_swarm, market.yes_price, edge_result.edge,
                )
                pass_count += 1
                print(f"[Step 3] SKIP - Already {len(same_dir)} positions on this market (max 3)")
                continue
            existing_total = sum(p.get("size_usd", 0) for p in same_dir)
            print(f"[Step 3] ACCUMULATE - Adding to existing {len(same_dir)} position(s) (${existing_total:.2f} invested)")

        # Guard 2: Block similar/correlated market questions
        # e.g., "Seoul temperature above 20C" and "Seoul temperature above 18C" are correlated
        existing_questions = [
            p.get("market_question", "").lower()
            for p in logger.open_positions if p["status"] == "OPEN"
        ]
        q_lower_full = market.question.lower()

        # 2a: Same 40-char prefix check (original)
        q_prefix = q_lower_full[:40]
        similar_count = sum(1 for eq in existing_questions if eq[:40] == q_prefix)
        if similar_count >= 2:
            pass_count += 1
            print(f"[Step 3] SKIP - {similar_count} similar questions already open")
            continue

        # 2b: Same city correlation guard (max 4 positions per city for weather markets)
        # 동일 도시라도 수익 가능성 높으면 허용 (2 → 4로 완화)
        if hasattr(market, '_is_weather') and market._is_weather:
            from collectors.weather import WeatherCollector as _WC
            this_city = (_WC.extract_weather_info(market.question) or {}).get("city", "")
            if this_city:
                city_count = 0
                for eq in existing_questions:
                    eq_info = _WC.extract_weather_info(eq) or {}
                    if eq_info.get("city", "").lower() == this_city.lower():
                        city_count += 1
                if city_count >= 4:
                    pass_count += 1
                    print(f"[Step 3] SKIP - Already {city_count} positions on {this_city} weather")
                    continue

        # Guard 3: Total exposure cap (dynamic — based on total portfolio value)
        # Portfolio = USDC balance + open position cost
        # This allows reinvestment as positions settle and USDC returns
        open_exposure = sum(
            p["size_usd"] for p in logger.open_positions if p["status"] == "OPEN"
        )
        portfolio_value = max(settings.BANKROLL, open_exposure + (real_balance if real_balance >= 0 else 0))
        max_exposure = portfolio_value * 0.85  # 85% of portfolio (15% cash reserve)
        if open_exposure >= max_exposure:
            logger.log_pass(
                market.id, market.question,
                f"exposure_cap: ${open_exposure:.0f}>=${max_exposure:.0f}",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            print(f"[Step 3] SKIP - Exposure ${open_exposure:.0f} >= cap ${max_exposure:.0f} (portfolio ${portfolio_value:.0f})")
            continue

        # Guard 4: Max open unique markets (scaled with portfolio)
        open_market_ids = set(
            p["market_id"] for p in logger.open_positions if p["status"] == "OPEN"
        )
        max_markets = max(15, int(portfolio_value / 5))  # ~1 market per $5, min 15
        if len(open_market_ids) >= max_markets:
            logger.log_pass(
                market.id, market.question, "max_open_markets",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            print(f"[Step 3] SKIP - Already have {len(open_market_ids)}/{max_markets} open markets")
            continue
        # ── END RISK GUARDS ─────────────────────────────────

        # Calculate position size (confidence-scaled + data-quality boost)
        position_size = calculate_position_size(
            p_swarm, market.yes_price, edge_result.direction,
            confidence=confidence,
            kelly_fraction=settings.KELLY_FRACTION,
            data_confidence=data_confidence if has_data_model else 0.0,
        )

        # Polymarket minimum order is $1 — enforce floor
        MIN_ORDER_USD = 1.0
        if position_size < MIN_ORDER_USD:
            position_size = MIN_ORDER_USD

        if position_size <= 0:
            logger.log_pass(
                market.id, market.question, "kelly_zero",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            continue

        # Cap position to remaining exposure room AND available USDC
        remaining_room = max_exposure - open_exposure
        if real_balance >= 0:
            remaining_room = min(remaining_room, real_balance)
        if position_size > remaining_room:
            position_size = round(remaining_room, 2)
            if position_size < MIN_ORDER_USD:
                pass_count += 1
                print(f"[Step 3] SKIP - No exposure room left")
                continue

        # STEP 4: Execute
        current_state["phase"] = "EXECUTING"

        # Guard: skip live trades if real USDC balance too low
        if settings.is_live_trading and 0 <= real_balance < position_size:
            print(f"[Step 4] SKIP TRADE - USDC ${real_balance:.2f} < order ${position_size:.2f}")
            logger.log_pass(
                market.id, market.question, "insufficient_usdc",
                p_swarm, market.yes_price, edge_result.edge,
            )
            pass_count += 1
            continue

        _sig = {"signal": edge_result.direction, "market": market.question[:60], "confidence": judgment.confidence, "reasoning": judgment.reasoning[:100], "position_size": position_size}
        current_state["last_signal"] = _sig
        await broadcast("signal_update", _sig)

        order_result = await trader.place_order(
            market, edge_result.direction, position_size
        )

        trade_record = {
            "market_id": market.condition_id or market.id,
            "market_question": market.question,
            "token_id": order_result.get("token_id", ""),
            "direction": edge_result.direction,
            "p_swarm": round(p_swarm, 4),
            "market_price": round(market.yes_price, 4),
            "edge": round(edge_result.edge, 4),
            "confidence": round(confidence, 4),
            "claude_confidence": judgment.confidence,
            "claude_decision": judgment.decision,
            "claude_reasoning": judgment.reasoning[:200],
            "position_size_usd": position_size,
            "kelly_fraction": settings.KELLY_FRACTION,
            "status": order_result.get("status", "UNKNOWN"),
            "pnl": None,
            "resolve_type": _rtype,
            "resolve_date": _rdate,
        }
        logger.log_trade(trade_record)
        trade_count += 1

        # Decrement running balance after successful trade to prevent overspend in same cycle
        if order_result.get("status") == "FILLED" and real_balance >= 0:
            real_balance -= position_size
            print(f"[Balance] Remaining USDC (estimated): ${real_balance:.2f}")

        await broadcast("trade_update", trade_record)

    # Cycle summary
    current_state["phase"] = "SLEEPING"
    current_state["last_cycle"] = cycle_start.isoformat()

    stats = logger.get_stats()
    logger.increment_cycle()
    logger.snapshot_pnl(stats)
    await broadcast("pnl_update", stats)
    await broadcast("status_update", {
        "phase": "SLEEPING",
        "cycle": cycle_num,
        "next_cycle_in": settings.CYCLE_INTERVAL,
    })

    bal = stats.get("virtual_balance", settings.BANKROLL)
    roi = stats.get("roi_pct", 0)
    # API Budget summary
    budget = get_budget_tracker(settings.API_DAILY_BUDGET, settings.API_MONTHLY_BUDGET)
    budget.force_save()
    b_stats = budget.get_stats()

    print(f"\n[Summary] Trades: {trade_count} | Passes: {pass_count} | "
          f"PNL: ${stats['total_pnl']:.2f} | "
          f"Balance: ${bal:.2f} | ROI: {roi:+.1f}%")
    print(f"[Budget] Today: ${b_stats['daily_cost']:.4f}/${b_stats['daily_budget']:.2f} "
          f"({b_stats['daily_pct']:.1f}%) | "
          f"Month: ${b_stats['monthly_cost']:.4f}/${b_stats['monthly_budget']:.2f} | "
          f"Calls: {b_stats['api_calls_today']}"
          f"{' | WARNING EXHAUSTED: ' + b_stats['exhaustion_reason'] if b_stats['budget_exhausted'] else ''}")


async def main():
    print(r"""
  __  __ _           _____ _     _
 |  \/  (_)_ __ ___ |  ___(_)___| |__
 | |\/| | | '__/ _ \| |_  | / __| '_ \
 | |  | | | | | (_) |  _| | \__ \ | | |
 |_|  |_|_|_|  \___/|_|   |_|___/_| |_|
    x Claude x Polymarket Trading Agent
    """)
    mode_str = "SIMULATION (DRY_RUN)" if settings.DRY_RUN else "LIVE TRADING"
    print(f"Mode: {mode_str}")
    print(f"Bankroll: ${settings.BANKROLL}")
    print(f"Cycle interval: {settings.CYCLE_INTERVAL}s")
    print(f"Edge threshold: {settings.EDGE_THRESHOLD:.0%}")
    print(f"Kelly fraction: {settings.KELLY_FRACTION}")
    print(f"Max position: ${settings.MAX_POSITION_USD}")
    print(f"API budget: ${settings.API_DAILY_BUDGET:.2f}/day, ${settings.API_MONTHLY_BUDGET:.2f}/month")
    print(f"Dashboard: http://localhost:{settings.DASHBOARD_PORT}")
    print()

    # Initialize components
    gamma = GammaClient()
    news = NewsCollector()
    weather = WeatherCollector()
    crypto_data = CryptoDataCollector()
    debate_engine = DebateEngine()
    judge = ClaudeJudge()
    trader = PolyTrader()
    logger = TradeLogger(initial_bankroll=settings.BANKROLL)
    tracker = AgentTracker()
    exit_manager = ExitManager()

    # Show restored state
    if logger._session_count > 1:
        stats = logger.get_stats()
        print(f"=== RESTORED FROM PREVIOUS SESSION ===")
        print(f"Session: #{logger._session_count}")
        print(f"Previous cycles: {logger._total_cycles}")
        print(f"Open positions: {stats['open_positions']}")
        print(f"Resolved: {stats['resolved_positions']} "
              f"(W:{stats['wins']} L:{stats['losses']})")
        print(f"Realized PNL: ${stats['realized_pnl']:+.2f}")
        print(f"Unrealized PNL: ${stats['unrealized_pnl']:+.2f}")
        print(f"Virtual Balance: ${stats['virtual_balance']:.2f}")
        print(f"ROI: {stats['roi_pct']:+.1f}%")
        print(f"======================================")
        print()

    # ── STARTUP RECONCILIATION ─────────────────────────
    # Sync local state with actual Polymarket positions
    logger.cleanup_failed_positions()
    if settings.is_live_trading:
        print("[Startup] Reconciling with Polymarket...")
        try:
            exchange_trades = await trader.get_recent_trades(since_hours=720)  # 30 days
            logger.reconcile_with_exchange(exchange_trades)
        except Exception as e:
            print(f"[Startup] Reconciliation failed (non-fatal): {e}")

    # Enrich synced positions that lack proper market data
    synced_pos = [
        p for p in logger.open_positions
        if p["status"] == "OPEN" and (
            p.get("market_question", "").startswith("[Synced") or
            p.get("market_question", "").startswith("[Imported")
        )
    ]
    if synced_pos:
        print(f"[Startup] Enriching {len(synced_pos)} synced positions with market data...")
        try:
            token_ids = [p["token_id"] for p in synced_pos if p.get("token_id")]
            token_markets = await gamma.fetch_markets_by_token_ids(token_ids)
            enriched = 0
            for pos in synced_pos:
                tid = pos.get("token_id", "")
                if tid in token_markets:
                    m = token_markets[tid]
                    pos["market_question"] = m.question
                    pos["market_id"] = m.condition_id or pos["market_id"]
                    pos["current_price"] = m.yes_price
                    # Recalculate unrealized PNL with real price
                    if pos["direction"] == "BUY_YES":
                        pos["unrealized_pnl"] = round(
                            pos["shares"] * m.yes_price - pos["size_usd"], 2
                        )
                    else:
                        no_price = 1.0 - m.yes_price
                        pos["unrealized_pnl"] = round(
                            pos["shares"] * no_price - pos["size_usd"], 2
                        )
                    enriched += 1
            if enriched > 0:
                logger._save_positions()
            print(f"[Startup] Enriched {enriched}/{len(synced_pos)} positions")
        except Exception as e:
            print(f"[Startup] Enrichment failed (non-fatal): {e}")

    # Update all open positions with latest market data (token_id based — reliable)
    open_startup_tokens = list(set(
        p.get("token_id", "") for p in logger.open_positions
        if p["status"] == "OPEN" and p.get("token_id")
    ))
    if open_startup_tokens:
        print(f"[Startup] Updating {len(open_startup_tokens)} open positions via token IDs...")
        try:
            token_data = await gamma.fetch_markets_by_token_ids(open_startup_tokens)
            updated = logger.update_positions_by_token(token_data)
            stats = logger.get_stats()
            print(f"[Startup] Updated {updated} positions (token lookup: {len(token_data)}/{len(open_startup_tokens)} found) | "
                  f"Balance: ${stats['virtual_balance']:.2f} | "
                  f"PNL: ${stats['total_pnl']:+.2f}")
        except Exception as e:
            print(f"[Startup] Position update failed: {e}")
    else:
        # Fallback for positions without token_id
        open_ids = list(set(
            p["market_id"] for p in logger.open_positions if p["status"] == "OPEN"
        ))
        if open_ids:
            print(f"[Startup] Updating {len(open_ids)} positions (fallback conditionId)...")
            try:
                market_data = await gamma.fetch_markets_by_ids(open_ids)
                updated = logger.update_positions(market_data)
                stats = logger.get_stats()
                print(f"[Startup] Updated {updated} positions | "
                      f"Balance: ${stats['virtual_balance']:.2f} | "
                      f"PNL: ${stats['total_pnl']:+.2f}")
            except Exception as e:
                print(f"[Startup] Position update failed: {e}")
    print()

    # Start dashboard server
    dashboard_ok = False
    try:
        from dashboard.server import create_app, start_server
        app = create_app(logger, state=current_state, tracker=tracker)
        await start_server(app, settings.DASHBOARD_HOST, settings.DASHBOARD_PORT)
        dashboard_ok = True
    except SystemExit:
        print("[Dashboard] Port in use - continuing without dashboard")
    except Exception as e:
        print(f"[Dashboard] Failed to start: {e}")

    if not dashboard_ok:
        print("[Dashboard] Pipeline continues without dashboard")

    # Graceful shutdown
    shutdown = asyncio.Event()

    def handle_signal(*_):
        print("\n[Shutdown] Gracefully stopping...")
        shutdown.set()

    if sys.platform != "win32":
        loop = asyncio.get_event_loop()
        loop.add_signal_handler(signal.SIGINT, handle_signal)
        loop.add_signal_handler(signal.SIGTERM, handle_signal)

    # Main loop
    try:
        while not shutdown.is_set():
            try:
                await run_cycle(gamma, news, weather, crypto_data, debate_engine, judge, trader, logger, tracker, exit_manager)
            except SystemExit:
                print("[Safety] Caught SystemExit in cycle, continuing...")
            except Exception as e:
                print(f"\n[Error] Cycle failed: {e}")
                import traceback
                traceback.print_exc()

            # Wait for next cycle or shutdown
            try:
                await asyncio.wait_for(shutdown.wait(), timeout=settings.CYCLE_INTERVAL)
                break
            except asyncio.TimeoutError:
                continue
            except SystemExit:
                print("[Safety] Caught SystemExit during sleep, continuing...")
                continue
    except KeyboardInterrupt:
        print("\n[Shutdown] Interrupted")
    except SystemExit:
        print("[Safety] Caught SystemExit at main loop level")
    finally:
        try:
            await gamma.close()
            await weather.close()
            await crypto_data.close()
        except Exception:
            pass
        print("[Shutdown] Complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except SystemExit as e:
        print(f"[Main] Caught SystemExit({e.code}), restarting loop...")
        # Uvicorn may call sys.exit; prevent it from killing the pipeline
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[Main] Interrupted")
