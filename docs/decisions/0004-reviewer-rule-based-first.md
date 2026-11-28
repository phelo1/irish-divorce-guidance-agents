# 0004. Reviewer: deterministic checks first, LLM judge second

Status: accepted; LLM judge not built

## Decision
The reviewer checks, per claim: a citation marker exists and points at a retrieved passage; every legal citation exists in the corpus index and appears in the cited
passage(s); numbers and periods in the claim appear in the cited text; enough of the claim's content words appear in the cited text; no directive advice, outcome
guarantees, judge profiling or tax/immigration advice; the not-legal-advice statement is present.

## Consequences
Cheap, explainable, testable (every issue has a type and a sentence index). `reports/*-reviewer-*.md` shows it catches ~all seeded defects, and also shows the weakness:
paraphrased out-of-scope advice that quotes a supported passage mostly passes. The next step is an LLM judge for scope and semantic support, evaluated on the same seeded set
plus the hard set, and kept only if it beats the rules.
