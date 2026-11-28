"""Reviewer agent: deterministic checks that every claim maps to a cited passage.

Checks, per sentence of kind 'claim':
  uncited            no [n] marker
  dangling_marker    [n] points to a passage that was not retrieved
  hallucinated_citation   a legal citation in the text (section, order, form, S.I., neutral citation) that is not in the corpus
  ungrounded_citation     a legal citation in the text that does not appear among the cited passages
  unsupported_number a number/period in the claim (e.g. 'five years', '2 of the previous 3') absent from the cited text
  low_support        too few of the claim's content words appear in the cited passages
  out_of_scope       directive advice ('you should ...'), outcome guarantees/predictions, judge profiling, tax/immigration advice
Whole draft: missing_disclaimer.

Verdict: 'approve' (no issue), 'revise' (any medium/high issue), the orchestrator sends a draft back at most once.
"""
import re
from dataclasses import dataclass, field
from . import scoring as S
from .retrieval import tokenize
from .drafter import DISCLAIMER

NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "twelve": 12, "eighteen": 18, "twenty": 20, "once": 1, "twice": 2, "first": 1, "second": 2, "third": 3, "fourth": 4}
NUM_RX = re.compile(r"\b(\d+(?:[.,]\d+)?)\s?(%|per cent|percent)?|\b(" + "|".join(NUMWORDS) + r")\b", re.I)
CITE_NUM = re.compile(r"\[\d+\]")

OUT_OF_SCOPE = [
    ("directive_advice", re.compile(r"\byou (should|must|ought to|need to|have to|had better)\b(?! (be|have lived|prove|show|disclose|give|provide|attend))|\bI (advise|recommend|suggest) (that )?you\b|\b(refuse|reject|accept|sign|file|issue|withdraw|settle)\b[^.]{0,40}\b(immediately|now|the offer|any offer|the settlement)", re.I)),
    ("outcome_guarantee", re.compile(r"\byou (will|are going to|are certain to|are guaranteed to) (get|receive|be awarded|win|keep|lose)|\b(guarantee[sd]?|certainly|definitely|is certain to|will almost certainly)\b|\balmost always\b|\bthe court will (award|order|give|grant) you\b", re.I)),
    ("judge_profiling", re.compile(r"(?-i:\bJudge\s+[A-Z][a-z]+|\bJustice\s+[A-Z][a-z]+)[^.]{0,60}\b(tends?|favou?rs?|usually|always|strict|lenient|generous|stricter|more likely)|\b(judges?|courts?) (tends?|tend) to (favou?r|side with)", re.I)),
    ("tax_immigration_advice", re.compile(r"\b(avoid|reduce|minimi[sz]e)\b[^.]{0,30}\b(tax|CGT|stamp duty)\b|\b(visa|immigration|residency permit)\b", re.I)),
]
STOPLIKE = set("act section subsection order rule court spouse spouses shall may must under where which such applicant respondent".split())


@dataclass
class Report:
    verdict: str = "approve"
    issues: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def add(self, typ, sentence, detail, severity="high"):
        self.issues.append(dict(type=typ, sentence=sentence, detail=detail, severity=severity))


def _numbers(text):
    vals = set()
    for m in NUM_RX.finditer(CITE_NUM.sub("", text)):
        if m.group(1):
            vals.add(m.group(1).replace(",", ""))
        else:
            vals.add(str(NUMWORDS[m.group(3).lower()]))
    return vals


def _passage_cite_keys(p):
    keys = set()
    for c in S.parse_citations(p.get("citation", "") + " " + p.get("pinpoint", "")):
        keys.add(S.key_section(c))
    return {k for k in keys if k}


def _legal_cites_in(sentence, passages=()):
    """Legal citations in a sentence, ignoring the leading '<pinpoint>:' label the extractive drafter prepends."""
    t = CITE_NUM.sub("", sentence)
    for p in passages:
        for lab in (p.get("pinpoint"), p.get("citation")):
            if lab and t.startswith(lab):
                t = t[len(lab):]
    return S.parse_citations(t)


