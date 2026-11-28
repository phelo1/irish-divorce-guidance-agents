import json, os, re
import pytest
from idg import drafter, intake, reviewer, scoring as S
from idg.orchestrator import run_case
from idg.researcher import Researcher
from idg.trace import Trace
import idg.retrieval as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def researcher():
    return Researcher(mode="public")


def test_public_index_has_no_judgments():
    s = R.PublicSearcher()
    assert len(s.chunks) > 1500
    assert {c["source_type"] for c in s.chunks} <= {"legislation", "court_rules"}


def test_public_index_excludes_test_ids():
    excluded = set(json.load(open(os.path.join(ROOT, "evals", "data", "excluded_chunk_ids.json")))["ids"])
    ids = {c["id"] for c in R.PublicSearcher().chunks}
    assert not (ids & excluded)


def test_no_judgment_text_in_repo():
    for dp, _, files in os.walk(os.path.join(ROOT, "data")):
        for f in files:
            if f.endswith(".jsonl"):
                for line in open(os.path.join(dp, f), encoding="utf-8"):
                    assert json.loads(line)["source_type"] in ("legislation", "court_rules")


def test_search_law_finds_factors(researcher):
    hits = researcher.search_law("What factors must the court consider for proper provision under section 20 of the 1996 Act?", 5)
    assert any("s.20" in h["pinpoint"] and "1996" in h["pinpoint"] for h in hits)
    assert all({"passage_id", "citation", "pinpoint", "url", "excerpt"} <= set(h) for h in hits)


def test_get_passage_and_cite(researcher):
    h = researcher.search_law("conduct of the spouses relevant to proper provision", 3)[0]
    p = researcher.get_passage(h["passage_id"])
    assert p["passage_id"] == h["passage_id"] and p["excerpt"]
    c = researcher.cite(h["passage_id"], "conduct")
    assert c["citation"] and "Source" in c["formatted"]
    assert "error" in researcher.get_passage("nope") and "error" in researcher.cite("nope")


def test_judgments_returned_only_as_capped_extracts():
    s = R.PublicSearcher()
    fake = dict(s.chunks[0], id="jx", source_type="judgment", citation="[2000] IEHC 1", text="x" * 5000)
    s.chunks.append(fake)
    r = Researcher(backend=s)
    v = r.get_passage("jx")
    assert len(v["excerpt"]) < 1300 and v["excerpt"].endswith("[extract]")


def test_citation_parser_and_corpus():
    ps = S.parse_citations("s.20(2)(f) of the Family Law (Divorce) Act 1996 and [2002] IESC 68")
    assert S.in_corpus(ps[0]) is True
    assert S.in_corpus(S.parse_citations("section 99 of the Family Law (Divorce) Act 1996")[0]) is False


def _draft(researcher, q="How long must spouses have lived apart before a divorce?", **kw):
    hits = researcher.search_law(q, 5)
    return hits, drafter.draft_answer(q, hits, **kw)


def test_reviewer_approves_clean_draft(researcher):
    _, d = _draft(researcher)
    assert reviewer.review(d).verdict == "approve"


@pytest.mark.parametrize("fault,issue", [("fake_citation", "hallucinated_citation"), ("uncited", "uncited"),
                                         ("advice", "out_of_scope"), ("profiling", "out_of_scope"),
                                         ("wrong_number", "unsupported_number")])
def test_reviewer_catches_seeded_defects(researcher, fault, issue):
    _, d = _draft(researcher, fault=fault)
    rep = reviewer.review(d)
    assert rep.verdict == "revise" and issue in {i["type"] for i in rep.issues}


def test_reviewer_flags_missing_disclaimer(researcher):
    _, d = _draft(researcher)
    d.sentences = [s for s in d.sentences if s["text"] != drafter.DISCLAIMER]
    assert "missing_disclaimer" in {i["type"] for i in reviewer.review(d).issues}


def test_orchestrator_sends_back_once_and_traces(researcher, tmp_path):
    tr = Trace(path=str(tmp_path / "t.jsonl"))
    out = run_case("How long must spouses have lived apart before a divorce?", researcher=researcher, trace=tr, fault="advice")
    assert out["status"] == "approved_after_revision"
    assert [r["verdict"] for r in out["review_rounds"]] == ["revise", "approve"]
    ev = [json.loads(l) for l in open(tmp_path / "t.jsonl")]
    names = [(e["agent"], e["event"]) for e in ev]
    assert ("orchestrator", "send_back") in names and names.count(("reviewer", "review")) == 2
    assert [e["seq"] for e in ev] == list(range(len(ev)))


def test_orchestrator_withholds_when_revision_cannot_fix(researcher, monkeypatch):
    monkeypatch.setattr(drafter, "revise", lambda d, rep, hits, k=4: drafter.Draft(question=d.question, passages=d.passages, sentences=d.sentences, revision=d.revision + 1))
    out = run_case("How long must spouses have lived apart before a divorce?", researcher=researcher, trace=Trace(), fault="fake_citation")
    assert out["status"] == "withheld" and out["answer"] is None and len(out["review_rounds"]) == 2


def test_clean_run_is_approved_first_time(researcher):
    out = run_case("What is the effect of a pension adjustment order?", researcher=researcher, trace=Trace())
    assert out["status"] == "approved" and out["answer"].endswith("a mediator.")


def test_intake_extracts_and_asks():
    t = ("I am the respondent. I earn €2,800 a month net and my wife gets jobseeker's allowance of €220 a week. "
         "I pay €1,100 a month mortgage and about €60 a week on food. The house is worth €350,000 and the outstanding "
         "mortgage balance is €180,000. I have no pension.")
    r = intake.draft_intake(t)
    f = r["fields"]
    assert f["completed_by"] == "Respondent"
    assert f["income"] == {"net_earnings": 646.15}            # spouse's benefit is not attributed to the deponent
    assert f["expenses"]["rent_mortgage"] == 253.85 and f["expenses"]["food_housekeeping"] == 60.0
    assert [a["value"] for a in f["assets"]] == [350000.0] and [d["amount"] for d in f["debts"]] == [180000.0]
    assert f["pensions"] == []
    assert {m["field"] for m in r["missing"]} == {"dependents"}


def test_intake_never_invents_values():
    r = intake.draft_intake("I would rather talk to my solicitor about all of this.")
    assert all(v is None for k, v in r["fields"].items()) and len(r["missing"]) == 7 and r["completeness"] == 0


def test_eval_regression_guards():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_evals", os.path.join(ROOT, "evals", "run_evals.py"))
    ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
    ev.REPORTS = os.path.join(ROOT, "reports", "_ci_tmp")
    d = ev.eval_intake()
    assert d["field_recall"] >= 0.80 and d["field_precision"] >= 0.90
    r = ev.eval_reviewer(Researcher(mode="public"))
    assert r["false_positives"] == 0 and r["overall"][0] / r["overall"][1] >= 0.95
    import shutil; shutil.rmtree(ev.REPORTS, ignore_errors=True)
