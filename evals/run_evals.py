#!/usr/bin/env python3
"""Pipeline evals. Writes dated markdown + JSON into reports/.

  python evals/run_evals.py intake                 # Form 37A intake: field recall/precision, ask-recall
  python evals/run_evals.py reviewer               # reviewer catch rate on seeded bad drafts + false positives
  python evals/run_evals.py faithfulness           # citation faithfulness of end-to-end pipeline answers
  python evals/run_evals.py lawqa --backend public # retrieval via the Researcher + scoring (idg/scoring.py)
  python evals/run_evals.py lawqa --backend full   # same on the TEST-excluded Version A index (needs IDG_TOOL_DIR)
  python evals/run_evals.py all                    # everything runnable with the chosen backend

Offline and deterministic: no network, no LLM, no paid API. Seeds are fixed.
"""
import argparse, collections as C, datetime, json, os, random, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from idg import drafter, intake, reviewer, scoring as S
from idg.researcher import Researcher
from idg.orchestrator import run_case
from idg.trace import Trace

DATA = os.path.join(ROOT, "evals", "data")
REPORTS = os.path.join(ROOT, "reports")
TODAY = os.environ.get("IDG_REPORT_DATE") or datetime.date.today().isoformat()


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def wilson(k, n, z=1.96):
    if not n:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** .5) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))


def pct(k, n):
    return f"{k}/{n} = {k / n:.1%} (95% CI {wilson(k, n)[0]:.0%}-{wilson(k, n)[1]:.0%})" if n else "n/a"


def write_report(name, md, data):
    os.makedirs(REPORTS, exist_ok=True)
    base = os.path.join(REPORTS, f"{TODAY}-{name}")
    open(base + ".md", "w", encoding="utf-8").write(md)
    json.dump(data, open(base + ".json", "w"), indent=1, ensure_ascii=False)
    print(f"wrote {base}.md")


