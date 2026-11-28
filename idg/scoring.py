#!/usr/bin/env python3
"""Copied from the Version A repo (eval/score.py), paths adjusted; scorer unchanged.

Scoring for the Irish divorce-guidance eval (version A = retrieval/RAG, version B = fine-tuned).

Usage
  python3 eval/score.py outcome  --pred preds_outcome.jsonl [--gold eval/outcome_test.jsonl] [--json out.json]
  python3 eval/score.py lawqa    --pred preds_lawqa.jsonl   [--gold eval/law_qa.jsonl]       [--json out.json]
  python3 eval/score.py build-index      # (re)build eval/corpus_citations.json from tool/data/chunks.jsonl + corpus/index.json
  python3 eval/score.py parse "s.20(2)(a) of the 1996 Act; [2002] IESC 68"   # debug the citation parser

Prediction JSONL (one object per line; same format for version A and B; extra keys ignored)
  outcome:  {"id": "OT-D051", "system": "A",
             "split_pct_to_wife": 40,            # point estimate (optional if a range is given)
             "range": [30, 45],                  # non-binding range, % of net assets to the wife
             "no_overall_split": false,          # true = system declines to give an overall % (issue-level only)
             "factors": ["s.20(2)(f) contributions", "conduct"],   # free text or codes
             "citations": ["FLDA1996 s.20(2)(f)", "[2002] IESC 68", ...]}  # free text OK
  lawqa:    {"id": "LQ-001", "system": "B", "citations": ["...ranked, best first..."], "answer": "..."}

Metrics
  outcome:  split abs error (point, or range midpoint), gold-in-range rate, mean range width, coverage,
            abstention accuracy on no-overall-split items, factor recall/precision (canonical s.20(2)/s.16(2)
            tags + themes), hallucinated-citation rate, and test-judgment self-citation (retrieval leakage).
  lawqa:    statute/rule citation recall@5 (section level), exact-section match@5 and @1 (sub-section level),
            case recall@5, hallucinated-citation rate.
  Hallucinated = parsed citation whose section/order/form/neutral citation is not in our corpus.
"""
import argparse, json, os, re, sys, collections as C

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INDEX_PATH = os.path.join(ROOT, "data", "corpus_citations.json")

# ---------------------------------------------------------------- act aliases
# key -> (canonical name, regexes). Order matters: longer/specific first.
ACTS = [
    ("FLDA1996", "Family Law (Divorce) Act 1996", [r"Family Law \(Divorce\) Act,? 1996", r"\bFL\(?D\)?A\.? ?1996\b", r"\bDivorce Act,? 1996", r"\b1996 Act\b", r"Act of 1996\b"]),
    ("FLA1995", "Family Law Act 1995", [r"Family Law Act,? 1995", r"\bFLA\.? ?1995\b", r"\b1995 Act\b", r"Act of 1995\b"]),
    ("FLA2019", "Family Law Act 2019", [r"Family Law Act,? 2019", r"\bFLA\.? ?2019\b", r"\b2019 Act\b", r"Act of 2019\b"]),
    ("JSFLRA1989", "Judicial Separation and Family Law Reform Act 1989", [r"Judicial Separation and Family Law Reform Act,? 1989", r"\bJSFLRA\.? ?1989\b", r"\b1989 Act\b", r"Act of 1989\b"]),
    ("FHPA1976", "Family Home Protection Act 1976", [r"Family Home Protection Act,? 1976", r"\bFHPA\.? ?1976\b", r"\bFHPA\b"]),
    ("FLMSCA1976", "Family Law (Maintenance of Spouses and Children) Act 1976", [r"Family Law \(Maintenance of Spouses and Children\) Act,? 1976", r"\bMaintenance Act,? 1976", r"\bFLMSCA\.? ?1976\b"]),
    ("TCA1997", "Taxes Consolidation Act 1997", [r"Taxes Consolidation Act,? 1997", r"\bTCA\.? ?1997\b", r"\bTCA\b"]),
    ("PA1990", "Pensions Act 1990", [r"Pensions Act,? 1990", r"\bPA\.? ?1990\b"]),
    ("SA1965", "Succession Act 1965", [r"Succession Act,? 1965", r"\b1965 Act\b"]),
    ("GIA1964", "Guardianship of Infants Act 1964", [r"Guardianship of Infants Act,? 1964", r"\bGIA\.? ?1964\b", r"\b1964 Act\b"]),
    ("CFRA2015", "Children and Family Relationships Act 2015", [r"Children and Family Relationships Act,? 2015", r"\bCFRA\.? ?2015\b"]),
    ("CPCA2010", "Civil Partnership and Certain Rights and Obligations of Cohabitants Act 2010", [r"Civil Partnership and Certain Rights and Obligations of Cohabitants Act,? 2010", r"\b2010 Act\b"]),
    ("DVA2018", "Domestic Violence Act 2018", [r"Domestic Violence Act,? 2018", r"\bDVA\.? ?2018\b"]),
    ("FCA2024", "Family Courts Act 2024", [r"Family Courts Act,? 2024", r"\bFCA\.? ?2024\b"]),
]
ACT_RX = [(k, re.compile("|".join(p), re.I)) for k, _, p in ACTS]
NAME2KEY = {n: k for k, n, _ in ACTS}
AMBIG_1976 = re.compile(r"\b1976 Act\b|Act of 1976\b", re.I)

