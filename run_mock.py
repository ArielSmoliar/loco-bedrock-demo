"""AWS Bedrock document processing pipeline with LOCO v0.3 policy enforcement.

8 agents across 4 roles sharing Bedrock throughput quotas.
LOCO handles scheduling + budget + access control + rate limiting.
No API keys needed -- uses simulated LLM calls.

Usage:
    pip install -e .
    LOCO_LOG=pretty python run_mock.py
    python run_mock.py --capacity 1          # heavy contention
    python run_mock.py --rate-limit 5        # tight rate limits
"""

from __future__ import annotations

import argparse
import asyncio
import random

from loco import PolicyViolationError, SecurityLabel, Task
from loco.budget import BudgetExceededError

from bedrock_agents.agents import DOCUMENTS, ROLES
from bedrock_agents.scheduler import create_scheduler

# Module-level scheduler reference, set in main()
_scheduler = None


async def simulate_llm(delay_min: float = 0.02, delay_max: float = 0.08):
    """Simulate Bedrock InvokeModel latency."""
    await asyncio.sleep(random.uniform(delay_min, delay_max))


async def run_agent(agent_id: str, weight: float, **sim_kwargs):
    """Submit task, acquire resource, run simulated LLM, serve task."""
    await _scheduler.submit_task(agent_id, Task(weight=weight))
    async with _scheduler.acquire(agent_id):
        _scheduler.get_agent(agent_id).serve_oldest_task()
        await simulate_llm(**sim_kwargs)


async def process_document(
    doc: dict,
    doc_idx: int,
) -> dict:
    """Process one document through the intake -> analyst -> reviewer pipeline."""

    doc_id = doc["id"]
    priority = doc["priority"]
    needs_review = priority in ("critical", "high")

    # Determine security labels based on doc type
    if doc["type"] in ("suspicious_activity", "compliance_audit"):
        data_label = SecurityLabel.CONFIDENTIAL
    else:
        data_label = SecurityLabel.INTERNAL

    # Step 1: Intake classifies the document (Haiku -- cheap)
    intake_id = f"intake-{doc_idx % 3}"
    try:
        await run_agent(intake_id, weight=1.0)
    except PolicyViolationError as e:
        return {"doc": doc_id, "status": "POLICY_BLOCKED", "stage": "intake", "policy": e.policy_name, "priority": priority}

    # Step 2: Analyst extracts entities and details (Sonnet -- medium)
    analyst_id = f"analyst-{doc_idx % 2}"
    try:
        await run_agent(analyst_id, weight=2.0)
    except PolicyViolationError as e:
        return {"doc": doc_id, "status": "POLICY_BLOCKED", "stage": "analyst", "policy": e.policy_name, "priority": priority}

    # Step 3: Critical/high docs go to compliance reviewer (Opus -- expensive)
    if needs_review:
        try:
            await run_agent("reviewer", weight=5.0, delay_min=0.05, delay_max=0.15)
        except PolicyViolationError as e:
            return {"doc": doc_id, "status": "POLICY_BLOCKED", "stage": "reviewer", "policy": e.policy_name, "priority": priority}

        return {
            "doc": doc_id,
            "status": "REVIEWED",
            "pipeline": f"{intake_id} -> {analyst_id} -> reviewer",
            "priority": priority,
            "label": data_label.value,
        }

    # Step 4: Low/medium docs get a summary (Haiku -- cheap)
    summarizer_id = f"summarizer-{doc_idx % 2}"
    try:
        await run_agent(summarizer_id, weight=1.0)
    except PolicyViolationError as e:
        return {"doc": doc_id, "status": "POLICY_BLOCKED", "stage": "summarizer", "policy": e.policy_name, "priority": priority}

    return {
        "doc": doc_id,
        "status": "CLASSIFIED",
        "pipeline": f"{intake_id} -> {analyst_id} -> {summarizer_id}",
        "priority": priority,
        "label": data_label.value,
    }