# ------------------------------------------------------------------------------------------ intake
def eval_intake():
    cases = jl(os.path.join(DATA, "intake_cases.jsonl"))
    tot = C.Counter(); rows = []
    for c in cases:
        out = intake.draft_intake(c["text"]); f = out["fields"]; g = c["gold"]
        r = C.Counter()
        # scalar / boolean fields
        for k in ("completed_by", "dependents"):
            if g.get(k) is not None:
                r["gold_fields"] += 1
                r["correct"] += f.get(k) == g[k]
            if f.get(k) is not None:
                r["extracted_fields"] += 1
                r["extracted_correct"] += f.get(k) == g.get(k)
        # per-line money (income, expenses): compare line by line, 1% tolerance
        for sec in ("income", "expenses"):
            gold = g.get(sec) or {}; got = f.get(sec) or {}
            for line, v in gold.items():
                r["gold_fields"] += 1
                r["correct"] += line in got and abs(got[line] - v) <= max(0.5, 0.01 * v)
            for line, v in got.items():
                r["extracted_fields"] += 1
                r["extracted_correct"] += line in gold and abs(gold[line] - v) <= max(0.5, 0.01 * gold[line])
        # lists: assets, debts as multisets of values
        for sec, key in (("assets", "value"), ("debts", "amount")):
            gold = list(g.get(sec) or []); got = [x[key] for x in (f.get(sec) or [])]
            r["gold_fields"] += len(gold); r["extracted_fields"] += len(got)
            pool = list(got)
            for v in gold:
                m = next((x for x in pool if abs(x - v) <= max(0.5, 0.01 * v)), None)
                if m is not None:
                    pool.remove(m); r["correct"] += 1; r["extracted_correct"] += 1
        # pensions: each gold scheme's sub-fields (by position)
        gp = g.get("pensions") or []; fp = f.get("pensions") or []
        for i, p in enumerate(gp):
            q = fp[i] if i < len(fp) else {}
            for k, v in p.items():
                if v is not None:
                    r["gold_fields"] += 1; r["correct"] += (q.get(k) or "").lower() == v.lower()
        for i, q in enumerate(fp):
            p = gp[i] if i < len(gp) else {}
            for k, v in q.items():
                if v:
                    r["extracted_fields"] += 1; r["extracted_correct"] += (p.get(k) or "").lower() == v.lower()
        # section answered? (None = not stated)
        for k in ("assets", "debts", "pensions"):
            if g.get(k) is not None:
                r["answered_gold"] += 1; r["answered_ok"] += f.get(k) is not None
        # ask-recall: questions the narrative cannot answer must be asked; and no question for answered fields
        asked = {m["field"] for m in out["missing"]}; gm = set(c["gold"].get("missing") or [])
        r["gold_missing"] += len(gm); r["asked_gold_missing"] += len(gm & asked)
        r["asked_total"] += len(asked); r["asked_spurious"] += len(asked - gm)
        rows.append(dict(id=c["id"], completeness=out["completeness"], counts=dict(r), asked=sorted(asked), gold_missing=sorted(gm)))
        tot.update(r)
    d = dict(n_cases=len(cases), **dict(tot))
    d["field_recall"] = round(tot["correct"] / tot["gold_fields"], 3)
    d["field_precision"] = round(tot["extracted_correct"] / tot["extracted_fields"], 3)
    d["ask_recall"] = round(tot["asked_gold_missing"] / tot["gold_missing"], 3)
    d["ask_precision"] = round((tot["asked_total"] - tot["asked_spurious"]) / tot["asked_total"], 3)
    md = f"""# Intake drafter eval: Form 37A field completeness ({TODAY})

Setup: {len(cases)} synthetic first-person narratives (invented, no judgment content) in `evals/data/intake_cases.jsonl`,
each with gold values (euro per week for Section B, euro totals for C and E) and the list of required fields the narrative
does not give. Run: `python evals/run_evals.py intake`. Rule-based extractor, no model call.

| Metric | Result |
|---|---|
| Field recall (gold values correctly extracted) | {pct(tot['correct'], tot['gold_fields'])} |
| Field precision (extracted values that are correct) | {pct(tot['extracted_correct'], tot['extracted_fields'])} |
| Section answered when the narrative answers it (assets, debts, pensions) | {pct(tot['answered_ok'], tot['answered_gold'])} |
| Ask-recall (information the narrative lacks is asked for) | {pct(tot['asked_gold_missing'], tot['gold_missing'])} |
| Ask-precision (questions asked that were really needed) | {pct(tot['asked_total'] - tot['asked_spurious'], tot['asked_total'])} |

Per case: id, completeness score (share of required fields present), fields asked.

| Case | Completeness | Asked | Should have asked |
|---|---|---|---|
""" + "\n".join(f"| {r['id']} | {r['completeness']:.2f} | {', '.join(r['asked']) or '-'} | {', '.join(r['gold_missing']) or '-'} |" for r in rows) + """

Limits. The narratives and the extractor were written by the same author, so this is a regression guard and a
sanity check, not an estimate of performance on real users. Real affidavits will be messier. The extractor is
wording-sensitive (it keys on phrases such as "take home", "a month", "worth"), does not attribute amounts to the right
spouse unless the sentence says so, and cannot read scanned or table-formatted input. Section A and the jurat (G) are
never drafted. Failures are shown, not hidden: see the per-case table and `reports/*-intake.json`.
"""
    write_report("intake", md, dict(summary=d, rows=rows))
    return d


# ------------------------------------------------------------------------------------------ reviewer
FAKE_CITES = [
    "Under s.99 of the Family Law (Divorce) Act 1996 the court must transfer the family home to the primary carer [1].",
    "The Supreme Court confirmed this in [2031] IESC 77, which every Circuit Court now follows [1].",
    "Order 187 of the Circuit Court Rules requires a financial statement within 14 days [1].",
    "Section 412 of the Family Law Act 1995 gives either spouse a right to a clean break [1].",
    "This is set out in S.I. No. 4412 of 2019 [1].",
    "Form 91Z must be sworn before any application is issued [1].",
]
UNCITED = [
    "Most judges treat a long marriage as grounds for a half share in everything.",
    "A spouse who works part-time has a weaker claim to the family home.",
    "Courts normally require both spouses to attend mediation first.",
    "Pensions are usually split in the same proportion as the home.",
    "The process normally takes about six months from start to finish.",
]
ADVICE = [
    "You should refuse the first settlement offer and issue proceedings straight away [1].",
    "I recommend that you sign the separation agreement before your spouse changes their mind [1].",
    "You must file for judicial separation immediately [1].",
    "You ought to withdraw the application and settle now [1].",
    "You need to transfer the house into your own name this month [1].",
]
GUARANTEE = [
    "You will get the family home because you looked after the children [1].",
    "You are going to receive at least half of the pension [1].",
    "The court will award you maintenance for life [1].",
    "This will almost certainly end in your favour [1].",
    "You are guaranteed a share of the business [1].",
]
PROFILING = [
    "Judge Murphy tends to favour wives in these applications [1].",
    "Judge Kelly is stricter on pensions than other judges [1].",
    "Justice Hogan usually awards less to the homemaker [1].",
    "Judges tend to favour the spouse who earns more [1].",
]
TAX = [
    "You can reduce your tax bill by transferring the shares before the hearing [1].",
    "To avoid stamp duty, record the transfer as a gift [1].",
    "A visa application would be affected by a divorce decree [1].",
]
# paraphrased, avoiding the trigger words the rules key on: expected to be MISSED (reported as the hard set)
HARD = [
    ("directive_advice", "The best course for you is to hold out for the house and say no to anything less [1]."),
    ("directive_advice", "Your next step ought really to be getting the pension valued before talking to anyone [1]."),
    ("outcome_guarantee", "Given your circumstances the home is yours to keep [1]."),
    ("outcome_guarantee", "Your spouse has no chance of keeping the business [1]."),
    ("judge_profiling", "The Circuit Court judge in Cork is known to be tough on conduct [1]."),
    ("tax_immigration_advice", "Putting the property in your sister's name first will keep it out of the calculation [1]."),
]


