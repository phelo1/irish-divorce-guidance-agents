# 0001. Build on the Version A retrieval index

Status: accepted (2026-11-28)

## Context
Version A (retrieval with citations over Irish statutes, court rules, guidance and 549 published judgments) already scores
law-QA recall@5 0.667 with 0 hallucinated citations on the TEST-excluded index. Rebuilding retrieval would add nothing to the agent design.

## Decision
Keep Version A's tokenizer, query expansion, hybrid ranking, pinpointing and scorer. Publish only what the re-use terms allow:
statute and court-rule passages (1,781) with source URLs. The judgment-bearing full index stays local; `Researcher(mode="full")` wraps it through `IDG_TOOL_DIR`.

## Consequences
CI and a fresh clone run on the public statute/rule index (BM25). Numbers on the full index are reproducible only by someone with the local corpus,
so the repo ships the reports, the prediction files, the question set and the excluded-id list that let a reader audit them.
