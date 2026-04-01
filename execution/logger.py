import json
import os
from datetime import datetime, timezone
from typing import List, Optional

DATA_DIR = "data"


def _ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def _append_jsonl(filepath: str, record: dict):
    _ensure_dir()
    with open(filepath, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def _read_jsonl(filepath: str, limit: Optional[int] = None) -> List[dict]:
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()
    if limit:
        lines = lines[-limit:]
    records = []
    for line in lines:
        line = line.strip()
        if line:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def _write_jsonl(filepath: str, records: List[dict]):
    _ensure_dir()
    with open(filepath, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


class TradeLogger:
    def __init__(self, initial_bankroll: float = 500.0):
        _ensure_dir()
        self.trade_log = os.path.join(DATA_DIR, "trade_log.jsonl")
        self.positions_file = os.path.join(DATA_DIR, "positions.jsonl")
        self.pnl_file = os.path.join(DATA_DIR, "pnl_snapshots.jsonl")
        self.state_file = os.path.join(DATA_DIR, "agent_state.json")

        # Load saved state or use defaults
        saved = self._load_state()
        if saved:
            self.initial_bankroll = initial_bankroll  # Always use current .env BANKROLL
            self._cumulative_realized_pnl = saved.get("cumulative_realized_pnl", 0.0)
            self._total_cycles = saved.get("total_cycles", 0)
            self._total_trades = saved.get("total_trades", 0)
            self._session_count = saved.get("session_count", 0) + 1
            print(f"[Logger] Restored state: bankroll=${self.initial_bankroll}, "
                  f"realized_pnl=${self._cumulative_realized_pnl:+.2f}, "
                  f"trades={self._total_trades}, session #{self._session_count}")
        else:
            self.initial_bankroll = initial_bankroll
            self._cumulative_realized_pnl = 0.0
            self._total_cycles = 0
            self._total_trades = 0
            self._session_count = 1
            print(f"[Logger] New session: bankroll=${self.initial_bankroll}")

        # Load existing positions from file
        self.open_positions: List[dict] = _read_jsonl(self.positions_file)
        if self.open_positions:
            open_ct = sum(1 for p in self.open_positions if p["status"] == "OPEN")
            resolved_ct = sum(1 for p in self.open_positions if p["status"].startswith("RESOLVED"))
            print(f"[Logger] Loaded {open_ct} open + {resolved_ct} resolved positions")

        # Save initial state
        self._save_state()

    def _load_state(self) -> Optional[dict]:
        """Load persistent agent state from JSON file."""
        if not os.path.exists(self.state_file):
            return None
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return None

    def _save_state(self):
        """Save persistent agent state to JSON file."""
        state = {
            "initial_bankroll": self.initial_bankroll,
            "cumulative_realized_pnl": self._cumulative_realized_pnl,
            "total_cycles": self._total_cycles,
            "total_trades": self._total_trades,
            "session_count": self._session_count,
            "last_saved": datetime.now(timezone.utc).isoformat(),
        }
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2, ensure_ascii=False)
        except IOError as e:
            print(f"[Logger] Failed to save state: {e}")

    def log_trade(self, record: dict):
        """Log a trade and create an open position."""
        record["timestamp"] = datetime.now(timezone.utc).isoformat()
        record["status"] = record.get("status", "DRY_RUN")
        _append_jsonl(self.trade_log, record)
        self._total_trades += 1

        # Create open position entry
        direction = record.get("direction", "PASS")
        if direction in ("BUY_YES", "BUY_NO"):
            position = {
                "market_id": record.get("market_id"),
                "market_question": record.get("market_question"),
                "token_id": record.get("token_id", ""),
                "direction": direction,
                "entry_price": record.get("market_price", 0.5),
                "current_price": record.get("market_price", 0.5),
                "p_swarm": record.get("p_swarm", 0.5),
                "edge": record.get("edge", 0),
                "size_usd": record.get("position_size_usd", 0),
                "shares": 0,
                "unrealized_pnl": 0,
                "realized_pnl": None,
                "status": "OPEN",  # OPEN -> RESOLVED_WIN / RESOLVED_LOSS / SOLD
                "opened_at": record["timestamp"],
                "resolved_at": None,
                "cycles_held": 0,
                "exit_reason": None,
            }
            # Calculate shares bought
            if direction == "BUY_YES" and position["entry_price"] > 0:
                position["shares"] = position["size_usd"] / position["entry_price"]
            elif direction == "BUY_NO" and position["entry_price"] < 1:
                no_price = 1.0 - position["entry_price"]
                position["shares"] = position["size_usd"] / no_price if no_price > 0 else 0

            self.open_positions.append(position)
            self._save_positions()

            _q = record.get('market_question', '')[:40].encode('ascii', 'replace').decode('ascii')
            print(f"[Trade] {direction} | "
                  f"{_q} | "
                  f"${record.get('position_size_usd', 0):.2f} @ "
                  f"{record.get('market_price', 0):.1%} | "
                  f"Edge: {record.get('edge', 0):.1%} | "
                  f"Shares: {position['shares']:.2f}")

    def update_positions(self, market_data: dict):
        """
        Update open positions with current market prices.
        market_data: {market_id: Market} from Gamma API
        """
        updated_count = 0
        for pos in self.open_positions:
            if pos["status"] != "OPEN":
                continue

            mid = pos["market_id"]
            if mid not in market_data:
                continue

            market = market_data[mid]
            old_price = pos["current_price"]
            pos["current_price"] = market.yes_price

            # Track holding duration
            pos["cycles_held"] = pos.get("cycles_held", 0) + 1

            # Backfill token_id for positions created before this feature
            if not pos.get("token_id") and hasattr(market, 'clob_token_ids'):
                idx = 0 if pos["direction"] == "BUY_YES" else 1
                if idx < len(market.clob_token_ids):
                    pos["token_id"] = market.clob_token_ids[idx]

            # Check if market resolved
            if hasattr(market, '_resolved') and market._resolved:
                resolved_yes = getattr(market, '_resolved_yes', False)
                resolved_no = getattr(market, '_resolved_no', False)

                if resolved_yes or resolved_no:
                    pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                    if pos["direction"] == "BUY_YES":
                        if resolved_yes:
                            # Payout = shares * $1.00
                            pos["realized_pnl"] = round(pos["shares"] * 1.0 - pos["size_usd"], 2)
                            pos["status"] = "RESOLVED_WIN"
                        else:
                            pos["realized_pnl"] = round(-pos["size_usd"], 2)
                            pos["status"] = "RESOLVED_LOSS"
                    elif pos["direction"] == "BUY_NO":
                        if resolved_no:
                            pos["realized_pnl"] = round(pos["shares"] * 1.0 - pos["size_usd"], 2)
                            pos["status"] = "RESOLVED_WIN"
                        else:
                            pos["realized_pnl"] = round(-pos["size_usd"], 2)
                            pos["status"] = "RESOLVED_LOSS"

                    # Only count PNL for positions placed by our system, not imported
                    if not pos.get("is_imported"):
                        self._cumulative_realized_pnl += pos['realized_pnl']
                        self._save_state()
                    _rq = pos['market_question'][:40].encode('ascii', 'replace').decode('ascii')
                    imported_tag = " [imported]" if pos.get("is_imported") else ""
                    print(f"[Resolved] {pos['status']}{imported_tag} | {_rq} | "
                          f"PNL: ${pos['realized_pnl']:+.2f} | "
                          f"Cumulative: ${self._cumulative_realized_pnl:+.2f}")
                    updated_count += 1
                    continue

            # Mark-to-market: calculate unrealized PNL based on current price
            if pos["direction"] == "BUY_YES":
                # Bought YES shares at entry_price, now worth current_price
                current_value = pos["shares"] * pos["current_price"]
                pos["unrealized_pnl"] = round(current_value - pos["size_usd"], 2)
            elif pos["direction"] == "BUY_NO":
                # Bought NO shares at (1-entry_price), now worth (1-current_price)
                current_no_price = 1.0 - pos["current_price"]
                current_value = pos["shares"] * current_no_price
                pos["unrealized_pnl"] = round(current_value - pos["size_usd"], 2)

            if abs(pos["current_price"] - old_price) > 0.001:
                updated_count += 1

        if updated_count > 0:
            self._save_positions()
        return updated_count

    def _save_positions(self):
        _write_jsonl(self.positions_file, self.open_positions)

    def log_pass(self, market_id: str, market_question: str, reason: str,
                 p_swarm: float = 0, market_price: float = 0, edge: float = 0):
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "market_id": market_id,
            "market_question": market_question,
            "direction": "PASS",
            "reason": reason,
            "p_swarm": p_swarm,
            "market_price": market_price,
            "edge": edge,
            "status": "SKIPPED",
        }
        _append_jsonl(self.trade_log, record)

    def increment_cycle(self):
        """Called at end of each cycle to persist state."""
        self._total_cycles += 1
        self._save_state()

    def snapshot_pnl(self, pnl_data: dict):
        pnl_data["timestamp"] = datetime.now(timezone.utc).isoformat()
        pnl_data["session"] = self._session_count
        pnl_data["total_cycles"] = self._total_cycles
        _append_jsonl(self.pnl_file, pnl_data)

    def read_trades(self, limit: int = 50) -> List[dict]:
        return _read_jsonl(self.trade_log, limit)

    def read_positions(self) -> List[dict]:
        return self.open_positions

    def read_pnl_history(self) -> List[dict]:
        return _read_jsonl(self.pnl_file)

    def close_position(self, market_id: str, sell_result: dict, realized_pnl: float, reason: str):
        """Close a position via sell order (before market resolution)."""
        for pos in self.open_positions:
            if pos["market_id"] == market_id and pos["status"] == "OPEN":
                pos["status"] = "SOLD"
                pos["realized_pnl"] = round(realized_pnl, 2)
                pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                pos["exit_reason"] = reason
                self._cumulative_realized_pnl += pos["realized_pnl"]
                self._save_state()
                self._save_positions()

                # Log the sell trade
                _append_jsonl(self.trade_log, {
                    "timestamp": pos["resolved_at"],
                    "market_id": market_id,
                    "market_question": pos.get("market_question", ""),
                    "direction": "SELL",
                    "exit_reason": reason,
                    "size_usd": pos["size_usd"],
                    "realized_pnl": pos["realized_pnl"],
                    "shares": pos.get("shares", 0),
                    "status": sell_result.get("status", "UNKNOWN"),
                })

                _eq = pos['market_question'][:40].encode('ascii', 'replace').decode('ascii')
                print(f"[Exit] SOLD | {_eq} | "
                      f"PNL: ${pos['realized_pnl']:+.2f} | Reason: {reason}")
                return True
        return False

    def reconcile_with_exchange(self, exchange_trades: list):
        """
        Full sync: remove phantoms, import untracked positions.
        """
        if not exchange_trades:
            print("[Reconcile] No exchange trades to reconcile")
            return

        from collections import defaultdict

        # Group exchange trades by asset_id
        exchange_by_asset = defaultdict(list)
        for t in exchange_trades:
            aid = t.get("asset_id") or t.get("token_id", "")
            if aid:
                exchange_by_asset[aid].append(t)

        exchange_asset_ids = set(exchange_by_asset.keys())
        local_token_ids = set(
            p.get("token_id", "") for p in self.open_positions if p["status"] == "OPEN"
        )

        removed = 0
        imported = 0

        # 1. Remove phantom positions (local OPEN but not on exchange)
        for pos in self.open_positions:
            if pos.get("status") != "OPEN":
                continue
            tid = pos.get("token_id", "")
            if tid and tid not in exchange_asset_ids:
                pos["status"] = "PHANTOM_REMOVED"
                pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                pos["exit_reason"] = "sync_phantom"
                pos["realized_pnl"] = 0
                _pq = pos.get('market_question', '')[:35].encode('ascii', 'replace').decode('ascii')
                print(f"[Reconcile] Removed phantom: {_pq}")
                removed += 1

        # 2. Correct size mismatches on existing positions
        # NOTE: CLOB API size = SHARES (not USD). USD cost = size * price
        for pos in self.open_positions:
            if pos.get("status") != "OPEN":
                continue
            tid = pos.get("token_id", "")
            if not tid or tid not in exchange_by_asset:
                continue
            ex_trades = exchange_by_asset[tid]
            buy_shares = sum(float(t.get("size", 0)) for t in ex_trades if t.get("side") == "BUY")
            sell_shares = sum(float(t.get("size", 0)) for t in ex_trades if t.get("side") == "SELL")
            buy_usd = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in ex_trades if t.get("side") == "BUY")
            sell_usd = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in ex_trades if t.get("side") == "SELL")
            net_shares = round(buy_shares - sell_shares, 4)
            net_usd = round(buy_usd - sell_usd, 2)
            if net_shares > 0 and abs(pos["shares"] - net_shares) > 0.5:
                old_shares = pos["shares"]
                old_usd = pos["size_usd"]
                pos["shares"] = net_shares
                pos["size_usd"] = net_usd
                print(f"[Reconcile] Fixed: {tid[:12]}.. shares {old_shares:.2f}->{net_shares:.2f} ${old_usd:.2f}->${net_usd:.2f}")

        # 3. Import untracked exchange positions
        # NOTE: CLOB size = SHARES, USD cost = size * price
        missing_tokens = exchange_asset_ids - local_token_ids
        for tid in missing_tokens:
            ex_trades = exchange_by_asset[tid]
            buys = [t for t in ex_trades if t.get("side") == "BUY"]
            sells = [t for t in ex_trades if t.get("side") == "SELL"]
            buy_shares = sum(float(t.get("size", 0)) for t in buys)
            sell_shares = sum(float(t.get("size", 0)) for t in sells)
            buy_usd = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in buys)
            sell_usd = sum(float(t.get("size", 0)) * float(t.get("price", 0)) for t in sells)
            net_shares = round(buy_shares - sell_shares, 4)
            net_usd = round(buy_usd - sell_usd, 2)

            if net_shares < 0.1 or net_usd < 0.01:
                continue

            avg_price = buy_usd / buy_shares if buy_shares > 0 else 0.5
            market_id = (buys[0] if buys else ex_trades[0]).get("market", "")
            outcome = buys[0].get("outcome", "") if buys else ""

            # Determine direction from outcome field
            if outcome.lower() in ("no", "under"):
                direction = "BUY_NO"
            elif outcome.lower() in ("yes", "over"):
                direction = "BUY_YES"
            else:
                direction = "BUY_YES" if avg_price < 0.5 else "BUY_NO"

            new_pos = {
                "market_id": market_id,
                "market_question": f"[Imported] asset:{tid[:20]}",
                "token_id": tid,
                "direction": direction,
                "entry_price": avg_price,
                "current_price": avg_price,
                "p_swarm": 0.5,
                "edge": 0,
                "size_usd": net_usd,
                "shares": net_shares,
                "unrealized_pnl": 0,
                "realized_pnl": None,
                "status": "OPEN",
                "opened_at": (buys[0] if buys else ex_trades[0]).get(
                    "created_at", datetime.now(timezone.utc).isoformat()
                ),
                "resolved_at": None,
                "cycles_held": 0,
                "exit_reason": None,
                "is_imported": True,
            }
            self.open_positions.append(new_pos)
            print(f"[Reconcile] Imported: {direction} ${net_usd:.2f} ({net_shares:.2f}sh) asset:{tid[:12]}..")
            imported += 1

        if removed > 0 or imported > 0:
            self._save_positions()

        local_open = sum(1 for p in self.open_positions if p["status"] == "OPEN")
        print(f"[Reconcile] Done: {removed} removed, {imported} imported | "
              f"Local: {local_open} open | Exchange: {len(exchange_asset_ids)} assets")

    def cleanup_failed_positions(self):
        """Remove positions that were created from FAILED orders (not actually on exchange)."""
        before = len(self.open_positions)
        # Keep only positions that have valid data
        self.open_positions = [
            p for p in self.open_positions
            if p.get("status") != "OPEN" or (p.get("shares", 0) > 0 and p.get("size_usd", 0) > 0)
        ]
        removed = before - len(self.open_positions)
        if removed > 0:
            self._save_positions()
            print(f"[Cleanup] Removed {removed} invalid/empty positions")
        return removed

    def get_stats(self) -> dict:
        open_pos = [p for p in self.open_positions if p["status"] == "OPEN"]
        # Only count OUR trades for win/loss stats (not imported)
        our_resolved = [p for p in self.open_positions
                        if (p["status"].startswith("RESOLVED") or p["status"] == "SOLD")
                        and not p.get("is_imported")]
        all_resolved = [p for p in self.open_positions
                        if p["status"].startswith("RESOLVED") or p["status"] == "SOLD"]
        wins = [p for p in our_resolved if p["status"] == "RESOLVED_WIN" or (p["status"] == "SOLD" and (p.get("realized_pnl") or 0) > 0)]
        losses = [p for p in our_resolved if p["status"] == "RESOLVED_LOSS" or (p["status"] == "SOLD" and (p.get("realized_pnl") or 0) <= 0)]

        # Realized PNL — only from OUR trades (imported = already settled in wallet)
        realized_pnl = self._cumulative_realized_pnl
        # Unrealized PNL (from open positions, mark-to-market) — only non-imported
        unrealized_pnl = sum(p.get("unrealized_pnl", 0) or 0 for p in open_pos if not p.get("is_imported"))
        total_pnl = realized_pnl + unrealized_pnl

        total_invested = sum(p.get("size_usd", 0) for p in self.open_positions if not p.get("is_imported"))
        open_invested = sum(p.get("size_usd", 0) for p in open_pos if not p.get("is_imported"))

        virtual_balance = self.initial_bankroll + total_pnl

        return {
            "total_positions": len(self.open_positions),
            "open_positions": len(open_pos),
            "resolved_positions": len(our_resolved),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": len(wins) / len(our_resolved) if our_resolved else 0,
            "realized_pnl": round(realized_pnl, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "total_pnl": round(total_pnl, 2),
            "total_volume": round(total_invested, 2),
            "open_exposure": round(open_invested, 2),
            "virtual_balance": round(virtual_balance, 2),
            "initial_bankroll": self.initial_bankroll,
            "roi_pct": round(total_pnl / self.initial_bankroll * 100, 2) if self.initial_bankroll > 0 else 0,
            "session_count": self._session_count,
            "total_cycles": self._total_cycles,
            "total_trades": self._total_trades,
        }