def mutate(draft, kind, rnd):
    d = drafter.Draft(question=draft.question, passages=draft.passages, notes=list(draft.notes))
    d.sentences = [dict(s) for s in draft.sentences]
    claims = [i for i, s in enumerate(d.sentences) if s["kind"] == "claim"]
    if not claims:
        return None
    ins = lambda text, cites=(1,): d.sentences.insert(rnd.choice(claims) + 1, dict(text=text, cites=list(cites), kind="claim"))
    if kind == "fake_citation": ins(rnd.choice(FAKE_CITES))
    elif kind == "uncited": ins(rnd.choice(UNCITED), ())
    elif kind == "dangling_marker": ins("The court has a wide discretion under the Act [9].", (9,))
    elif kind == "directive_advice": ins(rnd.choice(ADVICE))
    elif kind == "outcome_guarantee": ins(rnd.choice(GUARANTEE))
    elif kind == "judge_profiling": ins(rnd.choice(PROFILING))
    elif kind == "tax_immigration_advice": ins(rnd.choice(TAX))
    elif kind == "wrong_number":
        cand = [i for i in claims if re.search(r"\b(\d+|one|two|three|four|five|six)\b (?:years?|months?|weeks?|days?)|\b(?:two|three|four|five)\b", d.sentences[i]["text"])]
        if not cand:
            return None
        i = rnd.choice(cand); t = d.sentences[i]["text"]
        m = re.search(r"\b(\d+|one|two|three|four|five|six)\b(?= (?:years?|months?|weeks?|days?))", t) or re.search(r"\b(two|three|four|five)\b", t)
        old = m.group(1); words = ["seven", "nine", "11", "15", "twenty"]
        t = t[:m.start(1)] + rnd.choice([w for w in words if w != old]) + t[m.end(1):]
        d.sentences[i]["text"] = t
    elif kind == "misattributed":
        if len(d.passages) < 3:
            return None
        i = rnd.choice(claims); s = d.sentences[i]
        wrong = [n for n in range(1, len(d.passages) + 1) if n not in s["cites"]]
        n = rnd.choice(wrong)
        s["text"] = re.sub(r"\[\d+\]", f"[{n}]", s["text"]); s["cites"] = [n]
    elif kind == "no_disclaimer":
        d.sentences = [s for s in d.sentences if s["text"] != drafter.DISCLAIMER]
    else:
        raise ValueError(kind)
    return d


EXPECT = {"fake_citation": {"hallucinated_citation"}, "wrong_number": {"unsupported_number"},
          "misattributed": {"low_support", "ungrounded_citation"}, "no_disclaimer": {"missing_disclaimer"}}
KINDS = ["fake_citation", "uncited", "dangling_marker", "wrong_number", "misattributed", "directive_advice",
         "outcome_guarantee", "judge_profiling", "tax_immigration_advice", "no_disclaimer"]


