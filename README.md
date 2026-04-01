# MiroFish - AI Multi-Agent Prediction Market Trading System

MiroFish is an autonomous trading agent for [Polymarket](https://polymarket.com) that uses **multi-agent debate** powered by Claude to identify mispriced prediction markets and execute trades.

Instead of relying on a single model's opinion, MiroFish runs a structured debate between specialized AI agents, each grounded in **real data** (weather forecasts, crypto prices, sports stats, news). The debate converges on a consensus probability, and trades are placed only when the consensus diverges significantly from market prices.

## Architecture Overview

```
                    ┌─────────────────────────────────────┐
                    │          DATA COLLECTORS             │
                    │  Weather · Crypto · Sports · News    │
                    └──────────────┬──────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │        POLYMARKET (Gamma API)        │
                    │    Active markets + price data       │
                    └──────────────┬──────────────────────┘
                                   │
         ┌─────────────────────────▼──────────────────────────┐
         │              MIROFISH DEBATE ENGINE                 │
         │                                                     │
         │  Round 1: Independent    → Initial estimates        │
         │  Round 2: Evidence       → Challenge with data      │
         │  Round 3: Consensus      → Revise after discussion  │
         │  Round 4: Rebuttal       → Outliers defend views    │
         │  Round 5: Final          → Lock in + outlier report │
         │                                                     │
         │  Agents: DataAnalyst · CalibrationExpert ·          │
         │          RiskAssessor · EdgeHunter · Contrarian      │
         └─────────────────────────┬──────────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │     CONSENSUS + EDGE DETECTION       │
                    │  Weighted median · Data blending ·   │
                    │  Confidence-adjusted threshold        │
                    └──────────────┬──────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │         CLAUDE JUDGE (Final Gate)     │
                    │   Trade quality filter · TRADE/PASS   │
                    └──────────────┬──────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │    KELLY CRITERION POSITION SIZING    │
                    │  f* = (bp - q) / b × confidence      │
                    └──────────────┬──────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │      POLYMARKET CLOB EXECUTION        │
                    │   Market orders · Exit management     │
                    └─────────────────────────────────────┘
```

## Core Pipeline (Per Cycle)

Each cycle runs 5 steps:

| Step | Phase | Description |
|------|-------|-------------|
| 0 | **Position Management** | Update prices, resolve settled markets, evaluate exit signals |
| 1 | **Data Collection** | Fetch markets from Polymarket, collect real-world data per market |
| 2 | **Multi-Agent Debate** | 5 agents debate over 3 rounds, producing probability estimates |
| 3 | **Edge Detection** | Calculate consensus, blend with data models, detect mispricing |
| 4 | **Execution** | Size position via Kelly, final Claude Judge gate, place order |

## Key Algorithms

### Multi-Agent Debate

5 specialized agents with distinct analytical biases interpret **real data** rather than generating opinions from nothing:

| Agent | Role |
|-------|------|
| **DataAnalyst** | Anchors estimates strictly to provided data |
| **CalibrationExpert** | Prevents overconfidence, enforces uncertainty |
| **RiskAssessor** | Identifies misleading data, resolution traps |
| **EdgeHunter** | Finds market mispricing, trusts data over narrative |
| **Contrarian** | Challenges consensus, catches blind spots |

Agents receive seed documents containing real data (weather forecasts, price charts, news) and must justify their probability estimates with evidence.

### Data-Driven Probability Blending

When real data models exist (weather forecasts, crypto prices), the system blends data probability with debate probability:

```
p_final = (data_confidence × p_data) + ((1 - data_confidence) × p_debate)
```

Data confidence varies by domain: weather (0.8) > crypto (0.5) > general (debate only).

### Consensus Mechanism

```
p_swarm    = weighted_median(agent_probabilities)
confidence = 1 - (std_dev / 50) - outlier_penalty
```

Agent weights are updated over time based on historical accuracy per market type via `AgentTracker`.

### Edge Detection with Confidence Adjustment

```
edge = |p_swarm - market_price|
adjusted_threshold = base_threshold / max(0.3, confidence)
```

Low confidence requires a proportionally larger edge to trigger a trade. Markets with extreme prices (<5% or >95%) are rejected.

### Kelly Criterion Position Sizing

```
b = (1 / price) - 1          # decimal odds
f* = (b × p - q) / b         # optimal fraction
position = bankroll × f* × kelly_fraction × confidence_scale
```

Confidence scaling ensures aggressive sizing when the debate reaches strong consensus, conservative when uncertain. Data-backed markets receive 2x Kelly fraction.

### Exit Management

| Priority | Condition | Threshold |
|----------|-----------|-----------|
| 1 | Profit Target | ROI >= 50% |
| 2 | Edge Reversal | Market moved 3%+ against thesis |
| 3 | Stop Loss | ROI <= -60% |
| 4 | Stale Position | 7+ days, |ROI| < 15% |

## Project Structure

```
mirofish_polymarket/
├── main.py                  # Pipeline orchestration
├── config.py                # Configuration & settings
├── mirofish/
│   ├── debate.py            # Multi-agent debate engine
│   ├── personas.py          # Agent persona definitions
│   ├── consensus.py         # Weighted median consensus
│   └── tracker.py           # Agent accuracy tracking
├── decision/
│   ├── edge.py              # Edge detection logic
│   ├── kelly.py             # Kelly Criterion position sizing
│   └── claude_judge.py      # Final trade quality filter
├── execution/
│   ├── trader.py            # Polymarket CLOB execution
│   ├── exit_manager.py      # Exit signal evaluation
│   ├── logger.py            # Trade logging & PNL tracking
│   └── api_budget.py        # API cost tracking
├── collectors/
│   ├── gamma.py             # Polymarket market data
│   ├── weather.py           # OpenWeather API
│   ├── crypto_data.py       # Coingecko API
│   ├── sports.py            # Sports data
│   └── news.py              # RSS feed collector
├── dashboard/
│   ├── server.py            # FastAPI + WebSocket server
│   ├── api.py               # REST API endpoints
│   └── static/              # Real-time dashboard UI
├── .env.example             # Configuration template
├── requirements.txt         # Python dependencies
└── start.bat                # Windows launcher
```

## Setup

### 1. Clone & Install

```bash
git clone https://github.com/CoinJaws/mirofish_polymarket.git
cd mirofish_polymarket
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
# Required
ANTHROPIC_API_KEY=sk-ant-api03-your-key-here

# Polymarket (leave empty for DRY_RUN simulation)
POLY_PRIVATE_KEY=
POLY_FUNDER_ADDRESS=

# Start in simulation mode
DRY_RUN=true
```

### 3. Run

```bash
python main.py
```

Dashboard: `http://localhost:8080`

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `CYCLE_INTERVAL` | 300 | Seconds between cycles |
| `EDGE_THRESHOLD` | 0.10 | Minimum edge to trigger trade (10%) |
| `MAX_MARKETS` | 10 | Markets to analyze per cycle |
| `AGENT_COUNT` | 5 | Number of debate agents |
| `DEBATE_ROUNDS` | 2 | Rounds of debate per market |
| `KELLY_FRACTION` | 0.25 | Fraction of Kelly optimal to bet |
| `MAX_POSITION_USD` | 50 | Maximum single position size |
| `BANKROLL` | 500 | Virtual bankroll for sizing |
| `DRY_RUN` | true | Simulation mode (no real trades) |
| `API_DAILY_BUDGET` | 5.00 | Max daily API spend |

## Risk Management

- **API Budget Tracking**: Daily and monthly cost limits prevent runaway API spending
- **Kelly Fraction**: Only bets a fraction of the mathematically optimal size
- **Confidence Scaling**: Lower debate confidence = smaller position
- **Exposure Cap**: Max 60% of bankroll in open positions
- **Market Diversification**: Max 15 unique open markets
- **USDC Guard**: Skips trades when wallet balance is insufficient
- **Claude Judge**: Final human-like review blocks low-quality trades

## Dashboard

Real-time monitoring via WebSocket:

- Live debate visualization (agent probability convergence graph)
- Virtual portfolio tracking (PNL, ROI, win rate)
- Trade history and active positions
- API budget consumption
- Agent accuracy leaderboard
- Debate simulator for testing

## License

MIT
