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
    """Atomic write: write to temp file first, then replace original."""
    _ensure_dir()
    tmp_path = filepath + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    os.replace(tmp_path, filepath)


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

        # Cooldown: track recently sold markets to prevent churning
        # {market_question_prefix: sold_timestamp_iso}
        self._sold_cooldowns: dict = saved.get("sold_cooldowns", {}) if saved else {}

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
        # Clean expired cooldowns (older than 30 days — effectively permanent per session)
        now = datetime.now(timezone.utc)
        cleaned = {}
        for k, v in self._sold_cooldowns.items():
            try:
                if (now - datetime.fromisoformat(v)).total_seconds() < 30 * 24 * 3600:
                    cleaned[k] = v
            except (ValueError, TypeError):
                pass
        self._sold_cooldowns = cleaned

        state = {
            "initial_bankroll": self.initial_bankroll,
            "cumulative_realized_pnl": self._cumulative_realized_pnl,
            "total_cycles": self._total_cycles,
            "total_trades": self._total_trades,
            "session_count": self._session_count,
            "sold_cooldowns": self._sold_cooldowns,
            "last_saved": now.isoformat(),
        }
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2, ensure_ascii=False)
        except IOError as e:
            print(f"[Logger] Failed to save state: {e}")

    def log_trade(self, record: dict):
        """Log a trade and create an open position (only for confirmed fills)."""
        record["timestamp"] = datetime.now(timezone.utc).isoformat()
        record["status"] = record.get("status", "DRY_RUN")
        _append_jsonl(self.trade_log, record)
        self._total_trades += 1

        # Only create position for FILLED or DRY_RUN orders (NOT FAILED/UNKNOWN)
        order_status = record.get("status", "")
        if order_status not in ("FILLED", "DRY_RUN"):
            if order_status == "FAILED":
                _fq = record.get('market_question', '')[:40].encode('ascii', 'replace').decode('ascii')
                print(f"[Trade] SKIP position creation - order FAILED: {_fq}")
            return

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

    def update_positions_by_token(self, token_data: dict):
        """
        Update open positions using token_id-keyed market data.
        token_data: {token_id: Market} from Gamma API (fetch_markets_by_token_ids)
        This is more reliable than conditionId-based lookup.
        """
        updated_count = 0
        for pos in self.open_positions:
            if pos["status"] != "OPEN":
                continue

            tid = pos.get("token_id", "")
            if not tid or tid not in token_data:
                continue

            market = token_data[tid]
            old_price = pos["current_price"]
            pos["current_price"] = market.yes_price

            # Track holding duration
            pos["cycles_held"] = pos.get("cycles_held", 0) + 1

            # Backfill market_id if needed
            if market.condition_id and pos.get("market_id", "") != market.condition_id:
                pos["market_id"] = market.condition_id

            # Check if market resolved
            if hasattr(market, '_resolved') and market._resolved:
                resolved_yes = getattr(market, '_resolved_yes', False)
                resolved_no = getattr(market, '_resolved_no', False)

                if resolved_yes or resolved_no:
                    pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                    if pos["direction"] == "BUY_YES":
                        if resolved_yes:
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

            # Mark-to-market
            if pos["direction"] == "BUY_YES":
                current_value = pos["shares"] * pos["current_price"]
                pos["unrealized_pnl"] = round(current_value - pos["size_usd"], 2)
            elif pos["direction"] == "BUY_NO":
                current_no_price = 1.0 - pos["current_price"]
                current_value = pos["shares"] * current_no_price
                pos["unrealized_pnl"] = round(current_value - pos["size_usd"], 2)

            if abs(pos["current_price"] - old_price) > 0.001:
                updated_count += 1

        if updated_count > 0:
            self._save_positions()
        return updated_count

    def update_positions(self, market_data: dict):
        """
        Update open positions with current market prices.
        market_data: {market_id: Market} from Gamma API
        DEPRECATED: Use update_positions_by_token() for reliable price updates.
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
        """Close ALL matching positions for a market (handles duplicates)."""
        closed_any = False
        for pos in self.open_positions:
            if pos["market_id"] == market_id and pos["status"] == "OPEN":
                pos["status"] = "SOLD"
                pos["realized_pnl"] = round(realized_pnl, 2) if not closed_any else 0
                pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                pos["exit_reason"] = reason if not closed_any else "duplicate_close"

                if not closed_any:
                    self._cumulative_realized_pnl += pos["realized_pnl"]
                    # Log the sell trade (only once)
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
                else:
                    _eq = pos['market_question'][:40].encode('ascii', 'replace').decode('ascii')
                    print(f"[Exit] Closed duplicate: {_eq}")
                closed_any = True

        if closed_any:
            # Record cooldown to prevent immediate re-entry
            for pos in self.open_positions:
                if pos["market_id"] == market_id and pos["status"] == "SOLD":
                    q_key = pos.get("market_question", "")[:50]
                    self._sold_cooldowns[q_key] = datetime.now(timezone.utc).isoformat()
                    break
            self._save_state()
            self._save_positions()
        return closed_any

    def is_on_cooldown(self, market_question: str, cooldown_hours: int = 24) -> bool:
        """Check if a market was recently sold and should not be re-entered."""
        q_key = market_question[:50]
        sold_time_str = self._sold_cooldowns.get(q_key)
        if not sold_time_str:
            return False
        try:
            sold_time = datetime.fromisoformat(sold_time_str)
            elapsed = (datetime.now(timezone.utc) - sold_time).total_seconds() / 3600
            return elapsed < cooldown_hours
        except (ValueError, TypeError):
            return False

    def reconcile_with_exchange(self, exchange_trades: list):
        """
        Full sync: remove phantoms, close externally-sold, import untracked positions.
        Uses BOTH trade history AND balance data for accuracy.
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

        # Build ALL known token_ids (OPEN + RESOLVED + SOLD + PHANTOM) to prevent re-import
        all_known_token_ids = set(
            p.get("token_id", "") for p in self.open_positions if p.get("token_id")
        )
        local_open_token_ids = set(
            p.get("token_id", "") for p in self.open_positions
            if p["status"] == "OPEN" and p.get("token_id")
        )

        removed = 0
        imported = 0
        closed_ext = 0

        # 1. Remove phantom positions (local OPEN but not on exchange at all)
        #    AND handle positions with empty token_id (flag them)
        for pos in self.open_positions:
            if pos.get("status") != "OPEN":
                continue
            tid = pos.get("token_id", "")

            # Positions with no token_id are suspect — mark old ones as phantom
            if not tid:
                cycles = pos.get("cycles_held", 0)
                if cycles > 3:
                    pos["status"] = "PHANTOM_REMOVED"
                    pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                    pos["exit_reason"] = "sync_no_token_id"
                    pos["realized_pnl"] = 0
                    _pq = pos.get('market_question', '')[:35].encode('ascii', 'replace').decode('ascii')
                    print(f"[Reconcile] Removed (no token_id, {cycles} cycles): {_pq}")
                    removed += 1
                continue

            if tid not in exchange_asset_ids:
                pos["status"] = "PHANTOM_REMOVED"
                pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                pos["exit_reason"] = "sync_phantom"
                pos["realized_pnl"] = 0
                _pq = pos.get('market_question', '')[:35].encode('ascii', 'replace').decode('ascii')
                print(f"[Reconcile] Removed phantom: {_pq}")
                removed += 1

        # 2. Correct size mismatches + detect externally-sold positions (net_shares <= 0)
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

            # Fully sold externally (net_shares <= 0)
            if net_shares <= 0.01:
                pos["status"] = "SOLD"
                pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                pos["exit_reason"] = "external_sell"
                pos["realized_pnl"] = round(sell_usd - buy_usd, 2) if sell_usd > 0 else 0
                if not pos.get("is_imported"):
                    self._cumulative_realized_pnl += pos["realized_pnl"]
                _pq = pos.get('market_question', '')[:35].encode('ascii', 'replace').decode('ascii')
                print(f"[Reconcile] Closed (external sell): {_pq} PNL=${pos['realized_pnl']:+.2f}")
                closed_ext += 1
                continue

            # Size mismatch correction
            if abs(pos["shares"] - net_shares) > 0.5:
                old_shares = pos["shares"]
                old_usd = pos["size_usd"]
                pos["shares"] = net_shares
                pos["size_usd"] = net_usd
                print(f"[Reconcile] Fixed: {tid[:12]}.. shares {old_shares:.2f}->{net_shares:.2f} ${old_usd:.2f}->${net_usd:.2f}")

        # 3. Import untracked exchange positions
        # Check ALL known token IDs (not just OPEN) to prevent re-importing resolved positions
        missing_tokens = exchange_asset_ids - all_known_token_ids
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

        if removed > 0 or imported > 0 or closed_ext > 0:
            self._save_positions()
            if closed_ext > 0:
                self._save_state()

        local_open = sum(1 for p in self.open_positions if p["status"] == "OPEN")
        print(f"[Reconcile] Done: {removed} phantoms, {closed_ext} ext-sold, {imported} imported | "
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

    def resolve_by_exchange_balances(self, token_balances: dict):
        """
        Detect resolved positions by checking actual token balances on exchange.
        If we hold 0 shares of a token but our system says OPEN → it was resolved/redeemed.
        token_balances: {token_id: actual_shares_on_exchange}
        """
        resolved_count = 0
        for pos in self.open_positions:
            if pos.get("status") != "OPEN":
                continue
            tid = pos.get("token_id", "")
            if not tid or tid not in token_balances:
                continue

            actual_shares = token_balances[tid]
            if actual_shares < 0.01 and pos.get("shares", 0) > 0:
                # Shares gone → position was resolved or redeemed
                # Determine if win or loss by checking if payout happened
                # If shares disappeared, either:
                #   - WIN: shares redeemed for $1 each → USDC returned
                #   - LOSS: shares worth $0 → nothing returned
                # We can estimate by checking if current_price was near 1.0 or 0.0
                cp = pos.get("current_price", 0.5)
                if pos["direction"] == "BUY_YES":
                    is_win = cp >= 0.5
                elif pos["direction"] == "BUY_NO":
                    is_win = cp <= 0.5
                else:
                    is_win = False

                if is_win:
                    pos["realized_pnl"] = round(pos["shares"] * 1.0 - pos["size_usd"], 2)
                    pos["status"] = "RESOLVED_WIN"
                else:
                    pos["realized_pnl"] = round(-pos["size_usd"], 2)
                    pos["status"] = "RESOLVED_LOSS"

                pos["resolved_at"] = datetime.now(timezone.utc).isoformat()
                pos["exit_reason"] = "exchange_balance_zero"

                self._cumulative_realized_pnl += pos["realized_pnl"]

                _rq = pos.get('market_question', '')[:40].encode('ascii', 'replace').decode('ascii')
                print(f"[Balance-Resolve] {pos['status']} | {_rq} | "
                      f"PNL: ${pos['realized_pnl']:+.2f}")
                resolved_count += 1

        if resolved_count > 0:
            self._save_positions()
            self._save_state()
            print(f"[Balance-Resolve] {resolved_count} positions resolved via exchange balance check")

        return resolved_count

    def get_stats(self) -> dict:
        open_pos = [p for p in self.open_positions if p["status"] == "OPEN"]
        all_resolved = [p for p in self.open_positions
                        if p["status"].startswith("RESOLVED") or p["status"] == "SOLD"]
        wins = [p for p in all_resolved if p["status"] == "RESOLVED_WIN" or (p["status"] == "SOLD" and (p.get("realized_pnl") or 0) > 0)]
        losses = [p for p in all_resolved if p["status"] == "RESOLVED_LOSS" or (p["status"] == "SOLD" and (p.get("realized_pnl") or 0) <= 0)]

        # ALL PNL — no imported/non-imported distinction (exchange is single source of truth)
        realized_pnl = self._cumulative_realized_pnl
        unrealized_pnl = sum(p.get("unrealized_pnl", 0) or 0 for p in open_pos)
        total_pnl = realized_pnl + unrealized_pnl

        # Exposure = actual cost of open positions (from exchange data)
        open_exposure = sum(p.get("size_usd", 0) for p in open_pos)
        total_volume = sum(p.get("size_usd", 0) for p in self.open_positions)

        # Virtual balance = bankroll + all PNL
        virtual_balance = self.initial_bankroll + total_pnl

        return {
            "total_positions": len(self.open_positions),
            "open_positions": len(open_pos),
            "resolved_positions": len(all_resolved),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": len(wins) / len(all_resolved) if all_resolved else 0,
            "realized_pnl": round(realized_pnl, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "total_pnl": round(total_pnl, 2),
            "total_volume": round(total_volume, 2),
            "open_exposure": round(open_exposure, 2),
            "virtual_balance": round(virtual_balance, 2),
            "initial_bankroll": self.initial_bankroll,
            "roi_pct": round(total_pnl / self.initial_bankroll * 100, 2) if self.initial_bankroll > 0 else 0,
            "session_count": self._session_count,
            "total_cycles": self._total_cycles,
            "total_trades": self._total_trades,
        }