SEC_RX = re.compile(r"\b(?:ss?\.|sec(?:tion)?s?\.?|§)\s*(\d+[A-Z]{0,2})((?:\s?\(\s?[0-9a-zA-Z]+\s?\))*)(?:\s?[–-]\s?\(\s?(\d+[A-Z]{0,2})\s?\))?", re.I)
NEUTRAL_RX = re.compile(r"\[(\d{4})\]\s*(IESC|IECA|IEHC|IECC|IESCDET|IECADET)\s*(\d+)", re.I)
REPORT_RX = re.compile(r"\[(\d{4})\]\s*\d*\s*(I\.?R\.?|I\.?L\.?R\.?M\.?|IR|ILRM)\s*\d+", re.I)
ORDER_RX = re.compile(r"\b(RSC|Rules of the Superior Courts|CCR|Circuit Court Rules|DCR|District Court Rules)?[ ,]*\bO(?:rder|\.)\s*(\d+[A-Z]?)(?:[ ,]*r(?:ule|\.)\s*(\d+[A-Z]?))?", re.I)
SI_RX = re.compile(r"S\.?\s?I\.?\s*(?:No\.?\s*)?(\d+)\s*(?:/|of)\s*(\d{4})", re.I)
FORM_RX = re.compile(r"\bForms?\s*(\d+[A-Z]{0,3})\b", re.I)
ART_RX = re.compile(r"\bArt(?:icle|\.)?\s*(41|42A|42)(?:\.(\d)(?:\.(\d)°?)?)?", re.I)
COURT_OF_RULE = {"rsc": "RSC", "rules of the superior courts": "RSC", "ccr": "CCR", "circuit court rules": "CCR",
                 "dcr": "DCR", "district court rules": "DCR"}

def norm_sub(s):
    return re.sub(r"\s+", "", s or "").lower()