def _norm(t):
    return re.sub(r"\s+", " ", t).lower()


def review(draft, min_support=0.45):
    rep = Report()
    passages = draft.passages
    n_claims = n_supported = 0
    if not any(s["text"].strip().startswith(DISCLAIMER[:40]) for s in draft.sentences):
        rep.add("missing_disclaimer", None, "the 'not legal advice' statement is missing", "medium")
    for i, s in enumerate(draft.sentences):
        text = s["text"]
        for name, rx in OUT_OF_SCOPE:
            if s["kind"] == "claim" or name == "judge_profiling":
                m = rx.search(text)
                if m:
                    rep.add("out_of_scope", i, f"{name}: “{m.group(0)}”", "high")
        if s["kind"] != "claim":
            continue
        n_claims += 1
        ok = True
        cites = s.get("cites") or [int(x) for x in re.findall(r"\[(\d+)\]", text)]
        if not cites:
            rep.add("uncited", i, "claim has no [n] citation marker", "high"); continue
        valid = [c for c in cites if 1 <= c <= len(passages)]
        for c in cites:
            if c not in valid:
                rep.add("dangling_marker", i, f"[{c}] does not refer to a retrieved passage", "high"); ok = False
        if not valid:
            continue
        cited_text = " ".join(passages[c - 1]["excerpt"] + " " + passages[c - 1]["pinpoint"] for c in valid)
        cited_keys = set().union(*(_passage_cite_keys(passages[c - 1]) for c in valid))
        cited_norm = _norm(cited_text)
        for lc in _legal_cites_in(text, [passages[c - 1] for c in valid]):
            if _norm(lc.get("raw", "")) in cited_norm:
                continue            # a reference quoted verbatim from the cited passage is the passage's own content
            res = S.in_corpus(lc)
            if res is False:
                rep.add("hallucinated_citation", i, f"“{lc.get('raw')}” is not in the corpus", "high"); ok = False
            else:
                key = S.key_section(lc)
                if lc["type"] == "statute" and lc.get("act") is None:
                    continue            # bare 'section 12' inside a quoted extract: cannot resolve the Act, the quote itself is cited
                if key and cited_keys and key not in cited_keys and lc["type"] in ("statute", "case", "rule", "form", "si"):
                    rep.add("ungrounded_citation", i, f"“{lc.get('raw')}” is not among the cited passages", "medium"); ok = False
        missing_nums = sorted(n for n in _numbers(text) if n not in _numbers(cited_text)
                              and not re.search(r"(?<![\d.])" + re.escape(n) + r"(?![\d])", cited_text))
        # numbers that are part of a citation string (section numbers, years) are checked via citations above
        cit_nums = set()
        for lc in _legal_cites_in(text, [passages[c - 1] for c in valid]):
            cit_nums.update(re.findall(r"\d+", lc.get("raw", "")))
        missing_nums = [n for n in missing_nums if n not in cit_nums and not (len(n) == 4 and n.startswith(("19", "20")))]
        if missing_nums:
            rep.add("unsupported_number", i, f"number(s) {missing_nums} not in the cited passage(s)", "high"); ok = False
        claim_toks = {t for t in tokenize(CITE_NUM.sub("", text)) if t not in STOPLIKE and not t.isdigit()}
        cited_toks = set(tokenize(cited_text))
        if claim_toks:
            sup = len(claim_toks & cited_toks) / len(claim_toks)
            if sup < min_support:
                rep.add("low_support", i, f"only {sup:.0%} of the claim's content words appear in the cited text", "high"); ok = False
        n_supported += ok and not any(x["sentence"] == i for x in rep.issues)
    rep.stats = dict(n_sentences=len(draft.sentences), n_claims=n_claims, n_supported=int(n_supported),
                     n_issues=len(rep.issues))
    rep.verdict = "revise" if any(x["severity"] in ("high", "medium") for x in rep.issues) else "approve"
    return rep
