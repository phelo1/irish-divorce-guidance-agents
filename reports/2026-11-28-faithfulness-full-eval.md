# Citation faithfulness of end-to-end answers (2026-11-28)

Setup: the full pipeline (research -> draft -> review, with one allowed send-back) answers the 60 law-QA questions on
backend `full:eval` in offline mode (extractive drafter, no LLM). Faithfulness is re-computed independently of the
reviewer: do the [n] markers point at retrieved passages, are quoted spans verbatim substrings of the cited passage,
and does every legal citation in the answer exist in the corpus index (`idg/scoring.py`, the Version A scorer).

| Metric | Result |
|---|---|
| Pipeline status | {'approved': 60} |
| Claim sentences whose markers resolve to retrieved passages | 240/240 = 100.0% (95% CI 98%-100%) |
| Quoted spans that are verbatim in the cited passage | 240/240 = 100.0% (95% CI 98%-100%) |
| Legal citations in answers not in the corpus (hallucinated) | 0/215 |
| Answers carrying the not-legal-advice statement | 60/60 = 100.0% (95% CI 94%-100%) |

Important caveat: the offline drafter only copies sentences out of retrieved passages, so near-perfect faithfulness is
expected **by construction**. This table is a pipeline integrity check (it would catch a broken marker mapping,
a stale index or a reviewer regression), not evidence about an LLM drafter. To measure an LLM drafter, set
`IDG_LLM_BASE_URL` / `IDG_LLM_MODEL` and re-run this command; the reviewer's seeded-defect results
(`reports/*-reviewer.md`) show what it can and cannot catch. Not run in this report: no LLM was used.