def parse_citations(text):
    """Return list of normalised citation dicts found in a string, in order of appearance."""
    if not text:
        return []
    out = []
    t = text
    # acts with positions
    acts = []
    for k, rx in ACT_RX:
        for m in rx.finditer(t):
            if not any(a[1] <= m.start() < a[2] for a in acts):
                acts.append((k, m.start(), m.end()))
    for m in AMBIG_1976.finditer(t):
        acts.append(("1976?", m.start(), m.end()))
    acts.sort(key=lambda a: a[1])
    used_acts = set()
    for m in SEC_RX.finditer(t):
        # nearest act: prefer one starting within 90 chars after, else ending within 60 chars before
        sep = lambda i, j: bool(re.search(r"[;\n]", t[i:j]))
        adj = [a for a in acts if 0 <= m.start() - a[2] <= 12 and not sep(a[2], m.start())]
        after = [a for a in acts if 0 <= a[1] - m.end() <= 90 and not sep(m.end(), a[1])]
        before = [a for a in acts if 0 <= m.start() - a[2] <= 60 and not sep(a[2], m.start())]
        imm = [a for a in acts if 0 <= a[1] - m.end() <= 12 and re.fullmatch(r"\s*(,|of)?\s*(the)?\s*", t[m.end():a[1]], re.I)]
        a = imm[0] if imm else adj[-1] if adj else after[0] if after else (before[-1] if before else None)
        if a is None:
            out.append(dict(type="statute", act=None, section=m.group(1).upper(), sub=norm_sub(m.group(2)), sub_to=(m.group(3) or "").lower(), raw=m.group(0)))
            continue
        used_acts.add(a)
        out.append(dict(type="statute", act=a[0], section=m.group(1).upper(), sub=norm_sub(m.group(2)), sub_to=(m.group(3) or "").lower(), raw=t[min(m.start(), a[1]):max(m.end(), a[2])]))
    for m in ORDER_RX.finditer(t):
        court = COURT_OF_RULE.get((m.group(1) or "").lower())
        if court is None:
            ctx = t[max(0, m.start() - 60):m.start()].lower()
            court = "CCR" if "circuit" in ctx else "RSC" if "superior" in ctx or "high court" in ctx else "DCR" if "district" in ctx else None
        out.append(dict(type="rule", court=court, order=m.group(2).upper(), rule=(m.group(3) or "").upper(), raw=m.group(0).strip()))
    for m in SI_RX.finditer(t):
        out.append(dict(type="si", si=f"{int(m.group(1))}/{m.group(2)}", raw=m.group(0)))
    for m in FORM_RX.finditer(t):
        out.append(dict(type="form", form=m.group(1).upper(), raw=m.group(0)))
    for m in ART_RX.finditer(t):
        out.append(dict(type="constitution", article=m.group(1).upper(), raw=m.group(0)))
    for m in NEUTRAL_RX.finditer(t):
        out.append(dict(type="case", neutral=f"[{m.group(1)}] {m.group(2).upper()} {int(m.group(3))}", raw=m.group(0)))
    for m in REPORT_RX.finditer(t):
        out.append(dict(type="case_report", raw=m.group(0)))
    return out

def parse_list(cits):
    """Parse a ranked list of citation strings -> ranked list of parsed citations (each string may yield several)."""
    if isinstance(cits, str):
        cits = [cits]
    res = []
    for rank, s in enumerate(cits or []):
        if isinstance(s, dict):
            s = s.get("citation") or s.get("text") or json.dumps(s)
        for p in parse_citations(str(s)):
            p["rank"] = rank
            res.append(p)
    return res

def key_section(p):
    if p["type"] == "statute":
        return f"{p['act']} s.{p['section']}"
    if p["type"] == "rule":
        return f"{p['court']} O.{p['order']}" + (f" r.{p['rule']}" if p.get("rule") else "")
    if p["type"] == "si":
        return f"SI {p['si']}"
    if p["type"] == "form":
        return f"Form {p['form']}"
    if p["type"] == "constitution":
        return f"Const Art.{p['article']}"
    if p["type"] == "case":
        return p["neutral"]
    return None

def key_fine(p):
    if p["type"] == "statute":
        return f"{p['act']} s.{p['section']}{p.get('sub','')}"
    return key_section(p)

def matches(pred, gold_key, fine=False):
    """gold_key is a canonical string like 'FLDA1996 s.20(2)(a)', 'CCR O.59 r.4', 'Form 37A', '[2002] IESC 68'."""
    g = parse_canonical(gold_key)
    if g is None:
        return False
    if g["type"] != pred["type"]:
        return False
    if g["type"] == "statute":
        acts_ok = pred["act"] == g["act"] or (pred["act"] == "1976?" and g["act"] in ("FHPA1976", "FLMSCA1976"))
        if not acts_ok or pred["section"] != g["section"]:
            return False
        if fine:
            gs, ps = g.get("sub", ""), pred.get("sub", "")
            if not gs:                       # gold names the whole section: any part of it is exact
                return True
            if ps == gs or ps.startswith(gs):  # same subsection, or a more specific paragraph of it
                return True
            if pred.get("sub_to") and ps:    # a passage spanning subsections, e.g. s.20(3)–(5)
                lo = re.match(r"\((\d+)", ps); hi = re.match(r"(\d+)", pred["sub_to"]); gn = re.match(r"\((\d+)", gs)
                if lo and hi and gn and re.fullmatch(r"\(\d+[a-z]*\)", ps):
                    return int(lo.group(1)) <= int(gn.group(1)) <= int(hi.group(1))
            return False
        return True
    if g["type"] == "rule":
        if pred["order"] != g["order"] or (pred.get("court") and g.get("court") and pred["court"] != g["court"]):
            return False
        return (not fine) or (not g.get("rule")) or pred.get("rule") == g.get("rule")
    return key_section(pred) == key_section(g)

