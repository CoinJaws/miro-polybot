"""
폴리마켓 실제 거래 데이터 기반으로 positions.jsonl + agent_state.json 완전 재구축.
시스템이 만들어낸 허수 PNL, 잘못된 shares/size_usd를 전부 교정.
"""
import asyncio
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()

from execution.trader import PolyTrader

DATA_DIR = "data"

async def main():
    trader = PolyTrader()

    # 1. Fetch real USDC balance
    usdc_balance = await trader.get_balance_usdc()
    print(f"[Resync] USDC balance: ${usdc_balance:.2f}")

    # 2. Fetch ALL trades (30 days)
    trades = await trader.get_recent_trades(since_hours=720)
    print(f"[Resync] Fetched {len(trades)} trades from exchange")

    if not trades:
        print("[Resync] No trades found. Aborting.")
        return

    # 3. Group by asset_id
    by_asset = defaultdict(list)
    for t in trades:
        aid = t.get("asset_id") or t.get("token_id", "")
        if aid:
            by_asset[aid].append(t)

    # 4. Build positions from exchange truth
    new_positions = []
    total_bought = 0
    total_sold = 0

    for tid, tlist in by_asset.items():
        buys = [t for t in tlist if t.get("side") == "BUY"]
        sells = [t for t in tlist if t.get("side") == "SELL"]

        buy_shares = sum(float(t.get("size", 0)) for t in buys)
        sell_shares = sum(float(t.get("size", 0)) for t in sells)
        buy_usd = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in buys)
        sell_usd = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in sells)

        total_bought += buy_usd
        total_sold += sell_usd

        net_shares = round(buy_shares - sell_shares, 4)
        net_usd = round(buy_usd - sell_usd, 2)
        avg_price = buy_usd / buy_shares if buy_shares > 0 else 0.5

        # Determine direction
        outcome = buys[0].get("outcome", "") if buys else tlist[0].get("outcome", "")
        if outcome.lower() in ("no", "under"):
            direction = "BUY_NO"
        elif outcome.lower() in ("yes", "over"):
            direction = "BUY_YES"
        else:
            direction = "BUY_YES" if avg_price < 0.5 else "BUY_NO"

        market_id = (buys[0] if buys else tlist[0]).get("market", "")
        first_trade_time = min(t.get("created_at", "") or t.get("match_time", "") for t in tlist)

        if net_shares > 0.01:
            # Still holding
            new_positions.append({
                "market_id": market_id,
                "market_question": f"[Synced] asset:{tid[:20]}",
                "token_id": tid,
                "direction": direction,
                "entry_price": round(avg_price, 4),
                "current_price": round(avg_price, 4),
                "p_swarm": 0,
                "edge": 0,
                "size_usd": round(net_usd, 2),
                "shares": round(net_shares, 2),
                "unrealized_pnl": 0,
                "realized_pnl": None,
                "status": "OPEN",
                "opened_at": first_trade_time or datetime.now(timezone.utc).isoformat(),
                "resolved_at": None,
                "cycles_held": 0,
                "exit_reason": None,
                "is_imported": True,
            })
        else:
            # Fully closed / settled
            realized = round(sell_usd - buy_usd, 2)
            new_positions.append({
                "market_id": market_id,
                "market_question": f"[Closed] asset:{tid[:20]}",
                "token_id": tid,
                "direction": direction,
                "entry_price": round(avg_price, 4),
                "current_price": 0,
                "p_swarm": 0,
                "edge": 0,
                "size_usd": round(buy_usd, 2),
                "shares": 0,
                "unrealized_pnl": 0,
                "realized_pnl": realized,
                "status": "SOLD",
                "opened_at": first_trade_time or datetime.now(timezone.utc).isoformat(),
                "resolved_at": datetime.now(timezone.utc).isoformat(),
                "cycles_held": 0,
                "exit_reason": "exchange_settled",
                "is_imported": True,
            })

    open_count = sum(1 for p in new_positions if p["status"] == "OPEN")
    closed_count = sum(1 for p in new_positions if p["status"] != "OPEN")
    open_exposure = sum(p["size_usd"] for p in new_positions if p["status"] == "OPEN")
    realized_from_closed = sum(p.get("realized_pnl", 0) or 0 for p in new_positions if p["status"] != "OPEN")

    print(f"\n{'='*50}")
    print(f"  폴리마켓 기준 재구축 결과")
    print(f"{'='*50}")
    print(f"  총 매수:        ${total_bought:.2f}")
    print(f"  총 매도/정산:   ${total_sold:.2f}")
    print(f"  OPEN 포지션:    {open_count}개 (${open_exposure:.2f})")
    print(f"  CLOSED 포지션:  {closed_count}개")
    print(f"  실현 PNL:       ${realized_from_closed:+.2f}")
    print(f"  USDC 잔액:      ${usdc_balance:.2f}")
    print(f"  확인 가능 자산: ${usdc_balance + open_exposure:.2f}")
    print(f"{'='*50}")

    # 5. Backup old files
    backup_time = datetime.now().strftime("%Y%m%d_%H%M%S")
    pos_file = os.path.join(DATA_DIR, "positions.jsonl")
    state_file = os.path.join(DATA_DIR, "agent_state.json")

    if os.path.exists(pos_file):
        os.rename(pos_file, pos_file + f".bak_{backup_time}")
        print(f"[Resync] Backed up old positions.jsonl")
    if os.path.exists(state_file):
        os.rename(state_file, state_file + f".bak_{backup_time}")
        print(f"[Resync] Backed up old agent_state.json")

    # 6. Write new positions
    with open(pos_file, "w", encoding="utf-8") as f:
        for p in new_positions:
            f.write(json.dumps(p, ensure_ascii=False, default=str) + "\n")
    print(f"[Resync] Wrote {len(new_positions)} positions to positions.jsonl")

    # 7. Write new state — use exchange data as truth
    # initial_bankroll은 .env에서 가져옴
    bankroll = float(os.getenv("BANKROLL", 200))
    new_state = {
        "initial_bankroll": bankroll,
        "cumulative_realized_pnl": round(realized_from_closed, 2),
        "total_cycles": 0,
        "total_trades": len(trades),
        "session_count": 1,
        "last_saved": datetime.now(timezone.utc).isoformat(),
        "last_resync": datetime.now(timezone.utc).isoformat(),
        "usdc_balance_at_sync": round(usdc_balance, 2),
        "exchange_total_bought": round(total_bought, 2),
        "exchange_total_sold": round(total_sold, 2),
    }
    with open(state_file, "w", encoding="utf-8") as f:
        json.dump(new_state, f, indent=2, ensure_ascii=False)
    print(f"[Resync] Wrote new agent_state.json")

    print(f"\n[Resync] DONE. 시스템이 폴리마켓 실제 데이터에 맞게 재구축되었습니다.")

asyncio.run(main())