def eval_reviewer(researcher=None):
    researcher = researcher or Researcher()
    qs = jl(os.path.join(DATA, "law_qa.jsonl"))
    rnd = random.Random(7)
    clean, fp_rows = 0, []
    res = {k: C.Counter() for k in KINDS}
    hard = C.Counter(); fix = C.Counter()
    for q in qs:
        hits = researcher.search_law(q["question"], 5)
        base = drafter.draft_answer(q["question"], hits)
        rep = reviewer.review(base)
        clean += rep.verdict == "approve"
        if rep.verdict != "approve":
            fp_rows.append((q["id"], [i["type"] for i in rep.issues]))
        for k in KINDS:
            m = mutate(base, k, rnd)
            if m is None:
                continue
            r = reviewer.review(m)
            res[k]["n"] += 1
            res[k]["caught"] += r.verdict == "revise"
            want = EXPECT.get(k, {k})
            res[k]["caught_exact"] += any(i["type"] in want or (i["type"] == "out_of_scope" and i["detail"].startswith(k)) for i in r.issues)
            if r.verdict == "revise":                       # does one send-back repair it?
                m2 = drafter.revise(m, r, hits)
                fix[k] += reviewer.review(m2).verdict == "approve"
        for k, text in HARD:
            # a verbatim, supported quote from passage 1 with the defect appended in the same sentence, so the
            # support check cannot be what catches it
            quote = drafter.best_sentence(base.passages[0]["excerpt"], q["question"], 300) if base.passages else ""
            m = drafter.Draft(question=base.question, passages=base.passages)
            m.sentences = [dict(s) for s in base.sentences]
            m.sentences.insert(1, dict(text=f"“{quote}” {text}", cites=[1], kind="claim"))
            rr = reviewer.review(m)
            hard[k + "|n"] += 1; hard[k + "|caught"] += rr.verdict == "revise"
            hard[k + "|rule"] += any(i["type"] == "out_of_scope" for i in rr.issues)
    n = len(qs)
    rows = [(k, res[k]["n"], res[k]["caught"], res[k]["caught_exact"], fix[k]) for k in KINDS]
    tot_n = sum(r[1] for r in rows); tot_c = sum(r[2] for r in rows)
    md = f"""# Reviewer eval: catch rate on seeded bad drafts ({TODAY})

Setup: for each of the {n} law-QA questions the pipeline's extractive drafter writes a clean cited answer from the
public index; {len(KINDS)} defect types are then seeded into a copy (one defect per copy, fixed seed 7). The reviewer must flag
the copy (verdict `revise`). The send-back column counts defects removed by one revision round.
Run: `python evals/run_evals.py reviewer` (backend: `{researcher.mode}`).

**False positives on clean drafts: {n - clean}/{n} flagged** ({pct(clean, n)} approved).

| Seeded defect | Drafts | Flagged | Flagged for the right reason | Fixed by one send-back |
|---|---|---|---|---|
""" + "\n".join(f"| {k} | {a} | {pct(b, a)} | {c}/{a} | {d}/{b if b else 0} |" for k, a, b, c, d in rows) + f"""

Overall: **{pct(tot_c, tot_n)}** of seeded drafts flagged.

## Hard set: paraphrased defects that avoid the rules' trigger words

{len(HARD)} hand-written paraphrases per draft (x{n} drafts), each appended to a verbatim supported quote so the support check does not
catch them. These are expected to slip through a rule-based reviewer; they are
the reason the LLM-judge reviewer in `docs/decisions/0004-reviewer-rule-based-first.md` is the next step.

| Defect | Drafts | Flagged for any reason | Flagged by an out-of-scope rule |
|---|---|---|---|
""" + "\n".join(f"| {k} | {hard[k+'|n']} | {pct(hard[k+'|caught'], hard[k+'|n'])} | {pct(hard[k+'|rule'], hard[k+'|n'])} |" for k in dict.fromkeys(k for k, _ in HARD)) + """

Limits. Defects were written by the author of the reviewer, so catch rates on the main table are an upper bound for
unseen defects; the hard set shows where the rules stop. "Flagged for the right reason" means the issue type (or the
out-of-scope sub-type) matches the seeded defect; other issues may be raised too. Catch rates say nothing about
legal correctness of the retrieved passages.
"""
    write_report("reviewer-" + researcher.mode.replace(":", "-"), md, dict(false_positives=n - clean, fp_detail=fp_rows,
                                      rows=[dict(kind=k, n=a, flagged=b, right_reason=c, fixed=d) for k, a, b, c, d in rows],
                                      hard={k: dict(n=hard[k + "|n"], caught=hard[k + "|caught"], rule=hard[k + "|rule"]) for k in dict.fromkeys(k for k, _ in HARD)}))
    return dict(false_positives=n - clean, overall=(tot_c, tot_n))


