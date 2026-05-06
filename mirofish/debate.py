"""
MiroFish Advanced Debate Engine
- Round 1: Independent assessment
- Round 2: Evidence gathering (agents request specific facts)
- Round 3: Consensus revision (see others' opinions)
- Round 4: Direct rebuttal (opposing agents challenge each other)
- Round 5: Final revision + Outlier analysis
"""

import re
import asyncio
import statistics
from typing import List, Optional, Dict
from pydantic import BaseModel
import anthropic
from config import settings
from mirofish.personas import PERSONAS
from execution.api_budget import get_budget_tracker


class AgentResponse(BaseModel):
    name: str
    probability: float
    reasoning: str
    round_num: int
    round_type: str = "standard"  # standard, evidence, rebuttal, outlier
    rebuttal_target: Optional[str] = None


class OutlierInfo(BaseModel):
    agent_name: str
    probability: float
    consensus_median: float
    deviation: float
    justification: str


class DebateResult(BaseModel):
    market_id: str
    market_question: str
    rounds: List[List[AgentResponse]]
    final_probabilities: List[float]
    outliers: List[OutlierInfo] = []
    evidence_queries: List[str] = []


def _parse_response(text: str) -> tuple[float, str]:
    prob_match = re.search(r'PROB:\s*(\d+\.?\d*)', text)
    probability = float(prob_match.group(1)) if prob_match else 50.0
    probability = max(0.0, min(100.0, probability))

    reason_match = re.search(r'REASON:\s*(.+)', text, re.DOTALL)
    reasoning = reason_match.group(1).strip() if reason_match else text[:200]

    return probability, reasoning


