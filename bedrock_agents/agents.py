"""AWS Bedrock agent definitions for a document processing pipeline.

Three model tiers sharing Bedrock throughput quotas:
- Intake: Claude Haiku for fast document classification (cheap)
- Analyst: Claude Sonnet for detailed extraction and analysis (medium)
- Reviewer: Claude Opus for compliance review and sign-off (expensive)

The pipeline processes financial documents through classification -> extraction
-> compliance review, with LOCO managing model-tier cost routing and policy
enforcement.
"""

from __future__ import annotations

from dataclasses import dataclass

from loco.labels import SecurityLabel


@dataclass
class AgentRole:
    """Defines a Bedrock agent role and its cost profile."""

    role: str
    model_id: str
    weight: float
    budget: float | None  # None = uncapped
    count: int
    description: str
    label: str = "internal"  # security label for data processed


# Agent fleet definition -- multi-model Bedrock pipeline
ROLES = [
    AgentRole(
        role="intake",
        model_id="anthropic.claude-haiku",
        weight=1.0,
        budget=30.0,
        count=3,
        description="Fast document classification and routing",
        label="internal",
    ),
    AgentRole(
        role="analyst",
        model_id="anthropic.claude-sonnet",
        weight=2.0,
        budget=40.0,
        count=2,
        description="Detailed extraction and entity recognition",
        label="internal",
    ),
    AgentRole(
        role="reviewer",
        model_id="anthropic.claude-opus",
        weight=5.0,
        budget=25.0,
        count=1,
        description="Compliance review and final sign-off",
        label="confidential",
    ),
    AgentRole(
        role="summarizer",
        model_id="anthropic.claude-haiku",
        weight=1.0,
        budget=None,  # uncapped -- cheap model
        count=2,
        description="Generate executive summaries",
        label="internal",
    ),
]


# Documents to process
DOCUMENTS = [
    {"id": "DOC-001", "type": "loan_application", "priority": "high", "detail": "Commercial loan $2.5M from Acme Corp, requires full compliance review"},
    {"id": "DOC-002", "type": "wire_transfer", "priority": "critical", "detail": "International wire $500K to new beneficiary in Singapore"},
    {"id": "DOC-003", "type": "account_opening", "priority": "medium", "detail": "New corporate account for startup, standard KYC"},
    {"id": "DOC-004", "type": "wire_transfer", "priority": "critical", "detail": "Domestic wire $1.2M flagged by pattern matching"},
    {"id": "DOC-005", "type": "tax_filing", "priority": "low", "detail": "Quarterly tax report, automated processing"},
    {"id": "DOC-006", "type": "loan_application", "priority": "high", "detail": "Mortgage refinance $800K, existing customer"},
    {"id": "DOC-007", "type": "suspicious_activity", "priority": "critical", "detail": "SAR filing: structured deposits below $10K threshold"},
    {"id": "DOC-008", "type": "account_opening", "priority": "medium", "detail": "Trust account for estate planning, enhanced due diligence"},
    {"id": "DOC-009", "type": "wire_transfer", "priority": "critical", "detail": "SWIFT transfer to jurisdiction on watch list"},
    {"id": "DOC-010", "type": "compliance_audit", "priority": "high", "detail": "Quarterly BSA/AML compliance audit for branch operations"},
    {"id": "DOC-011", "type": "tax_filing", "priority": "low", "detail": "Annual 1099 generation for investment accounts"},
    {"id": "DOC-012", "type": "suspicious_activity", "priority": "critical", "detail": "SAR: rapid-fire transactions from dormant account"},
    {"id": "DOC-013", "type": "loan_application", "priority": "medium", "detail": "SBA loan $150K for restaurant expansion"},
    {"id": "DOC-014", "type": "wire_transfer", "priority": "high", "detail": "Bulk payroll wire $3.8M, monthly recurring"},
    {"id": "DOC-015", "type": "compliance_audit", "priority": "critical", "detail": "OFAC screening match on beneficiary name"},
]
