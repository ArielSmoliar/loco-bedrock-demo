# loco-bedrock-demo

AWS Bedrock document processing pipeline scheduled by [LOCO-Agent](https://github.com/ArielSmoliar/loco-agent) with v0.3 policy enforcement.

**8 agents across 4 roles** share Bedrock throughput quotas. LOCO handles scheduling, budget enforcement, access control (security labels), and rate limiting -- all through a single PolicyEnforcer.

## The Pipeline

```
intake (Haiku)  -->  analyst (Sonnet)  -->  reviewer (Opus)    [critical/high docs]
                                       -->  summarizer (Haiku) [medium/low docs]
```

| Role | Model | Weight | Budget | Label Access |
|------|-------|--------|--------|-------------|
| intake x3 | Claude Haiku | 1.0 | $30/agent | public, internal |
| analyst x2 | Claude Sonnet | 2.0 | $40/agent | public, internal |
| reviewer x1 | Claude Opus | 5.0 | $25 | all (incl. confidential) |
| summarizer x2 | Claude Haiku | 1.0 | uncapped | public, internal |

## v0.3 Policy Enforcement

Three policies compose in a single enforcer:

```python
enforcer = PolicyEnforcer([
    BudgetPolicy(on_exceeded="reject"),       # per-agent spend limits
    AccessPolicy(rules={...}),                 # label-based access control
    RatePolicy(limits={...}, period=60.0),     # per-agent rate limits
])
```

- **BudgetPolicy** -- reviewer has tight $25 budget for expensive Opus calls
- **AccessPolicy** -- only reviewer can process `confidential` documents (SARs, audits)
- **RatePolicy** -- prevents any agent from monopolizing the throughput quota

## Run (no API keys needed)

```bash
pip install -e .
LOCO_LOG=pretty python run_mock.py
```

### Options

```bash
python run_mock.py --capacity 1          # heavy contention (1 Bedrock slot)
python run_mock.py --rate-limit 5        # tight rate limits (5 req/min/agent)
```

## Sample Output

```
LOCO-Bedrock Document Processing Pipeline
Bedrock throughput slots: 3
Agents: 8 | Documents: 15 | Rate limit: 20.0/min

Fleet:
  intake         x3  model=anthropic.claude-haiku      weight=1.0  budget=$30     label=internal
  analyst        x2  model=anthropic.claude-sonnet      weight=2.0  budget=$40     label=internal
  reviewer       x1  model=anthropic.claude-opus        weight=5.0  budget=$25     label=confidential
  summarizer     x2  model=anthropic.claude-haiku       weight=1.0  budget=uncapped label=internal

Policies: 3 active
  [budget]  BudgetPolicy
  [access]  AccessPolicy
  [rate]    RatePolicy
```

## Live Bedrock (optional)

```bash
pip install -e ".[live]"
# Set AWS credentials (AWS_PROFILE, AWS_REGION, etc.)
# Then modify run_mock.py to call boto3 instead of simulate_llm()
```

## Links

- [LOCO-Agent](https://github.com/ArielSmoliar/loco-agent) -- the scheduling layer
- [Policy Engine docs](https://arielsmoliar.github.io/loco-agent/concepts/policies/) -- how policies compose
- [loco-adk-demo](https://github.com/ArielSmoliar/loco-adk-demo) -- Google ADK demo
- [loco-autogen-demo](https://github.com/ArielSmoliar/loco-autogen-demo) -- AutoGen demo