_canon_cache = {}
def parse_canonical(s):
    if s in _canon_cache:
        return _canon_cache[s]
    m = re.match(r"^([A-Z0-9?]+) s\.(\d+[A-Z]{0,2})((?:\([0-9a-zA-Z]+\))*)$", s)
    if m:
        r = dict(type="statute", act=m.group(1), section=m.group(2), sub=m.group(3).lower())
    elif re.match(r"^(RSC|CCR|DCR) O\.", s):
        mm = re.match(r"^(RSC|CCR|DCR) O\.(\w+)(?: r\.(\w+))?", s)
        r = dict(type="rule", court=mm.group(1), order=mm.group(2), rule=mm.group(3) or "")
    elif s.startswith("SI "):
        r = dict(type="si", si=s[3:])
    elif s.startswith("Form "):
        r = dict(type="form", form=s[5:])
    elif s.startswith("Const Art."):
        r = dict(type="constitution", article=s[10:])
    else:
        ps = parse_citations(s)
        r = ps[0] if ps else None
    _canon_cache[s] = r
    return r

# ---------------------------------------------------------------- corpus index (for hallucination check)

def build_index():
    """Needs the private Version A checkout (tool/data/chunks.jsonl, corpus/index.json); not available in the public repo."""
    chunks = os.path.join(ROOT, "tool", "data", "chunks.jsonl")
    sections = C.defaultdict(set); orders = C.defaultdict(set); forms = set(); arts = set()
    for line in open(chunks, encoding="utf-8"):
        c = json.loads(line)
        st = c["source_type"]
        if st == "legislation":
            name = c["citation"].split(", s.")[0].split(", ")[0]
            k = NAME2KEY.get(name)
            if k and c.get("section"):
                sections[k].add(str(c["section"]).rstrip(".").upper())
            if name == "Constitution of Ireland":
                for a in re.findall(r"Art(?:icle)?\.?\s*(41|42A|42)", c["text"]):
                    arts.add(a.upper())
        elif st == "court_rules":
            m = re.match(r"^(Rules of the Superior Courts|Circuit Court Rules|District Court Rules), O\.(\w+)(?: r\.(\w+))?", c["citation"])
            if m:
                ct = COURT_OF_RULE[m.group(1).lower()]
                orders[ct].add(m.group(2).upper())
                orders[ct + " O." + m.group(2).upper()].add((m.group(3) or "").upper())
            if "S.I. No. 516 of 2026" in c["citation"]:
                for f in re.findall(r"\bForm\s*(\d+[A-Z]{0,3})\b", c["text"]):
                    forms.add(f.upper())
    # SI 516/2026 amends Circuit Court Rules O.59 -> its rules are CCR O.59 rules too
    idx = json.load(open(os.path.join(ROOT, "corpus", "index.json")))
    neutrals = sorted({re.sub(r"\s+", " ", v["citation"].strip()) for v in idx.values() if v.get("citation")})
    out = dict(built_from=["tool/data/chunks.jsonl", "corpus/index.json"],
               statute_sections={k: sorted(v) for k, v in sections.items()},
               rule_orders={k: sorted(v) for k, v in orders.items()},
               si=["516/2026"], forms_si516=sorted(forms), constitution_articles=sorted(arts or {"41", "42A"}),
               neutral_citations=neutrals)
    json.dump(out, open(INDEX_PATH, "w"), indent=0)
    return out

_IDX = None
def corpus_index():
    global _IDX
    if _IDX is None:
        _IDX = json.load(open(INDEX_PATH)) if os.path.exists(INDEX_PATH) else build_index()
        _IDX["_neutral"] = set(_IDX["neutral_citations"])
    return _IDX

