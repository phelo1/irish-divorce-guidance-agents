# Law-QA retrieval through the Researcher agent (2026-11-28)

Backend: `full:eval` (29,379 passages in the index). 60 questions, top-5, scored by `evals/score.py`
(= `idg/scoring.py`, the Version A scorer: section-level citation recall@5, exact sub-section match, case recall,
hallucinated citations). Run: `python evals/run_evals.py lawqa --backend full`.

| Metric | Value |
|---|---|
| Statute/rule citation recall@5 | 0.667 |
| Exact sub-section match@5 | 0.65 |
| Exact sub-section match@1 | 0.367 |
| Case (neutral citation) recall@5 | 0.294 |
| Hallucinated citations | 0/273 |

## Leakage check (TEST judgments)

- Judgment passages in the index that belong to the 34 TEST disputes (or cite a TEST judgment): **0** of 3,179 excluded ids present in this index.
- Excluded passages returned for any of the 60 questions: **0**.
- This is the Version A `eval` variant: all 45 judgments of the 34 TEST disputes and 3 passages citing them were removed before indexing.

## Recall by category (section-level, questions with statute gold)

| Category | n | recall@5 |
|---|---|---|
| ancillary_orders | 6 | 1.00 |
| children | 1 | 0.00 |
| conduct | 3 | 0.67 |
| court_rules | 2 | 0.50 |
| divorce_effect | 1 | 1.00 |
| divorce_grounds | 3 | 0.33 |
| enforcement | 1 | 0.00 |
| family_home | 6 | 0.75 |
| inheritance | 2 | 1.00 |
| js_grounds | 1 | 1.00 |
| jurisdiction | 3 | 0.00 |
| maintenance | 3 | 0.67 |
| non_disclosure | 1 | 0.00 |
| pensions | 4 | 0.88 |
| prior_agreement | 2 | 0.00 |
| procedure | 4 | 1.00 |
| proper_provision | 9 | 0.61 |
| property | 1 | 1.00 |
| succession | 2 | 1.00 |
| tax | 3 | 0.83 |
| variation | 2 | 0.50 |

Notes. The expansions and the 2-statute minimum in the retriever were tuned while looking at this question set (see the Version A write-up), so the numbers are optimistic. There is no separate held-out law-QA set.
Elapsed 2s.
