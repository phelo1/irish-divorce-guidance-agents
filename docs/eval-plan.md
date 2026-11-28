# Eval plan

Everything below runs offline and deterministically (`python evals/run_evals.py all`). Reports are dated markdown plus JSON in `reports/`.

| # | Question | Method | Command | Report |
|---|---|---|---|---|
| 1 | Does retrieval through the Researcher find the right law, without leaking TEST judgments? | Version A `score.py` (section-level recall@5, exact sub-section match, case recall, hallucinated citations) over 60 law questions, on the index with the 34 TEST disputes removed; plus an explicit check that no excluded passage id is in the index or in any result | `lawqa --backend full --variant eval` (local), `lawqa --backend public` (CI) | `*-lawqa-*.md` |
| 2 | Are the pipeline's answers faithful to the cited sources? | Re-computed outside the reviewer: markers resolve, quoted spans verbatim in the cited passage, legal citations in the drafter's own words exist in the corpus | `faithfulness` | `*-faithfulness-*.md` |
| 3 | Does the reviewer catch bad drafts? | 553 seeded defects (10 types) on clean drafts; false positives on the clean drafts; a hard set of paraphrased defects that avoid trigger words | `reviewer` | `*-reviewer-*.md` |
| 4 | Does the intake drafter fill Form 37A and ask for what is missing? | 14 invented narratives with gold values: field recall/precision, ask-recall/precision | `intake` | `*-intake.md` |

## Splits and leakage

Cases are split by **dispute**, not by judgment (first-instance, appeal and follow-up judgments of one dispute stay together):
34 TEST disputes, 81 TRAIN. The `eval` index removes all 45 judgments of the TEST disputes (3,176 passages) and 3 passages that cite one by
neutral citation. `evals/data/excluded_chunk_ids.json` lists the removed ids; `tests/test_pipeline.py` checks that none is in the public index.

## Known weaknesses of this eval

- The law-QA retriever settings were tuned while looking at this question set, so recall is optimistic; there is no held-out set.
- The seeded-defect set and the intake narratives were written by the same author as the checkers. The hard set shows where that bites.
- Faithfulness of the offline drafter is near-perfect by construction (it quotes). Measuring an LLM drafter means setting `IDG_LLM_BASE_URL` and re-running `faithfulness`.
- No outcome prediction is attempted: Version A's outcome estimator did not beat a constant baseline (see the project history), so the pipeline gives law and process guidance only.