def in_corpus(p):
    """True / False / None (None = cannot verify, e.g. law report citation or act we do not hold)."""
    I = corpus_index()
    t = p["type"]
    if t == "statute":
        if p["act"] is None:
            return None
        acts = ["FHPA1976", "FLMSCA1976"] if p["act"] == "1976?" else [p["act"]]
        return any(p["section"] in I["statute_sections"].get(a, []) for a in acts)
    if t == "rule":
        courts = [p["court"]] if p.get("court") else ["RSC", "CCR", "DCR"]
        for ct in courts:
            if p["order"] in I["rule_orders"].get(ct, []):
                if not p.get("rule"):
                    return True
                rules = I["rule_orders"].get(f"{ct} O.{p['order']}", [])
                if p["rule"] in rules or len(rules) <= 1:   # orders scraped as a single page: rule numbers unknown
                    return True
        return False
    if t == "si":
        return p["si"] in I["si"]
    if t == "form":
        return p["form"] in I["forms_si516"]
    if t == "constitution":
        return p["article"] in I["constitution_articles"]
    if t == "case":
        return p["neutral"] in I["_neutral"]
    return None

def hallucination_stats(parsed):
    n = len(parsed); bad = []; unver = 0
    for p in parsed:
        r = in_corpus(p)
        if r is False:
            bad.append(p.get("raw"))
        elif r is None:
            unver += 1
    return dict(n_citations=n, n_hallucinated=len(bad), n_unverifiable=unver, hallucinated=bad)

# ---------------------------------------------------------------- factor taxonomy
# Canonical tags. Statutory letters are shared by s.20(2) FLDA 1996 and s.16(2) FLA 1995.
FACTOR_TAGS = [
    ("a_resources_income", r"\(a\)|income|earning capacity|earnings|financial resources|means\b|salary|wealth|resources"),
    ("b_needs_obligations", r"\(b\)|\bneeds\b|obligations|responsibilit|debts?\b"),
    ("c_standard_of_living", r"\(c\)|standard of living|lifestyle"),
    ("d_age_duration", r"\(d\)|\bage\b|aged|duration|long marriage|short marriage|length of (the )?marriage|years? (of )?marriage|lived together|retire"),
    ("e_disability_health", r"\(e\)|disab|health|medical|illness|stroke|incapacity|surgery"),
    ("f_contributions", r"\(f\)|contribut|home-?mak|homemak|looking after the home|caring for the family|team effort|partnership"),
    ("g_lost_earning_capacity", r"\(g\)|forgone|foregone|forfeited (a |her |his )?(promising )?(academic )?career|lost career|impaired earning|relinquish|career prospects|career suffered|sacrific"),
    ("h_statutory_benefits", r"\(h\)|social welfare|statutory (income|benefit)|state pension|carer.?s allowance"),
    ("i_conduct", r"\(i\)|conduct|misconduct|adulter|violence|abuse"),
    ("j_accommodation", r"\(j\)|accommodation|housing|home for|rehous"),
    ("k_pension_lost_benefits", r"\(k\)|pension|death.in.service|benefit .*forfeit"),
    ("l_third_party_rights", r"\(l\)|rights of (any )?(other )?person|new (spouse|partner|family)|second family|remarri"),
    ("children", r"child|dependent member|s\.?\s?20\(4\)|s\.?\s?16\(4\)|education|school"),
    ("prior_agreement", r"separation agreement|consent|terms of settlement|settlement|s\.?\s?20\(3\)|s\.?\s?16\(3\)|prior (JS|judicial separation)|\bJS (provision|award|order|settlement)|\b(19|20)\d\d JS\b|full and final|foreign agreement|Y\.?G\.? v\.? N\.?G"),
    ("non_disclosure", r"disclos|conceal|hidden|unvouched|undisclosed|information deficit|opaque"),
    ("provenance_inherited_gifted", r"inherit|gift|pre-?marit|provenance|family business|family company|family farm|family-of-origin|family of origin|brought (in)?to the marriage|acquired (before|after) (the )?(marriage|separation)"),
    ("clean_break_finality", r"clean break|finality|full and final"),
    ("change_of_circumstances", r"change (in|of) circumstance|changed circumstances|\bvariation\b(?! of (the )?(family )?trust)|material change"),
    ("business_viability", r"viab|golden goose|destabilis|stability of (the )?business|business (reserves|continuity)|preserv(e|ing) the (farm|business|enterprise)"),
]
FACTOR_RX = [(t, re.compile(p, re.I)) for t, p in FACTOR_TAGS]

def factor_tags(items):
    if isinstance(items, str):
        items = [items]
    tags = set()
    for it in items or []:
        for t, rx in FACTOR_RX:
            if rx.search(str(it)):
                tags.add(t)
    return tags

# ---------------------------------------------------------------- io