def _find_opposing_pairs(responses: List[AgentResponse]) -> List[tuple]:
    """Pair agents with most divergent opinions for rebuttal."""
    sorted_resp = sorted(responses, key=lambda r: r.probability)
    pairs = []
    n = len(sorted_resp)
    # Pair lowest with highest, second-lowest with second-highest, etc.
    for i in range(min(n // 2, 3)):  # Max 3 pairs
        low = sorted_resp[i]
        high = sorted_resp[n - 1 - i]
        if abs(high.probability - low.probability) > 10:  # Only if >10% apart
            pairs.append((low, high))
    return pairs


def _find_outliers(responses: List[AgentResponse]) -> List[AgentResponse]:
    """Identify agents whose estimates are statistical outliers (IQR method)."""
    probs = [r.probability for r in responses]
    if len(probs) < 4:
        return []

    sorted_p = sorted(probs)
    n = len(sorted_p)
    q1 = sorted_p[n // 4]
    q3 = sorted_p[3 * n // 4]
    iqr = q3 - q1

    if iqr < 5:  # If spread is tiny, use fixed threshold
        median = statistics.median(probs)
        return [r for r in responses if abs(r.probability - median) > 15]

    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return [r for r in responses if r.probability < lower or r.probability > upper]


class DebateEngine:
    def __init__(self):
        self.client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    async def _call_agent(
        self, persona: dict, prompt: str, round_num: int,
        round_type: str = "standard", max_tokens: int = 100,
        rebuttal_target: str = None,
        use_sonnet: bool = False,
    ) -> AgentResponse:
        # Use Sonnet for final round (better reasoning), Haiku for earlier rounds (cost efficient)
        model = settings.SONNET_MODEL if use_sonnet else settings.HAIKU_MODEL
        # Retry with exponential backoff on 429
        for attempt in range(3):
            try:
                response = await self.client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=persona["system_prompt"],
                    messages=[{"role": "user", "content": prompt}],
                )
                # Track API usage
                if hasattr(response, 'usage'):
                    budget = get_budget_tracker()
                    budget.record_usage(
                        settings.HAIKU_MODEL,
                        response.usage.input_tokens,
                        response.usage.output_tokens,
                    )
                text = response.content[0].text
                prob, reason = _parse_response(text)
                return AgentResponse(
                    name=persona["name"],
                    probability=prob,
                    reasoning=reason,
                    round_num=round_num,
                    round_type=round_type,
                    rebuttal_target=rebuttal_target,
                )
            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "rate_limit" in err_str:
                    wait = (attempt + 1) * 15  # 15s, 30s, 45s
                    print(f"[Debate] {persona['name']} rate limited, retry in {wait}s...")
                    await asyncio.sleep(wait)
                    continue
                print(f"[Debate] Agent {persona['name']} error: {str(e)[:150]}")
                break
        return AgentResponse(
            name=persona["name"],
            probability=-1.0,  # Sentinel: marks this agent as FAILED
            reasoning=f"ERROR: API call failed",
            round_num=round_num,
            round_type=round_type,
            rebuttal_target=rebuttal_target,
        )

    async def _batch_call(
        self, personas_and_prompts: List[tuple], round_num: int,
        round_type: str = "standard", max_tokens: int = 100,
        use_sonnet: bool = False,
    ) -> List[AgentResponse]:
        """Call agents in batches of 2 with rate limiting."""
        results = []
        for i in range(0, len(personas_and_prompts), 2):
            batch = personas_and_prompts[i:i+2]
            tasks = [
                self._call_agent(
                    p, prompt, round_num, round_type, max_tokens,
                    rebuttal_target=kwargs.get("rebuttal_target"),
                    use_sonnet=use_sonnet,
                )
                for p, prompt, kwargs in batch
            ]
            batch_results = await asyncio.gather(*tasks)
            results.extend(batch_results)
            if i + 2 < len(personas_and_prompts):
                await asyncio.sleep(5)
        return results

    async def run_debate_isolated(
        self, market_id: str, market_question: str,
        seed_doc: str, yes_price: float,
        personas_override: list = None,
        rounds_override: int = None,
        extra_evidence: str = "",
    ) -> DebateResult:
        """Run debate without mutating global state (for simulation)."""
        return await self.run_debate(
            market_id=market_id,
            market_question=market_question,
            seed_doc=seed_doc,
            yes_price=yes_price,
            extra_evidence=extra_evidence,
            _personas=personas_override,
            _num_rounds=rounds_override,
        )

    async def run_debate(
        self, market_id: str, market_question: str,
        seed_doc: str, yes_price: float,
        extra_evidence: str = "",
        _personas: list = None,
        _num_rounds: int = None,
    ) -> DebateResult:
        personas = _personas or PERSONAS[:settings.AGENT_COUNT]
        rounds: List[List[AgentResponse]] = []
        evidence_queries: List[str] = []
        num_rounds = _num_rounds or settings.DEBATE_ROUNDS

        # ============================================
        # ROUND 1: Independent Assessment (DATA-ANCHORED)
        # ============================================
        prompt_r1 = (
            f"Market: {market_question}\n"
            f"Context (includes REAL DATA if available):\n{seed_doc[:2500]}\n"
            f"Current market YES price: {yes_price:.1%}\n\n"
            f"IMPORTANT: If real data (weather forecast, crypto price) is provided above, "
            f"BASE your estimate on that data. Do NOT ignore the data to guess.\n"
            f"If a DATA MODEL ESTIMATE is shown, use it as your starting anchor "
            f"and adjust based on factors the model might miss.\n\n"
            f"Estimate the probability (0-100) that this market resolves YES.\n"
            f"Reply ONLY in this format: PROB: <number> | REASON: <one sentence>"
        )
        calls = [(p, prompt_r1, {}) for p in personas]
        r1 = await self._batch_call(calls, 1, "independent")
        rounds.append(r1)

        if num_rounds < 2:
            return self._build_result(market_id, market_question, rounds, evidence_queries)

        await asyncio.sleep(5)

        # ============================================
        # ROUND 2: Evidence Gathering
        # Agents see R1 results and identify what evidence would change their mind
        # ============================================
        r1_summary = self._build_summary(rounds[-1])
        prompt_evidence = (
            f"Market: {market_question}\n"
            f"Current market YES price: {yes_price:.1%}\n\n"
            f"Round 1 estimates:\n{r1_summary}\n\n"
            f"Based on the spread of opinions, identify ONE specific piece of evidence "
            f"that would most change the probability estimate. "
            f"Then give your revised estimate.\n"
            f"Reply ONLY: EVIDENCE: <what fact matters most> | PROB: <number> | REASON: <sentence>"
        )
        calls = [(p, prompt_evidence, {}) for p in personas]
        r2 = await self._batch_call(calls, 2, "evidence", max_tokens=150)

        # Extract evidence queries from responses
        for resp in r2:
            ev_match = re.search(r'EVIDENCE:\s*(.+?)(?:\||$)', resp.reasoning)
            if not ev_match:
                ev_match = re.search(r'EVIDENCE:\s*(.+?)(?:\||$)',
                                     resp.reasoning if 'EVIDENCE' in resp.reasoning else '')
            # Try parsing from the raw reasoning
            full_text = resp.reasoning
            ev_search = re.search(r'EVIDENCE:\s*(.+?)(?:\s*\|\s*PROB|\s*$)', full_text)
            if ev_search:
                evidence_queries.append(ev_search.group(1).strip()[:100])

        rounds.append(r2)

        if num_rounds < 3:
            return self._build_result(market_id, market_question, rounds, evidence_queries)

        await asyncio.sleep(5)

        # ============================================
        # ROUND 3: Consensus Revision (with extra evidence if available)
        # ============================================
        r2_summary = self._build_summary(rounds[-1])
        evidence_section = ""
        if extra_evidence:
            evidence_section = f"\nAdditional evidence gathered:\n{extra_evidence[:500]}\n"

        prompt_r3 = (
            f"Market: {market_question}\n"
            f"Current market YES price: {yes_price:.1%}\n\n"
            f"All agents' estimates after evidence review:\n{r2_summary}\n"
            f"{evidence_section}\n"
            f"Consider all perspectives and evidence. Revise your estimate.\n"
            f"Reply ONLY in this format: PROB: <number> | REASON: <one sentence>"
        )
        calls = [(p, prompt_r3, {}) for p in personas]
        r3 = await self._batch_call(calls, 3, "consensus")
        rounds.append(r3)

        if num_rounds < 4:
            return self._build_result(market_id, market_question, rounds, evidence_queries)

        await asyncio.sleep(5)

        # ============================================
        # ROUND 4: Direct Rebuttal
        # Pair opposing agents to challenge each other's reasoning
        # ============================================
        pairs = _find_opposing_pairs(rounds[-1])
        if pairs:
            rebuttal_calls = []
            for low_agent, high_agent in pairs:
                # Low challenges High
                low_persona = next((p for p in personas if p["name"] == low_agent.name), None)
                high_persona = next((p for p in personas if p["name"] == high_agent.name), None)

                if low_persona:
                    prompt_challenge_high = (
                        f"Market: {market_question}\n"
                        f"{high_agent.name} estimates PROB: {high_agent.probability:.0f}% "
                        f"because: {high_agent.reasoning[:120]}\n\n"
                        f"You estimated {low_agent.probability:.0f}%. "
                        f"Directly challenge their reasoning. What are they wrong about?\n"
                        f"Reply ONLY: PROB: <number> | REASON: <your rebuttal>"
                    )
                    rebuttal_calls.append((
                        low_persona, prompt_challenge_high,
                        {"rebuttal_target": high_agent.name},
                    ))

                if high_persona:
                    prompt_challenge_low = (
                        f"Market: {market_question}\n"
                        f"{low_agent.name} estimates PROB: {low_agent.probability:.0f}% "
                        f"because: {low_agent.reasoning[:120]}\n\n"
                        f"You estimated {high_agent.probability:.0f}%. "
                        f"Directly challenge their reasoning. What are they wrong about?\n"
                        f"Reply ONLY: PROB: <number> | REASON: <your rebuttal>"
                    )
                    rebuttal_calls.append((
                        high_persona, prompt_challenge_low,
                        {"rebuttal_target": low_agent.name},
                    ))

            # Non-paired agents just do a normal revision
            paired_names = set()
            for low_a, high_a in pairs:
                paired_names.add(low_a.name)
                paired_names.add(high_a.name)

            r3_summary = self._build_summary(rounds[-1])
            for p in personas:
                if p["name"] not in paired_names:
                    prompt_normal = (
                        f"Market: {market_question}\n"
                        f"Current estimates:\n{r3_summary}\n\n"
                        f"Revise your estimate after seeing the debate.\n"
                        f"Reply ONLY: PROB: <number> | REASON: <one sentence>"
                    )
                    rebuttal_calls.append((p, prompt_normal, {}))

            r4 = await self._batch_call(rebuttal_calls, 4, "rebuttal", max_tokens=150)
            rounds.append(r4)
        else:
            # No strong disagreements — do a standard revision round
            r3_summary = self._build_summary(rounds[-1])
            prompt_r4 = (
                f"Market: {market_question}\n"
                f"Current estimates:\n{r3_summary}\n\n"
                f"Give your final revised estimate.\n"
                f"Reply ONLY: PROB: <number> | REASON: <one sentence>"
            )
            calls = [(p, prompt_r4, {}) for p in personas]
            r4 = await self._batch_call(calls, 4, "standard")
            rounds.append(r4)

        if num_rounds < 5:
            return self._build_result(market_id, market_question, rounds, evidence_queries)

        await asyncio.sleep(5)

        # ============================================
        # ROUND 5: Final + Outlier Analysis
        # Standard final round, then outliers justify their divergence
        # ============================================
        r4_summary = self._build_summary(rounds[-1])

        # Check if rebuttals happened and summarize them
        rebuttal_info = ""
        rebuttal_agents = [r for r in rounds[-1] if r.rebuttal_target]
        if rebuttal_agents:
            rebuttal_info = "\nKey rebuttals:\n" + "\n".join(
                f"- {r.name} challenged {r.rebuttal_target}: {r.reasoning[:60]}"
                for r in rebuttal_agents[:4]
            ) + "\n"

        prompt_r5 = (
            f"Market: {market_question}\n"
            f"Estimates after rebuttal round:\n{r4_summary}\n"
            f"{rebuttal_info}\n"
            f"This is the FINAL round. Give your most calibrated estimate.\n"
            f"Reply ONLY: PROB: <number> | REASON: <one sentence>"
        )
        calls = [(p, prompt_r5, {}) for p in personas]
        r5 = await self._batch_call(calls, 5, "final", use_sonnet=True)
        print(f"[Debate] Round 5 using Sonnet for higher accuracy")
        rounds.append(r5)

        # Outlier analysis: identify and interrogate outliers
        outliers_info = []
        outlier_agents = _find_outliers(r5)
        if outlier_agents:
            median_prob = statistics.median([r.probability for r in r5])
            await asyncio.sleep(5)

            outlier_calls = []
            for outlier in outlier_agents:
                o_persona = next((p for p in personas if p["name"] == outlier.name), None)
                if o_persona:
                    prompt_outlier = (
                        f"Market: {market_question}\n"
                        f"Consensus median: {median_prob:.0f}%\n"
                        f"Your estimate: {outlier.probability:.0f}%\n\n"
                        f"Your estimate is far from consensus. "
                        f"In 1-2 sentences, explain what specific evidence or logic "
                        f"the majority is overlooking.\n"
                        f"Reply ONLY: JUSTIFICATION: <your explanation>"
                    )
                    outlier_calls.append((o_persona, prompt_outlier, {}))

            if outlier_calls:
                o_results = await self._batch_call(
                    outlier_calls, 5, "outlier", max_tokens=150
                )
                for outlier, result in zip(outlier_agents, o_results):
                    justification = result.reasoning
                    just_match = re.search(r'JUSTIFICATION:\s*(.+)', justification, re.DOTALL)
                    if just_match:
                        justification = just_match.group(1).strip()

                    outliers_info.append(OutlierInfo(
                        agent_name=outlier.name,
                        probability=outlier.probability,
                        consensus_median=median_prob,
                        deviation=round(abs(outlier.probability - median_prob), 1),
                        justification=justification[:200],
                    ))
                    print(f"[Outlier] {outlier.name}: {outlier.probability:.0f}% "
                          f"(consensus {median_prob:.0f}%) - {justification[:60]}")

        result = self._build_result(market_id, market_question, rounds, evidence_queries)
        result.outliers = outliers_info
        return result

    def _build_summary(self, responses: List[AgentResponse]) -> str:
        return "\n".join(
            f"- {r.name}: PROB {r.probability:.0f}% - {r.reasoning[:80]}"
            for r in responses
        )

    def _build_result(
        self, market_id: str, market_question: str,
        rounds: List[List[AgentResponse]], evidence_queries: List[str],
    ) -> DebateResult:
        # Filter out failed agents (probability=-1) from final consensus
        final_round = rounds[-1]
        valid = [r for r in final_round if r.probability >= 0]
        failed_count = len(final_round) - len(valid)
        if failed_count > 0:
            print(f"[Debate] {failed_count}/{len(final_round)} agents failed - excluded from consensus")
        final_probs = [r.probability for r in valid] if valid else [50.0]
        return DebateResult(
            market_id=market_id,
            market_question=market_question,
            rounds=rounds,
            final_probabilities=final_probs,
            evidence_queries=evidence_queries,
        )
