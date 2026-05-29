"""LOCO scheduling layer with v0.3 policy enforcement for the Bedrock pipeline.

Demonstrates PolicyEnforcer with three policies:
- BudgetPolicy: per-agent spend limits
- AccessPolicy: security label enforcement (reviewer sees confidential, others don't)
- RatePolicy: per-agent request rate limits (prevent noisy neighbors)
"""

from __future__ import annotations

import logging
import os

from loco import (
    AccessPolicy,
    Agent,
    AsyncLOCOScheduler,
    BudgetPolicy,
    PolicyEnforcer,
    RatePolicy,
    SharedResource,
)

from bedrock_agents.agents import ROLES


def create_scheduler(
    capacity: int = 3,
    rate_limit: float = 20.0,
) -> tuple[AsyncLOCOScheduler, PolicyEnforcer]:
    """Create LOCO scheduler with v0.3 policy enforcement.

    Args:
        capacity: Bedrock throughput quota slots (simulates RPM limit).
        rate_limit: Max requests per minute per agent.

    Returns:
        Tuple of (scheduler, enforcer).
    """
    # Build agent list
    agents = []
    for role in ROLES:
        for i in range(role.count):
            agent_id = f"{role.role}-{i}" if role.count > 1 else role.role
            agents.append(Agent(agent_id=agent_id, agent_type=role.role))

    # Build policies
    budget = BudgetPolicy(on_exceeded="reject")
    for role in ROLES:
        for i in range(role.count):
            agent_id = f"{role.role}-{i}" if role.count > 1 else role.role
            if role.budget is not None:
                budget.set_limit(agent_id, role.budget)

    # Access control: only reviewer agents can process confidential data
    access = AccessPolicy(rules={
        **{
            f"intake-{i}": {"labels": ["public", "internal"]}
            for i in range(3)
        },
        **{
            f"analyst-{i}": {"labels": ["public", "internal"]}
            for i in range(2)
        },
        **{
            f"summarizer-{i}": {"labels": ["public", "internal"]}
            for i in range(2)
        },
        # reviewer has no rule -> open by default -> can see confidential
    })

    # Rate limits: prevent any single agent from monopolizing throughput
    rate_limits = {}
    for role in ROLES:
        for i in range(role.count):
            agent_id = f"{role.role}-{i}" if role.count > 1 else role.role
            rate_limits[agent_id] = rate_limit
    rate = RatePolicy(limits=rate_limits, period=60.0)

    enforcer = PolicyEnforcer([budget, access, rate])

    resource = SharedResource("bedrock_api", capacity=capacity)
    scheduler = AsyncLOCOScheduler(
        agents=agents,
        resource=resource,
        enforcer=enforcer,
    )
    # Expose budget for dashboard access
    scheduler.budget = budget

    # Logging control
    if not os.environ.get("LOCO_LOG"):
        logging.getLogger("loco.scheduler").setLevel(logging.ERROR)

    return scheduler, enforcer
