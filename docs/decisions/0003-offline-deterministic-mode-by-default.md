# 0003. Deterministic offline mode by default; LLM optional

Status: accepted

## Decision
No agent calls a model unless `IDG_LLM_BASE_URL` (any OpenAI-compatible endpoint) is set. The default drafter is extractive: every sentence is copied from
a retrieved passage with its `[n]` marker. Intake and review are rule-based. No paid API is configured anywhere.

## Consequences
CI is free and reproducible; traces are comparable run to run. The cost is that offline answers read like a list of quotations, and faithfulness of the
offline drafter is high by construction, so the eval reports say so. LLM drafting is a switch, not a rewrite: the reviewer and orchestrator are unchanged.
