from pydantic_settings import BaseSettings
from typing import List
from dotenv import dotenv_values
import os

# Use __file__ but fall back to cwd for Korean path encoding on Windows
try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    # Verify the path works by checking .env existence
    if not os.path.exists(os.path.join(BASE_DIR, ".env")) and os.path.exists(os.path.join(os.getcwd(), ".env")):
        BASE_DIR = os.getcwd()
except Exception:
    BASE_DIR = os.getcwd()
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

# Manually load .env to handle Korean path encoding issues on Windows
_env_path = os.path.join(BASE_DIR, ".env")
_env_values = dotenv_values(_env_path) if os.path.exists(_env_path) else {}
for k, v in _env_values.items():
    if v is not None and v != "":
        os.environ[k] = v


class Settings(BaseSettings):
    # Claude API
    ANTHROPIC_API_KEY: str = ""

    # Polymarket
    POLY_PRIVATE_KEY: str = ""
    POLY_CHAIN_ID: int = 137
    POLY_FUNDER_ADDRESS: str = ""
    POLY_SIGNATURE_TYPE: int = 2  # 0=EOA, 1=GnosisSafe, 2=PolyProxy (email/social login)

    # Pipeline
    CYCLE_INTERVAL: int = 300
    EDGE_THRESHOLD: float = 0.12
    MAX_MARKETS: int = 6  # 8 agents × 5 rounds × 6 markets = 240 API calls/cycle
    DRY_RUN: bool = True

    # MiroFish
    AGENT_COUNT: int = 8
    DEBATE_ROUNDS: int = 5
    HAIKU_MODEL: str = "claude-haiku-4-5-20251001"
    SONNET_MODEL: str = "claude-haiku-4-5-20251001"

    # API Budget
    API_DAILY_BUDGET: float = 5.0
    API_MONTHLY_BUDGET: float = 50.0

    # Kelly
    KELLY_FRACTION: float = 0.05
    MAX_POSITION_USD: float = 8.0
    BANKROLL: float = 500.0

    # Exit Management
    EXIT_PROFIT_TARGET: float = 0.50       # 50% 수익 시 익절
    EXIT_STOP_LOSS: float = -0.60          # 60% 손실 시 손절
    EXIT_EDGE_FLIP_THRESHOLD: float = 0.03 # 에지 3% 이상 반전 시 퇴출
    EXIT_STALE_HOURS: int = 168            # 7일 이상 정체 포지션 정리
    EXIT_MIN_HOLD_CYCLES: int = 2          # 최소 2사이클 보유 후 퇴출 가능
    EXIT_MIN_SELL_PROCEEDS: float = 0.50   # 매도 수익 $0.50 이하면 보유

    # Dashboard
    DASHBOARD_PORT: int = 8080
    DASHBOARD_HOST: str = "127.0.0.1"
    DASHBOARD_TOKEN: str = ""

    # RSS
    RSS_FEEDS: str = "https://feeds.bbci.co.uk/news/rss.xml,https://rss.nytimes.com/services/xml/rss/nyt/World.xml"

    @property
    def rss_feed_list(self) -> List[str]:
        return [f.strip() for f in self.RSS_FEEDS.split(",") if f.strip()]

    @property
    def is_live_trading(self) -> bool:
        return not self.DRY_RUN and bool(self.POLY_PRIVATE_KEY)


settings = Settings()