async def main(capacity: int = 3, rate_limit: float = 20.0):
    global _scheduler
    scheduler, enforcer = create_scheduler(
        capacity=capacity,
        rate_limit=rate_limit,
    )
    _scheduler = scheduler
    budget = scheduler.budget

    # Header
    agent_count = sum(r.count for r in ROLES)
    print("LOCO-Bedrock Document Processing Pipeline")
    print(f"Bedrock throughput slots: {capacity}")
    print(f"Agents: {agent_count} | Documents: {len(DOCUMENTS)} | Rate limit: {rate_limit}/min")
    print()

    # Fleet summary
    print("Fleet:")
    for role in ROLES:
        budget_str = f"${role.budget:.0f}" if role.budget else "uncapped"
        label_str = role.label
        print(f"  {role.role:<14} x{role.count}  model={role.model_id:<24} weight={role.weight}  budget={budget_str:<8} label={label_str}")

    # Policy summary
    print(f"\nPolicies: {len(enforcer)} active")
    for name, info in enforcer.summary().items():
        print(f"  [{name}]  {info.get('type', name)}")
    print(f"\n{'='*78}\n")

    # Process all documents concurrently
    tasks = [
        process_document(doc, i)
        for i, doc in enumerate(DOCUMENTS)
    ]
    results = await asyncio.gather(*tasks)

    # Document results
    print("Document Processing:")
    reviewed = 0
    classified = 0
    blocked = 0
    for r in results:
        doc = r["doc"]
        status = r["status"]
        priority = r.get("priority", "")
        pipeline = r.get("pipeline", "")
        label = r.get("label", "")
        policy = r.get("policy", "")
        stage = r.get("stage", "")

        if status == "POLICY_BLOCKED":
            blocked += 1
            print(f"  {doc}  [{priority:>8}]  BLOCKED by {policy} at {stage}")
        else:
            if status == "REVIEWED":
                reviewed += 1
            else:
                classified += 1
            print(f"  {doc}  [{priority:>8}]  {status:<12} [{label}]  {pipeline}")

    # Cost governance dashboard
    print(f"\n{'='*78}")
    print("Cost Governance Dashboard")
    print(f"{'='*78}\n")

    print(f"{'Role':<14} {'Agents':>6} {'Model':>24} {'Spend':>8} {'Budget':>8} {'Remaining':>10} {'Status':>10}")
    print(f"{'-'*14} {'-'*6} {'-'*24} {'-'*8} {'-'*8} {'-'*10} {'-'*10}")

    total_spend = 0.0
    total_budget = 0.0

    for role in ROLES:
        role_spend = 0.0
        role_exceeded = False

        for i in range(role.count):
            agent_id = f"{role.role}-{i}" if role.count > 1 else role.role
            spent = budget.spent(agent_id)
            role_spend += spent
            if role.budget is not None:
                remaining = budget.remaining(agent_id)
                if remaining is not None and remaining <= 0:
                    role_exceeded = True

        budget_str = f"${role.budget:.0f}" if role.budget else "  --"
        remaining_total = (role.budget * role.count - role_spend) if role.budget else None
        remaining_str = f"${remaining_total:.1f}" if remaining_total is not None else "  --"
        status = "EXCEEDED" if role_exceeded else "OK"

        if role.budget:
            total_budget += role.budget * role.count
        total_spend += role_spend

        print(f"{role.role:<14} {role.count:>6} {role.model_id:>24} ${role_spend:>7.1f} {budget_str:>8} {remaining_str:>10} {status:>10}")

    print(f"\nSummary:")
    print(f"  Documents:  {reviewed} reviewed, {classified} classified, {blocked} blocked")
    print(f"  Spend:      ${total_spend:.1f} / ${total_budget:.1f} budget pool")
    print(f"  Alpha:      {scheduler.alpha:.3f}")
    print(f"  Ticks:      {scheduler.logical_tick}")

    # Budget alerts
    alerts = budget.alerts
    if alerts:
        print(f"\n  Budget alerts ({len(alerts)}):")
        for a in alerts[:5]:
            print(f"    {a['agent_id']}: spend=${a['current']:.1f} + task=${a['task_cost']:.1f} > limit=${a['limit']:.1f} [{a['action']}]")
        if len(alerts) > 5:
            print(f"    ... and {len(alerts) - 5} more")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LOCO-Bedrock Document Pipeline Demo")
    parser.add_argument("--capacity", type=int, default=3,
                        help="Bedrock concurrent slots (default: 3)")
    parser.add_argument("--rate-limit", type=float, default=20.0,
                        help="Max requests/min per agent (default: 20)")
    args = parser.parse_args()
    asyncio.run(main(capacity=args.capacity, rate_limit=args.rate_limit))
