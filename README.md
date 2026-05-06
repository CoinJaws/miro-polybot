<div align="center">

# 🐟 MiroFish

### AI Multi-Agent Prediction Market Trading System

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Claude API](https://img.shields.io/badge/AI-Claude%20API-blueviolet)](https://www.anthropic.com/)
[![Polymarket](https://img.shields.io/badge/market-Polymarket-green)](https://polymarket.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**5 AI agents debate with real data. Only trade when they agree the market is wrong.**

[Quick Start](#-quick-start) · [How It Works](#-how-it-works) · [Architecture](#-architecture) · [Dashboard](#-real-time-dashboard) · [Configuration](#-configuration)

</div>

---

## 🎯 What is MiroFish?

MiroFish is an autonomous trading bot for [Polymarket](https://polymarket.com) that replaces single-model prediction with **multi-agent debate**.

Instead of asking one AI "what's the probability?", MiroFish runs a structured debate between 5 specialized agents — each grounded in **real data** (weather forecasts, crypto prices, sports stats, news). Trades only execute when consensus diverges significantly from market prices.

### Why Multi-Agent Debate?

| Single AI Model | MiroFish (5 Agents) |
|---|---|
| One perspective, one bias | 5 specialized viewpoints |
| Hallucination risk | Data-anchored reasoning |
| Overconfident estimates | Calibrated via Contrarian agent |
| No self-correction | 5-round iterative refinement |
| Black-box decision | Transparent debate transcript |

## ⚡ Quick Start

```bash
# Clone
git clone https://github.com/CoinJaws/miro-polybot.git
cd miro-polybot

# Install
pip install -r requirements.txt

# Configure (simulation mode by default)
cp .env.example .env
# Edit .env → add your ANTHROPIC_API_KEY

# Run
python main.py
```

Dashboard opens at `http://localhost:8080`

> **Simulation mode** is enabled by default (`DRY_RUN=true`). No real money is used until you explicitly configure Polymarket credentials.

## 🧠 How It Works

### The Pipeline (Every 5 Minutes)

```
📊 Collect Data ──→ 🤖 AI Debate ──→ 📐 Detect Edge ──→ ⚖️ Judge ──→ 💰 Trade
   Weather             5 agents        Consensus vs         Claude       Kelly
   Crypto              5 rounds        Market price         gate         sizing
   Sports              Real data       > 15% gap?           PASS/GO      CLOB
   News                anchored
```

### Step-by-Step

| # | Phase | What Happens |
|---|-------|-------------|
| 0 | **Position Mgmt** | Update prices, settle resolved markets, evaluate exits |
| 1 | **Data Collection** | Fetch Polymarket markets + real-world data (weather, crypto, sports, news) |
| 2 | **Multi-Agent Debate** | 5 agents × 5 rounds of structured debate with real data |
| 3 | **Edge Detection** | Blend data models with debate consensus, find mispricing |
| 4 | **Execution** | Kelly sizing → Claude Judge final gate → CLOB order |

### The 5 Agents

| Agent | Specialty | Role in Debate |
|-------|-----------|---------------|
| 🔍 **DataAnalyst** | Data interpretation | Anchors estimates strictly to provided data |
| 📏 **CalibrationExpert** | Probability calibration | Prevents overconfidence, enforces uncertainty |
| ⚠️ **RiskAssessor** | Risk analysis | Identifies misleading data, resolution traps |
| 🎯 **EdgeHunter** | Edge detection | Finds market mispricing, trusts data over narrative |
| 🔄 **Contrarian** | Devil's advocate | Challenges consensus, catches blind spots |

### Data-Driven Probability Blending

```
p_final = (data_confidence × p_data) + ((1 - data_confidence) × p_debate)
```

| Data Source | Confidence | Example |
|------------|-----------|---------|
| OpenWeather API | 0.8 | "Will Seoul hit 22°C tomorrow?" |
| Coingecko API | 0.5 | "Will BTC reach $70K?" |
| Sports API | 0.3~0.7 | "Will Lakers win tonight?" |
| RSS News | 0 (debate only) | "Will Congress pass the bill?" |

### Kelly Criterion Position Sizing

```
position = bankroll × f* × kelly_fraction × confidence

where f* = (b × p - q) / b    (Kelly optimal fraction)
      b  = (1 / price) - 1    (decimal odds)
```

**Example:** Market at $0.40, agents estimate 65% → Kelly says bet 41.7% of bankroll. MiroFish uses only **8% of Kelly** = $4.34 on a $200 bankroll. Conservative by design.

### Risk Guards

- 📊 **Kelly Fraction**: Only 5-8% of mathematically optimal bet size
- 🛡️ **Exposure Cap**: Max 60% of bankroll in open positions
- 📈 **Profit Target**: Auto-sell at +30% ROI
- 📉 **Stop Loss**: Auto-exit at -30% ROI
- ⏰ **Stale Exit**: Close positions idle >3 days
- 🧑‍⚖️ **Claude Judge**: Final AI review blocks low-quality trades
- 💰 **API Budget**: Daily/monthly cost limits prevent runaway spending

## 🏗️ Architecture

```
miro-polybot/
├── main.py                  # Pipeline orchestration
├── config.py                # All settings (env-based)
├── mirofish/
│   ├── debate.py            # Multi-agent debate engine
│   ├── personas.py          # Agent persona definitions
│   ├── consensus.py         # Weighted median consensus
│   └── tracker.py           # Agent accuracy tracking
├── decision/
│   ├── edge.py              # Edge detection logic
│   ├── kelly.py             # Kelly Criterion sizing
│   └── claude_judge.py      # Final trade quality gate
├── execution/
│   ├── trader.py            # Polymarket CLOB execution
│   ├── exit_manager.py      # Exit signal evaluation
│   ├── logger.py            # Trade logging & PNL tracking
│   └── api_budget.py        # API cost tracking
├── collectors/
│   ├── gamma.py             # Polymarket market data
│   ├── weather.py           # OpenWeather API
│   ├── crypto_data.py       # Coingecko API
│   ├── sports.py            # Sports stats
│   └── news.py              # RSS feed collector
├── dashboard/
│   ├── server.py            # FastAPI + WebSocket
│   └── static/              # Real-time dashboard UI
└── scripts/
    └── resync_from_exchange.py  # Position reconciliation tool
```

## 📺 Real-time Dashboard

Built-in web dashboard via FastAPI + WebSocket:

- 📈 **Live Debate Visualization** — Watch agent probabilities converge in real-time
- 💼 **Portfolio Tracking** — PNL, ROI, win rate, open positions
- 📋 **Trade History** — Full audit trail with debate transcripts
- 🏆 **Agent Leaderboard** — Track which agents are most accurate
- 💸 **API Budget Monitor** — Real-time cost tracking
- 🧪 **Debate Simulator** — Test scenarios without real trades

## ⚙️ Configuration

All settings via environment variables (`.env` file):

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | **Required.** Claude API key |
| `DRY_RUN` | `true` | Simulation mode (no real trades) |
| `CYCLE_INTERVAL` | 300 | Seconds between trading cycles |
| `EDGE_THRESHOLD` | 0.15 | Min edge to trigger trade (15%) |
| `MAX_MARKETS` | 10 | Markets to analyze per cycle |
| `AGENT_COUNT` | 8 | Number of debate agents |
| `DEBATE_ROUNDS` | 5 | Debate rounds per market |
| `KELLY_FRACTION` | 0.05 | Fraction of Kelly optimal (conservative) |
| `BANKROLL` | 500 | Bankroll for position sizing |
| `API_DAILY_BUDGET` | 5.00 | Max daily API spend ($) |
| `EXCLUDE_CRYPTO` | `true` | Skip crypto markets |

<details>
<summary>🔧 Advanced: Polymarket Live Trading</summary>

```env
DRY_RUN=false
POLY_PRIVATE_KEY=your-wallet-private-key
POLY_FUNDER_ADDRESS=your-polygon-address
POLY_API_KEY=your-clob-api-key
POLY_API_SECRET=your-clob-api-secret
POLY_PASSPHRASE=your-clob-passphrase
```

⚠️ **Use at your own risk.** Start with a small bankroll and monitor closely.

</details>

## 🛠️ Tech Stack

| Component | Technology |
|-----------|-----------|
| AI Engine | Claude API (Haiku + Sonnet) |
| Trading | Polymarket CLOB (py-clob-client) |
| Data | OpenWeather, Coingecko, ESPN, RSS |
| Backend | FastAPI + WebSocket + uvicorn |
| Frontend | Real-time Canvas dashboard |
| Blockchain | Polygon (MATIC) / USDC |
| Risk | Kelly Criterion + API Budget Tracker |

## 📄 License

[MIT](LICENSE) — free for personal and commercial use.

---

<div align="center">

**If you find this project interesting, please consider giving it a ⭐**

Built with [Claude API](https://www.anthropic.com/) · Trading on [Polymarket](https://polymarket.com)

</div>
