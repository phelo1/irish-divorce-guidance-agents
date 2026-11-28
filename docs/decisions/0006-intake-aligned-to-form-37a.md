# 0006. Intake aligned to Form 37A (S.I. No. 516 of 2026)

Status: accepted

## Context
From 23 November 2026 the Circuit Court Rules (Family Law) 2026 (S.I. No. 516 of 2026) introduce a new Affidavit of Means (Form 37A) with sections A-G.
The published rules include the form's text; the courts.ie PDF itself is not collected (robots.txt).

## Decision
`idg/form37a.py` models sections B (income and expenses lines, per week), C (assets), D (pensions: name, type, reckonable service, normal pensionable age),
E (debts) and F (dependents) from the S.I. text. Sections A (office use) and G (jurat before a solicitor or commissioner) are never drafted.
The drafter fills only what the narrative supports, converts amounts to euro per week, never invents a value, and emits a question for every required field it could not fill.

## Consequences
Output is a draft for the user and their solicitor to check, not an affidavit. Extraction is rule-based and wording-sensitive; see `reports/*-intake.md` for measured recall, precision and failures.
