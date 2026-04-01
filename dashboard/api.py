from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List
from execution.logger import TradeLogger
from execution.api_budget import get_budget_tracker
from mirofish.tracker import AgentTracker


def create_router(logger: TradeLogger, state: dict, tracker: AgentTracker = None) -> APIRouter:
    router = APIRouter()

    @router.get("/trades")
    async def get_trades(limit: int = 50):
        trades = logger.read_trades(limit)
        return {"trades": trades}

    @router.get("/positions")
    async def get_positions():
        positions = logger.read_positions()
        return {"positions": positions}

    @router.get("/pnl")
    async def get_pnl():
        history = logger.read_pnl_history()
        return {"history": history}

    @router.get("/agents")
    async def get_agents():
        if tracker:
            return {"agents": tracker.get_agent_stats()}
        return {"agents": []}

    @router.get("/debate")
    async def get_debate():
        return {"debate": state.get("last_debate")}

    @router.get("/debate/{market_id:path}")
    async def get_debate_by_market(market_id: str):
        history = state.get("debate_history", {})
        debate = history.get(market_id)
        if debate:
            return {"debate": debate}
        return {"debate": None}

    @router.get("/debates")
    async def get_all_debates():
        """Return all stored debate data for hover lookups."""
        return {"debates": state.get("debate_history", {})}

    @router.get("/status")
    async def get_status():
        budget = get_budget_tracker()
        return {
            "phase": state.get("phase", "UNKNOWN"),
            "cycle_count": state.get("cycle_count", 0),
            "last_cycle": state.get("last_cycle"),
            "last_signal": state.get("last_signal"),
            "start_time": state.get("start_time"),
            "now": datetime.now(timezone.utc).isoformat(),
            "stats": logger.get_stats(),
            "budget": budget.get_stats(),
            "real_balance_usdc": state.get("real_balance_usdc"),
        }

    @router.get("/budget")
    async def get_budget():
        budget = get_budget_tracker()
        return budget.get_stats()

    # Simulation endpoint
    class SimRequest(BaseModel):
        question: str
        market_price: float = 0.5
        context: str = ""
        agents: List[str] = []
        num_rounds: int = 5

    @router.post("/simulate")
    async def simulate_debate(req: SimRequest):
        """Run a debate simulation with selected agents and return results."""
        from mirofish.debate import DebateEngine
        from mirofish.personas import PERSONAS

        # Validate agent names
        valid_names = {p["name"] for p in PERSONAS}
        req_agents = [a for a in req.agents if a in valid_names]
        if len(req_agents) < 2:
            raise HTTPException(400, "Select at least 2 valid agents")

        # Filter personas
        selected = [p for p in PERSONAS if p["name"] in req_agents]

        engine = DebateEngine()
        budget_before = get_budget_tracker().total_cost_usd

        try:
            seed_doc = f"Market question: {req.question}\n"
            if req.context:
                seed_doc += f"Context data:\n{req.context}\n"
            seed_doc += f"Current market YES price: {req.market_price:.1%}\n"

            result = await engine.run_debate_isolated(
                market_id="sim_" + str(int(datetime.now().timestamp())),
                market_question=req.question,
                seed_doc=seed_doc,
                yes_price=req.market_price,
                personas_override=selected,
                rounds_override=req.num_rounds,
            )

            budget_after = get_budget_tracker().total_cost_usd
            cost = budget_after - budget_before

            round_labels = ["Independent", "Evidence", "Consensus", "Rebuttal", "Final"]
            rounds_data = [
                [
                    {
                        "name": r.name,
                        "probability": r.probability,
                        "reasoning": r.reasoning[:120],
                        "round_type": r.round_type,
                        "rebuttal_target": r.rebuttal_target,
                    }
                    for r in round_agents
                ]
                for round_agents in result.rounds
            ]

            return {
                "rounds": rounds_data,
                "round_labels": round_labels[:len(result.rounds)],
                "final_probabilities": result.final_probabilities,
                "outliers": [
                    {"agent": o.agent_name, "prob": o.probability, "median": o.consensus_median,
                     "deviation": o.deviation, "justification": o.justification[:120]}
                    for o in result.outliers
                ],
                "cost_usd": round(cost, 6),
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(500, str(e)[:200])

    return router