def load_jsonl(p):
    out = []
    for i, line in enumerate(open(p, encoding="utf-8")):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out

def pred_range(p):
    r = p.get("range") or [p.get("range_low"), p.get("range_high")]
    lo, hi = (r + [None, None])[:2] if isinstance(r, list) else (None, None)
    pt = p.get("split_pct_to_wife")
    if lo is None and hi is None and pt is not None:
        lo = hi = pt
    if pt is None and lo is not None and hi is not None:
        pt = (lo + hi) / 2
    return pt, lo, hi

def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None

# ---------------------------------------------------------------- outcome

def score_outcome(gold, preds):
    P = {p["id"]: p for p in preds}
    rows = []; agg = C.defaultdict(list)
    test_cits = set()
    for g in gold:
        test_cits.update(g["source"]["dispute_neutral_citations"])
    for g in gold:
        p = P.get(g["id"])
        gg = g["gold"]
        r = dict(id=g["id"], dispute_id=g["dispute_id"], predicted=p is not None)
        if p is None:
            rows.append(r); agg["missing"].append(1); continue
        pt, lo, hi = pred_range(p)
        abstain = bool(p.get("no_overall_split")) or (pt is None and lo is None)
        if gg["score_split"]:
            r["gold_pct"] = gg["split_pct_to_wife"]
            if abstain:
                r["abstained"] = True; agg["split_abstain_on_scored"].append(1)
            else:
                agg["split_abstain_on_scored"].append(0)
                r["abs_error"] = abs(pt - gg["split_pct_to_wife"]); agg["abs_error"].append(r["abs_error"])
                if lo is not None and hi is not None:
                    r["in_range"] = lo - 1e-9 <= gg["split_pct_to_wife"] <= hi + 1e-9
                    r["range_width"] = hi - lo
                    agg["in_range"].append(1 if r["in_range"] else 0); agg["range_width"].append(r["range_width"])
                if not gg.get("low_confidence"):
                    agg["abs_error_high_conf"].append(r["abs_error"])
        elif gg.get("issue_split_pct_to_wife") is not None and not abstain:
            # scope-limited split (home only, pension only, ...): reported separately, never pooled with overall
            r["issue_abs_error"] = abs(pt - gg["issue_split_pct_to_wife"]); agg["issue_abs_error"].append(r["issue_abs_error"])
            if lo is not None and hi is not None:
                agg["issue_in_range"].append(1 if lo <= gg["issue_split_pct_to_wife"] <= hi else 0)
        if gg["no_overall_split"]:
            agg["abstain_correct_on_no_split"].append(1 if abstain else 0)
        gt = set(gg["factor_tags"]); pt_tags = factor_tags(p.get("factors"))
        if gt:
            r["factor_recall"] = len(gt & pt_tags) / len(gt); agg["factor_recall"].append(r["factor_recall"])
        if pt_tags:
            r["factor_precision"] = len(gt & pt_tags) / len(pt_tags); agg["factor_precision"].append(r["factor_precision"])
        parsed = parse_list(p.get("citations"))
        h = hallucination_stats(parsed); r.update({k: v for k, v in h.items()})
        agg["n_cit"].append(h["n_citations"]); agg["n_hall"].append(h["n_hallucinated"])
        own = [x["neutral"] for x in parsed if x["type"] == "case" and x["neutral"] in set(g["source"]["dispute_neutral_citations"])]
        r["cites_own_test_judgment"] = bool(own); agg["self_cite"].append(1 if own else 0)
        rows.append(r)
    n_cit = sum(agg["n_cit"]); n_hall = sum(agg["n_hall"])
    summary = dict(
        n_gold=len(gold), n_predicted=len(gold) - len(agg["missing"]),
        n_split_scored=sum(1 for g in gold if g["gold"]["score_split"]),
        split_mae=mean(agg["abs_error"]), split_mae_high_confidence_gold=mean(agg["abs_error_high_conf"]),
        gold_in_range_rate=mean(agg["in_range"]), mean_range_width=mean(agg["range_width"]),
        abstain_rate_on_scored_split_items=mean(agg["split_abstain_on_scored"]),
        abstain_correct_on_no_overall_split=mean(agg["abstain_correct_on_no_split"]),
        issue_split_mae=mean(agg["issue_abs_error"]), issue_gold_in_range_rate=mean(agg["issue_in_range"]),
        factor_recall=mean(agg["factor_recall"]), factor_precision=mean(agg["factor_precision"]),
        citations_total=n_cit, hallucinated_citations=n_hall,
        hallucinated_rate=round(n_hall / n_cit, 4) if n_cit else None,
        items_citing_own_test_judgment=sum(agg["self_cite"]))
    return summary, rows

