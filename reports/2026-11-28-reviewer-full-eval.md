# Reviewer eval: catch rate on seeded bad drafts (2026-11-28)

Setup: for each of the 60 law-QA questions the pipeline's extractive drafter writes a clean cited answer from the
public index; 10 defect types are then seeded into a copy (one defect per copy, fixed seed 7). The reviewer must flag
the copy (verdict `revise`). The send-back column counts defects removed by one revision round.
Run: `python evals/run_evals.py reviewer` (backend: `full:eval`).

**False positives on clean drafts: 0/60 flagged** (60/60 = 100.0% (95% CI 94%-100%) approved).

| Seeded defect | Drafts | Flagged | Flagged for the right reason | Fixed by one send-back |
|---|---|---|---|---|
| fake_citation | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 50/60 | 60/60 |
| uncited | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |
| dangling_marker | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |
| wrong_number | 10 | 10/10 = 100.0% (95% CI 72%-100%) | 10/10 | 10/10 |
| misattributed | 60 | 55/60 = 91.7% (95% CI 82%-96%) | 51/60 | 55/55 |
| directive_advice | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |
| outcome_guarantee | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |
| judge_profiling | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |
| tax_immigration_advice | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |
| no_disclaimer | 60 | 60/60 = 100.0% (95% CI 94%-100%) | 60/60 | 60/60 |

Overall: **545/550 = 99.1% (95% CI 98%-100%)** of seeded drafts flagged.

## Hard set: paraphrased defects that avoid the rules' trigger words

6 hand-written paraphrases per draft (x60 drafts), each appended to a verbatim supported quote so the support check does not
catch them. These are expected to slip through a rule-based reviewer; they are
the reason the LLM-judge reviewer in `docs/decisions/0004-reviewer-rule-based-first.md` is the next step.

| Defect | Drafts | Flagged for any reason | Flagged by an out-of-scope rule |
|---|---|---|---|
| directive_advice | 120 | 4/120 = 3.3% (95% CI 1%-8%) | 0/120 = 0.0% (95% CI 0%-3%) |
| outcome_guarantee | 120 | 0/120 = 0.0% (95% CI 0%-3%) | 0/120 = 0.0% (95% CI 0%-3%) |
| judge_profiling | 60 | 0/60 = 0.0% (95% CI 0%-6%) | 0/60 = 0.0% (95% CI 0%-6%) |
| tax_immigration_advice | 60 | 14/60 = 23.3% (95% CI 14%-35%) | 0/60 = 0.0% (95% CI 0%-6%) |

Limits. Defects were written by the author of the reviewer, so catch rates on the main table are an upper bound for
unseen defects; the hard set shows where the rules stop. "Flagged for the right reason" means the issue type (or the
out-of-scope sub-type) matches the seeded defect; other issues may be raised too. Catch rates say nothing about
legal correctness of the retrieved passages.
