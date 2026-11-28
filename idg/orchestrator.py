"""Orchestrator: routes a case through intake -> research -> draft -> review (-> one revision) and logs every step.

    python -m idg.orchestrator --question "How long must spouses live apart before a divorce?" \
        --facts "I am the respondent. I earn 2800 euro a month net ..." [--transport mcp] [--fault advice]

Outputs JSON on stdout and a JSONL trace (default traces/<run_id>.jsonl).
Status: approved | approved_after_revision | withheld (the reviewer still objected after the one allowed send-back).
"""
import argparse, json, os, sys
from . import drafter, intake, reviewer
from .researcher import Researcher
from .trace import Trace

MAX_REVISIONS = 1


def run_case(question, facts=None, researcher=None, trace=None, k=5, fault=None, backend=None):
    trace = trace or Trace()
    own = researcher is None
    researcher = researcher or Researcher(mode=backend, trace=trace)
    if getattr(researcher, "trace", None) is None:
        researcher.trace = trace
    trace.log("orchestrator", "start", question=question, has_facts=bool(facts), backend=getattr(researcher, "mode", "?"))
    result = {"run_id": trace.run_id, "question": question}

    if facts:
        trace.log("orchestrator", "route", to="intake")
        form = intake.draft_intake(facts)
        trace.log("intake", "drafted", completeness=form["completeness"], n_missing=len(form["missing"]),
                  missing=[m["field"] for m in form["missing"]])
        src = researcher.search_law("Form 37A affidavit of means Circuit Court family law", k=3, source_types=["court_rules"])
        form["form_source_passages"] = [p["pinpoint"] for p in src]
        result["intake"] = form

    trace.log("orchestrator", "route", to="researcher")
    hits = researcher.search_law(question, k=k)
    result["sources"] = [{"n": i, "citation": h["pinpoint"], "url": h["url"], "passage_id": h["passage_id"]} for i, h in enumerate(hits[:4], 1)]

    trace.log("orchestrator", "route", to="drafter")
    draft = drafter.draft_answer(question, hits, k=4, fault=fault)
    trace.log("drafter", "draft", revision=0, n_sentences=len(draft.sentences), notes=draft.notes)
    status, rounds = None, []
    while True:
        trace.log("orchestrator", "route", to="reviewer", revision=draft.revision)
        report = reviewer.review(draft)
        trace.log("reviewer", "review", revision=draft.revision, verdict=report.verdict, issues=report.issues, stats=report.stats)
        rounds.append(dict(revision=draft.revision, verdict=report.verdict, issues=report.issues))
        if report.verdict == "approve":
            status = "approved" if draft.revision == 0 else "approved_after_revision"
            break
        if draft.revision >= MAX_REVISIONS:
            status = "withheld"
            break
        trace.log("orchestrator", "send_back", to="drafter", reasons=[i["type"] for i in report.issues])
        draft = drafter.revise(draft, report, hits)
        trace.log("drafter", "draft", revision=draft.revision, n_sentences=len(draft.sentences), notes=draft.notes)
    result.update(status=status, review_rounds=rounds,
                  answer=draft.text() if status != "withheld" else None,
                  withheld_reason=[i["type"] for i in report.issues] if status == "withheld" else None)
    trace.log("orchestrator", "finish", status=status)
    if own and hasattr(researcher, "close"):
        researcher.close()
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--question", required=True)
    ap.add_argument("--facts", default=None)
    ap.add_argument("--transport", choices=["inproc", "mcp"], default="inproc")
    ap.add_argument("--backend", choices=["public", "full"], default=None)
    ap.add_argument("--fault", default=None, help="inject a known defect into the first draft (demo/test)")
    ap.add_argument("--trace", default=None)
    a = ap.parse_args(argv)
    trace = Trace(path=a.trace or None)
    if not a.trace:
        trace.path = os.path.join("traces", trace.run_id + ".jsonl")
        os.makedirs("traces", exist_ok=True)
    if a.transport == "mcp":
        from .mcp_client import McpResearcher
        r = McpResearcher(env={"IDG_BACKEND": a.backend} if a.backend else None, trace=trace)
    else:
        r = Researcher(mode=a.backend, trace=trace)
    out = run_case(a.question, a.facts, researcher=r, trace=trace, fault=a.fault)
    out["trace_path"] = trace.path
    if hasattr(r, "close"):
        r.close()
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
