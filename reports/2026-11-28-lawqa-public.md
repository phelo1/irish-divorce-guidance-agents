# Law-QA retrieval through the Researcher agent (2026-11-28)

Backend: `public` (1,781 passages in the index). 60 questions, top-5, scored by `evals/score.py`
(= `idg/scoring.py`, the Version A scorer: section-level citation recall@5, exact sub-section match, case recall,
hallucinated citations). Run: `python evals/run_evals.py lawqa --backend public`.

| Metric | Value |
|---|---|
| Statute/rule citation recall@5 | 0.775 |
| Exact sub-section match@5 | 0.75 |
| Exact sub-section match@1 | 0.4 |
| Case (neutral citation) recall@5 | 0.0 |
| Hallucinated citations | 0/302 |

## Leakage check (TEST judgments)

- Judgment passages in the index that belong to the 34 TEST disputes (or cite a TEST judgment): **0** of 3,179 excluded ids present in this index.
- Excluded passages returned for any of the 60 questions: **0**.
- The public index holds statutes and court rules only, so it cannot contain a judgment at all.

## Recall by category (section-level, questions with statute gold)

| Category | n | recall@5 |
|---|---|---|
| ancillary_orders | 6 | 1.00 |
| children | 1 | 1.00 |
| conduct | 3 | 0.67 |
| court_rules | 2 | 0.50 |
| divorce_effect | 1 | 0.00 |
| divorce_grounds | 3 | 1.00 |
| enforcement | 1 | 1.00 |
| family_home | 6 | 0.67 |
| inheritance | 2 | 1.00 |
| js_grounds | 1 | 0.00 |
| jurisdiction | 3 | 0.33 |
| maintenance | 3 | 1.00 |
| non_disclosure | 1 | 0.00 |
| pensions | 4 | 0.88 |
| prior_agreement | 2 | 0.50 |
| procedure | 4 | 1.00 |
| proper_provision | 9 | 0.89 |
| property | 1 | 1.00 |
| succession | 2 | 1.00 |
| tax | 3 | 1.00 |
| variation | 2 | 0.00 |

Notes. The public backend is BM25-only over statutes and rules; judgments and dense embeddings need the full local index, so case recall is 0 by design. Statute recall here is NOT comparable with the full-index figure: with no judgments in the pool, none of the top-5 slots is spent on case law (the full retriever reserves one for a judgment).
Elapsed 0s.
