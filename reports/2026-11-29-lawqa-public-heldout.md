# Law-QA retrieval through the Researcher agent (2026-11-29)

Backend: `public` (1,781 passages in the index). 39 questions, top-5, scored by `evals/score.py`
(= `idg/scoring.py`, the Version A scorer: section-level citation recall@5, exact sub-section match, case recall,
hallucinated citations). Run: `python evals/run_evals.py lawqa --backend public`.

| Metric | Value |
|---|---|
| Statute/rule citation recall@5 | 0.573 |
| Exact sub-section match@5 | 0.59 |
| Exact sub-section match@1 | 0.385 |
| Case (neutral citation) recall@5 | None |
| Hallucinated citations | 0/195 |

## Leakage check (TEST judgments)

- Judgment passages in the index that belong to the 34 TEST disputes (or cite a TEST judgment): **0** of 3,179 excluded ids present in this index.
- Excluded passages returned for any of the 39 questions: **0**.
- The public index holds statutes and court rules only, so it cannot contain a judgment at all.

## Recall by category (section-level, questions with statute gold)

| Category | n | recall@5 |
|---|---|---|
| ancillary_orders | 4 | 0.75 |
| children | 6 | 0.50 |
| domestic_violence | 4 | 0.50 |
| enforcement | 2 | 1.00 |
| family_home | 4 | 0.25 |
| inheritance | 1 | 1.00 |
| js_grounds | 4 | 0.25 |
| jurisdiction | 1 | 1.00 |
| pensions | 1 | 1.00 |
| procedure | 4 | 0.75 |
| succession | 3 | 0.44 |
| tax | 5 | 0.60 |

Notes. The public backend is BM25-only over statutes and rules; judgments and dense embeddings need the full local index, so case recall is 0 by design. Statute recall here is NOT comparable with the full-index figure: with no judgments in the pool, none of the top-5 slots is spent on case law (the full retriever reserves one for a judgment).
Elapsed 0s.
