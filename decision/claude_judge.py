import re
import anthropic
from pydantic import BaseModel
from config import settings
from decision.edge import EdgeResult
from execution.api_budget import get_budget_tracker


class Judgment(BaseModel):
    decision: str  # "TRADE" or "PASS"
    confidence: float  # 0-100
    reasoning: str


class ClaudeJudge:
    def __init__(self):
        self.client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    async def evaluate(
        self, market_question: str, edge_result: EdgeResult, seed_doc: str,
        has_data_model: bool = False,
    ) -> Judgment:
        # Determine data tier — stricter for markets without real data
        if has_data_model:
            data_tier = "HIGH"
            tier_rules = (
                "- DATA-BACKED MARKET: Real forecast/price/stats data supports this trade.\n"
                "- Default: TRADE. Data models are reliable for these markets.\n"
                "- Only PASS if the data has an obvious error (wrong date, stale forecast, etc).\n"
                "- Small edges (2-5%) backed by real data are profitable long-term — TRADE them.\n"
            )
        else:
            data_tier = "LOW"
            tier_rules = (
                "- NO DATA MODEL: This market has NO real forecast or stats backing.\n"
                "- The swarm estimate is based on LLM reasoning + news only — NOT hard data.\n"
                "- If edge >= 15%, lean TRADE — strong consensus signals are meaningful.\n"
                "- If edge < 15%, PASS unless reasoning is very specific and well-supported.\n"
                "- PASS only if the reasoning is purely speculative with no concrete basis.\n"
            )

        prompt = (
            f"You are a trade quality filter. Your job: approve HIGH-QUALITY trades, reject LOW-QUALITY ones.\n\n"
            f"## Market\n{market_question}\n\n"
            f"## Analysis\n"
            f"- Swarm probability: {edge_result.p_swarm:.1%}\n"
            f"- Market price: {edge_result.market_price:.1%}\n"
            f"- Edge: {edge_result.edge:.1%}\n"
            f"- Direction: {edge_result.direction}\n"
            f"- Confidence: {edge_result.confidence:.1%}\n"
            f"- Data tier: {data_tier}\n\n"
            f"## Context\n{seed_doc[:1500]}\n\n"
            f"## Rules (Data Tier: {data_tier})\n"
            f"{tier_rules}\n"
            f"Reply ONLY:\n"
            f"DECISION: TRADE or PASS\n"
            f"CONFIDENCE: <0-100>\n"
            f"REASONING: <1-2 sentences>"
        )

        try:
            response = await self.client.messages.create(
                model=settings.SONNET_MODEL,
                max_tokens=200,
                messages=[{"role": "user", "content": prompt}],
            )
            # Track API usage
            if hasattr(response, 'usage'):
                budget = get_budget_tracker()
                budget.record_usage(
                    settings.SONNET_MODEL,
                    response.usage.input_tokens,
                    response.usage.output_tokens,
                )
            text = response.content[0].text
            return self._parse(text)
        except Exception as e:
            print(f"[Judge] Error: {e}")
            return Judgment(
                decision="PASS",
                confidence=0,
                reasoning=f"Judge error: {str(e)[:100]}",
            )

    def _parse(self, text: str) -> Judgment:
        decision = "PASS"
        decision_match = re.search(r'DECISION:\s*(TRADE|PASS)', text, re.IGNORECASE)
        if decision_match:
            decision = decision_match.group(1).upper()

        confidence = 50.0
        conf_match = re.search(r'CONFIDENCE:\s*(\d+\.?\d*)', text)
        if conf_match:
            confidence = float(conf_match.group(1))
            confidence = max(0.0, min(100.0, confidence))

        reasoning = text
        reason_match = re.search(r'REASONING:\s*(.+)', text, re.DOTALL)
        if reason_match:
            reasoning = reason_match.group(1).strip()

        return Judgment(decision=decision, confidence=confidence, reasoning=reasoning)