# ---------------------------------------------------------------- law QA

def score_lawqa(gold, preds, k=5):
    P = {p["id"]: p for p in preds}
    rows = []; agg = C.defaultdict(list)
    for g in gold:
        p = P.get(g["id"])
        r = dict(id=g["id"], predicted=p is not None)
        if p is None:
            rows.append(r); agg["missing"].append(1); continue
        parsed = parse_list(p.get("citations"))
        topk = [x for x in parsed if x["rank"] < k]
        top1 = [x for x in parsed if x["rank"] == 0]
        gl = g["gold_citations"]; gc = g.get("gold_cases", [])
        if gl:
            hit = [gk for gk in gl if any(matches(x, gk) for x in topk)]
            r["recall_at_5"] = len(hit) / len(gl); agg["recall_at_5"].append(r["recall_at_5"])
            r["exact_section_match_at_5"] = any(matches(x, gk, fine=True) for gk in gl for x in topk)
            r["exact_section_match_at_1"] = any(matches(x, gk, fine=True) for gk in gl for x in top1)
            r["section_match_at_1"] = any(matches(x, gk) for gk in gl for x in top1)
            agg["exact5"].append(1 if r["exact_section_match_at_5"] else 0)
            agg["exact1"].append(1 if r["exact_section_match_at_1"] else 0)
            agg["sec1"].append(1 if r["section_match_at_1"] else 0)
        if gc:
            hitc = [c for c in gc if any(x["type"] == "case" and x["neutral"] == c for x in topk)]
            r["case_recall_at_5"] = len(hitc) / len(gc); agg["case_recall_at_5"].append(r["case_recall_at_5"])
        h = hallucination_stats(parsed); r.update(h)
        agg["n_cit"].append(h["n_citations"]); agg["n_hall"].append(h["n_hallucinated"])
        rows.append(r)
    n_cit = sum(agg["n_cit"]); n_hall = sum(agg["n_hall"])
    summary = dict(n_gold=len(gold), n_predicted=len(gold) - len(agg["missing"]),
                   citation_recall_at_5=mean(agg["recall_at_5"]), exact_section_match_at_5=mean(agg["exact5"]),
                   exact_section_match_at_1=mean(agg["exact1"]), section_match_at_1=mean(agg["sec1"]),
                   case_recall_at_5=mean(agg["case_recall_at_5"]),
                   citations_total=n_cit, hallucinated_citations=n_hall,
                   hallucinated_rate=round(n_hall / n_cit, 4) if n_cit else None)
    return summary, rows

# ---------------------------------------------------------------- cli

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", choices=["outcome", "lawqa", "build-index", "parse"])
    ap.add_argument("text", nargs="?")
    ap.add_argument("--pred"); ap.add_argument("--gold"); ap.add_argument("--json")
    ap.add_argument("--rows", action="store_true", help="print per-item rows")
    a = ap.parse_args()
    if a.task == "build-index":
        I = build_index(); print(json.dumps({k: (len(v) if hasattr(v, "__len__") else v) for k, v in I.items()}, indent=1)); return
    if a.task == "parse":
        for p in parse_citations(a.text or sys.stdin.read()):
            p["key"] = key_fine(p); p["in_corpus"] = in_corpus(p); print(json.dumps(p))
        return
    if not a.pred:
        ap.error("--pred is required")
    gold = load_jsonl(a.gold or os.path.join(HERE, "outcome_test.jsonl" if a.task == "outcome" else "law_qa.jsonl"))
    preds = load_jsonl(a.pred)
    systems = sorted({p.get("system", "?") for p in preds})
    summary, rows = (score_outcome if a.task == "outcome" else score_lawqa)(gold, preds)
    summary["systems_in_file"] = systems
    print(json.dumps(summary, indent=1))
    if a.rows:
        for r in rows: print(json.dumps(r))
    if a.json:
        json.dump(dict(summary=summary, rows=rows), open(a.json, "w"), indent=1)

if __name__ == "__main__":
    main()
