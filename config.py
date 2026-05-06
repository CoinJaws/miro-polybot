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
    POLY_API_KEY: str = ""
    POLY_API_SECRET: str = ""
    POLY_PASSPHRASE: str = ""

    # Pipeline
    CYCLE_INTERVAL: int = 300
    EDGE_THRESHOLD: float = 0.15  # 12% → 15%: opinion-only 마켓은 더 확실한 edge만 진입
    MAX_MARKETS: int = 10  # 6 → 10: 더 많은 기회 탐색
    DRY_RUN: bool = True
    EXCLUDE_CRYPTO: bool = True  # 코인 마켓 제외 (예측 불가능 → 손실 원인)

    # MiroFish
    AGENT_COUNT: int = 8
    DEBATE_ROUNDS: int = 5
    HAIKU_MODEL: str = "claude-haiku-4-5-20251001"
    SONNET_MODEL: str = "claude-sonnet-4-20250514"

    # API Budget
    API_DAILY_BUDGET: float = 5.0
    API_MONTHLY_BUDGET: float = 50.0

    # Kelly
    KELLY_FRACTION: float = 0.05
    MAX_POSITION_USD: float = 8.0
    BANKROLL: float = 500.0

    # Exit Management
    EXIT_PROFIT_TARGET: float = 0.30       # 50% → 30%: 빠른 익절로 수익 확보
    EXIT_STOP_LOSS: float = -0.30          # -60% → -30%: 손실 빠르게 차단
    EXIT_EDGE_FLIP_THRESHOLD: float = 0.05 # 3% → 5%: 노이즈 필터링
    EXIT_STALE_HOURS: int = 72             # 7일 → 3일: 자본 회전 속도 향상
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
