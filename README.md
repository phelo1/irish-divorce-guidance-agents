# Irish divorce guidance agents

A small multi-agent pipeline that answers Irish family-law questions **with citations that can be checked**, and drafts
the new **Form 37A Affidavit of Means** from a person's own account, asking for whatever is missing. It is built on a retrieval
library of Irish statutes, court rules and published judgments (Version A of the Irish Divorce Outcome Tool).

It gives general information, **not legal advice**, does not predict outcomes, and does not comment on or rank judges.

```
user question + facts
      |
 Orchestrator ──► Intake drafter ──► Form 37A draft + questions for missing fields
      |
      ├──► Researcher (MCP server: search_law, get_passage, cite) ──► passages
      |
      ├──► Answer drafter ──► draft with [n] markers
      |
      └──► Reviewer ──► approve | revise (one send-back) | withhold
                              every step -> JSONL trace
```

Full diagram (Mermaid) and agent table: [docs/architecture.md](docs/architecture.md).

## What each agent does

| Agent | What it does | Model |
|---|---|---|
| **Orchestrator** `idg/orchestrator.py` | Routes the case, logs every step as JSONL, allows exactly one send-back, then approves or withholds | none |
| **Researcher** `idg/researcher.py`, `idg/mcp_server.py` | MCP server with `search_law`, `get_passage`, `cite` over the hybrid index. Judgments only as capped, attributed extracts | none |
| **Intake drafter** `idg/intake.py` | Free-text facts to Form 37A sections B-F (euro per week), plus one question per missing required field. Never invents a value | none (rules) |
| **Reviewer** `idg/reviewer.py` | Every claim must map to a cited passage; flags missing/dangling markers, citations not in the corpus, numbers absent from the source, thin support, directive advice, outcome guarantees, judge profiling, tax/immigration advice | none (rules) |
| Answer drafter `idg/drafter.py` | Extractive by default (quotes the best sentence of each passage). Optional LLM via `IDG_LLM_BASE_URL` | optional |

## Run it

```bash
pip install -r requirements.txt
python -m idg.orchestrator \
  --question "How long must spouses have lived apart before the court can grant a divorce?" \
  --facts "I am the respondent. I earn 2,800 euro a month net. I pay 1,100 euro a month mortgage. We have two children aged 9 and 12."
# add --transport mcp to go through the real MCP stdio server, --fault advice to watch the reviewer send a bad draft back
python -m idg.mcp_server          # serve the researcher to any MCP client
python -m pytest -q               # 21 tests, offline, about 10 s
python evals/run_evals.py all     # all evals on the public index, writes reports/
```

A real run (MCP transport, an injected "you should refuse the offer" defect that the reviewer sends back once):
[docs/sample-run.json](docs/sample-run.json) and its trace [docs/sample-trace.jsonl](docs/sample-trace.jsonl)
(`start, route, drafted, mcp_call:search_law x2, draft, review(revise), send_back, draft, review(approve), finish`).

No network, no LLM and no paid API is needed. Set `IDG_LLM_BASE_URL` (+ `IDG_LLM_MODEL`) to use any OpenAI-compatible endpoint for drafting.

## Results (2026-11-28, all reproducible with the commands above)

Reports: [`reports/`](reports/). These are small, author-built evals; read the limits in each report.

| Eval | Result |
|---|---|
| Law-QA retrieval through the Researcher, **TEST-excluded** full index (60 questions) | statute/rule recall@5 **0.667**, exact sub-section@5 0.65, case recall@5 0.29, **0/273 hallucinated citations**. Reproduces the Version A numbers exactly. [report](reports/2026-11-28-lawqa-full-eval.md) |
| Leakage check | 0 of 3,179 excluded passages (45 TEST judgments + 3 citing passages) in the index or in any result |
| Same questions on the public statutes-and-rules index (CI) | recall@5 0.775 (not comparable: no judgments compete for the top 5). [report](reports/2026-11-28-lawqa-public.md) |
| **Held-out** law-QA (39 new questions, written after retrieval tuning and never used to tune), public index | statute/rule recall@5 **0.573**, exact sub-section@5 0.59, @1 0.385, 0/195 hallucinated. Same index scored 0.775 on the tuned 60, so about 20 points of that was tuning; this is the unbiased number. Weak areas: family home (0.25), children (0.50), domestic violence (0.50). [report](reports/2026-11-29-lawqa-public-heldout.md) |
| Citation faithfulness, 60 end-to-end answers | markers resolve 240/240, quotes verbatim 240/240, 0 hallucinated citations. **By construction** for the extractive drafter; an integrity check, not a claim about LLM drafters. [report](reports/2026-11-28-faithfulness-public.md) |
| Reviewer on 553 seeded defects (10 types) | 552/553 flagged, 0/60 false positives on clean drafts. [report](reports/2026-11-28-reviewer-public.md) |
| Reviewer on paraphrased defects that avoid its trigger words | 0-23% flagged: **the rules miss reworded advice**. This is the honest weak spot and the reason for ADR 0004. |
| Intake, 14 invented narratives | field recall 87.2%, precision 94.0%, asks for 96.6% of what is missing (first run, before fixing extractor bugs the eval exposed: 80.6% / 93.5% / 86.7%) |

## What is and is not in this repo

- In: code, tests, CI, ADRs, evals and reports; 1,781 statute and court-rule passages with source URLs (Law Reform Commission revised Acts, Irish Statute Book, S.I. 516/2026); the manifest of 549 judgments (neutral citation, title, URL, label); 60 law questions with gold citations; the ids removed for the TEST split.
- **Not in: any judgment text**, the judgment index, embeddings or model weights. The Courts Service allows re-use with attribution, extracts marked as extracts, and robots restrictions applied when reproducing, and `judgments.courts.ie` disallows crawling, so the judgments stay with whoever fetched them.
- The full backend (`IDG_BACKEND=full IDG_TOOL_DIR=/path/to/version-a/tool`) adds judgments and dense retrieval for people who have built the corpus themselves.
- Cases are split by **dispute**, not by judgment: 34 TEST and 81 TRAIN disputes; TEST judgments are removed from the eval index.

## Known limits

- Public retrieval is BM25 over statutes and rules only: it often ranks the right Act but the wrong subsection, and the LRC "revised Act" text is an administrative consolidation, not the official text.
- The offline answer is a list of quotations. Readable summaries need an LLM drafter, which this repo supports but did not evaluate.
- Reviewer and intake evals were written by the same author as the code. Regression guards, not generalisation estimates.
- Outcome prediction is out of scope: the earlier outcome estimator did not beat a constant baseline.
- Not legal advice. Check current law and speak to a solicitor, the Legal Aid Board or a mediator.

## Layout

```
idg/            orchestrator, researcher (+ MCP server/client), intake, drafter, reviewer, retrieval, scoring, trace
data/public/    statute + rule passages, judgment manifest (no judgment text)
evals/          run_evals.py, score.py, questions, narratives, excluded ids, predictions
reports/        dated markdown + JSON eval reports
docs/           architecture, eval plan, decisions/ (ADRs 0001-0007), sample run and trace
tests/          pytest suite (offline)
```

Licence: Apache-2.0 for the code; see [NOTICE](NOTICE) for the data's own terms.
