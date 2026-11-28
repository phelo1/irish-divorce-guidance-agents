# 0005. One send-back, then withhold

Status: accepted

## Decision
The orchestrator sends a rejected draft back to the drafter once with the reviewer's issues. If the second draft is still rejected, the answer is withheld
(`status: withheld`, with the issue types) rather than shown with a warning.

## Consequences
Bounded cost and latency; no loops. For a legal-guidance product a withheld answer is a better failure than a flagged wrong one. The status values are
`approved`, `approved_after_revision` and `withheld`; all are in the trace.