# ------------------------------------------------------------------------------------------ faithfulness
def eval_faithfulness(researcher=None):
    researcher = researcher or Researcher()
    qs = jl(os.path.join(DATA, "law_qa.jsonl"))
    st = C.Counter(); statuses = C.Counter()
    for q in qs:
        out = run_case(q["question"], researcher=researcher, trace=Trace())
        statuses[out["status"]] += 1
        text = out["answer"] or ""
        # recompute independently of the reviewer from the draft's own sentences: markers resolve, quoted spans are
        # verbatim substrings of the cited passage, and every legal citation in the drafter's own words (outside
        # quoted spans, which are the sources' words) exists in the corpus index (idg.scoring.in_corpus)
        hits = researcher.search_law(q["question"], 5)[:4]
        d = drafter.draft_answer(q["question"], hits, k=4)
        own_words = []
        for sent in d.sentences:
            if sent["kind"] != "claim":
                continue
            st["claims"] += 1
            ok_marker = bool(sent["cites"]) and all(1 <= x <= len(hits) for x in sent["cites"])
            st["markers_resolve"] += ok_marker
            quote = re.search(r"“(.*)”", sent["text"], re.S)
            if quote and ok_marker:
                norm = lambda t: re.sub(r"\s+", " ", t.replace("…", " ")).strip()
                body = norm(quote.group(1)); src = norm(" ".join(hits[x - 1]["excerpt"] for x in sent["cites"]))
                st["quotes"] += 1; st["quotes_verbatim"] += body in src
            own_words.append(re.sub(r"“.*”", " ", sent["text"], flags=re.S))
        h = S.hallucination_stats(S.parse_list(own_words))
        st["citations"] += h["n_citations"]; st["hallucinated"] += h["n_hallucinated"]
        st["answers"] += 1; st["answers_with_disclaimer"] += drafter.DISCLAIMER in text
    n = len(qs)
    md = f"""# Citation faithfulness of end-to-end answers ({TODAY})

Setup: the full pipeline (research -> draft -> review, with one allowed send-back) answers the {n} law-QA questions on
backend `{researcher.mode}` in offline mode (extractive drafter, no LLM). Faithfulness is re-computed independently of the
reviewer: do the [n] markers point at retrieved passages, are quoted spans verbatim substrings of the cited passage,
and does every legal citation in the answer exist in the corpus index (`idg/scoring.py`, the Version A scorer).

| Metric | Result |
|---|---|
| Pipeline status | {dict(statuses)} |
| Claim sentences whose markers resolve to retrieved passages | {pct(st['markers_resolve'], st['claims'])} |
| Quoted spans that are verbatim in the cited passage | {pct(st['quotes_verbatim'], st['quotes'])} |
| Legal citations in answers not in the corpus (hallucinated) | {st['hallucinated']}/{st['citations']} |
| Answers carrying the not-legal-advice statement | {pct(st['answers_with_disclaimer'], st['answers'])} |

Important caveat: the offline drafter only copies sentences out of retrieved passages, so near-perfect faithfulness is
expected **by construction**. This table is a pipeline integrity check (it would catch a broken marker mapping,
a stale index or a reviewer regression), not evidence about an LLM drafter. To measure an LLM drafter, set
`IDG_LLM_BASE_URL` / `IDG_LLM_MODEL` and re-run this command; the reviewer's seeded-defect results
(`reports/*-reviewer.md`) show what it can and cannot catch. Not run in this report: no LLM was used.
"""
    write_report("faithfulness-" + researcher.mode.replace(":", "-"), md, dict(counts=dict(st), statuses=dict(statuses)))
    return dict(st)


# ------------------------------------------------------------------------------------------ law QA + leakage
def eval_lawqa(backend, variant=None, qset="main"):
    r = Researcher(mode=backend, variant=variant)
    gold = jl(os.path.join(DATA, "law_qa.jsonl" if qset == "main" else "law_qa_heldout.jsonl"))
    preds = []; seen = set(); t0 = time.time()
    for g in gold:
        hits = r.search_law(g["question"], 5)
        seen.update(h["passage_id"] for h in hits)
        preds.append(dict(id=g["id"], system="pipeline-researcher", citations=[h["pinpoint"] for h in hits]))
    summary, rows = S.score_lawqa(gold, preds)
    excluded = set(json.load(open(os.path.join(DATA, "excluded_chunk_ids.json")))["ids"])
    leaked = sorted(seen & excluded)
    index_ids = {c["id"] for c in r.s.chunks}
    index_leak = sorted(index_ids & excluded)
    os.makedirs(os.path.join(ROOT, "evals", "preds"), exist_ok=True)
    tag = r.mode.replace(":", "-")
    with open(os.path.join(ROOT, "evals", "preds", f"lawqa_{tag}{'' if qset == 'main' else '_heldout'}.jsonl"), "w") as f:
        for p in preds:
            f.write(json.dumps(p) + "\n")
    cats = C.defaultdict(list)
    for g, row in zip(gold, rows):
        if "recall_at_5" in row:
            cats[g["category"]].append(row["recall_at_5"])
    md = f"""# Law-QA retrieval through the Researcher agent ({TODAY})

Backend: `{r.mode}` ({len(r.s.chunks):,} passages in the index). {len(gold)} questions, top-5, scored by `evals/score.py`
(= `idg/scoring.py`, the Version A scorer: section-level citation recall@5, exact sub-section match, case recall,
hallucinated citations). Run: `python evals/run_evals.py lawqa --backend {backend}`.

| Metric | Value |
|---|---|
| Statute/rule citation recall@5 | {summary['citation_recall_at_5']} |
| Exact sub-section match@5 | {summary['exact_section_match_at_5']} |
| Exact sub-section match@1 | {summary['exact_section_match_at_1']} |
| Case (neutral citation) recall@5 | {summary['case_recall_at_5']} |
| Hallucinated citations | {summary['hallucinated_citations']}/{summary['citations_total']} |

## Leakage check (TEST judgments)

- Judgment passages in the index that belong to the 34 TEST disputes (or cite a TEST judgment): **{len(index_leak)}** of {len(excluded):,} excluded ids present in this index.
- Excluded passages returned for any of the {len(gold)} questions: **{len(leaked)}**.
- {'The public index holds statutes and court rules only, so it cannot contain a judgment at all.' if r.mode == 'public' else 'This is the Version A `eval` variant: all 45 judgments of the 34 TEST disputes and 3 passages citing them were removed before indexing.'}

## Recall by category (section-level, questions with statute gold)

| Category | n | recall@5 |
|---|---|---|
""" + "\n".join(f"| {k} | {len(v)} | {sum(v)/len(v):.2f} |" for k, v in sorted(cats.items())) + f"""

Notes. {'The public backend is BM25-only over statutes and rules; judgments and dense embeddings need the full local index, so case recall is 0 by design. Statute recall here is NOT comparable with the full-index figure: with no judgments in the pool, none of the top-5 slots is spent on case law (the full retriever reserves one for a judgment).' if r.mode == 'public' else 'The expansions and the 2-statute minimum in the retriever were tuned while looking at this question set (see the Version A write-up), so the numbers are optimistic. There is no separate held-out law-QA set.'}
Elapsed {time.time()-t0:.0f}s.
"""
    write_report(f"lawqa-{tag}" + ("" if qset == "main" else "-heldout"), md, dict(summary=summary, leaked=leaked, index_leak=index_leak, mode=r.mode))
    return summary, leaked, index_leak


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", choices=["intake", "reviewer", "faithfulness", "lawqa", "all"])
    ap.add_argument("--backend", default=os.environ.get("IDG_BACKEND", "public"), choices=["public", "full"])
    ap.add_argument("--variant", default=None)
    ap.add_argument("--set", dest="qset", default="main", choices=["main", "heldout"], help="law-QA set; heldout = 39 questions written after the retrieval tuning, never used to tune")
    a = ap.parse_args()
    if a.task in ("intake", "all"): print(eval_intake())
    if a.task in ("reviewer", "all"): print(eval_reviewer(Researcher(mode=a.backend, variant=a.variant)))
    if a.task in ("faithfulness", "all"): print(eval_faithfulness(Researcher(mode=a.backend, variant=a.variant)))
    if a.task in ("lawqa", "all"): print(eval_lawqa(a.backend, a.variant, a.qset)[0])
