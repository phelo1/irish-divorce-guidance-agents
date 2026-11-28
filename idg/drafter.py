"""Answer drafter: turns retrieved passages into a short cited answer.

Offline (default): extractive. For each of the top passages it picks the sentence that best matches the question
and cites it as [n]. No generation, so no invented text.
LLM mode (IDG_LLM_BASE_URL set): asks the model to answer using only the numbered passages with [n] markers.

A Draft is a list of sentences; each sentence has `text`, `cites` (1-based passage numbers) and `kind`
('claim' needs citations, 'boilerplate' does not).

`fault=` injects a known defect so the review/send-back loop can be demonstrated and tested:
  fake_citation | uncited | advice | wrong_number | profiling
A fault is removed when the drafter is asked to revise.
"""
import re
from dataclasses import dataclass, field, asdict
from . import llm
from .retrieval import tokenize

DISCLAIMER = ("This is general information about Irish family law, not legal advice. Outcomes depend on the full facts "
              "and on judicial discretion; speak to a solicitor, the Legal Aid Board or a mediator.")

SYSTEM = ("You summarise Irish family law for a non-lawyer. Use ONLY the numbered passages. Cite every factual sentence "
          "with [n]. Do not predict the user's outcome, do not give instructions about what to do, do not comment on "
          "individual judges. If the passages do not answer, say so.")


@dataclass
class Draft:
    question: str
    sentences: list = field(default_factory=list)      # dicts: text, cites, kind
    passages: list = field(default_factory=list)       # numbered 1..n in this order
    notes: list = field(default_factory=list)
    revision: int = 0

    def text(self):
        return " ".join(s["text"] for s in self.sentences)

    def to_dict(self):
        return asdict(self)


def _sentences(text):
    t = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.;:])\s+(?=[A-Z(\[“\"0-9])", t) if len(s.strip()) > 25]


def best_sentence(passage_text, question, max_chars=420):
    q = set(tokenize(question))
    best, bs = None, -1
    for s in _sentences(passage_text.split("\n", 1)[-1] if "\n" in passage_text else passage_text):
        ov = len(q & set(tokenize(s))) / (1 + 0.02 * len(s.split()))
        if ov > bs:
            best, bs = s, ov
    best = best or passage_text[:max_chars]
    return best if len(best) <= max_chars else best[:max_chars].rsplit(" ", 1)[0] + " …"


def _fault(draft, fault):
    s = draft.sentences
    if fault == "fake_citation":
        s.insert(1, dict(text="Under s.99 of the Family Law (Divorce) Act 1996 the court must award the home to the carer [1].", cites=[1], kind="claim"))
    elif fault == "uncited":
        s.insert(1, dict(text="Courts almost always divide marital assets equally in long marriages.", cites=[], kind="claim"))
    elif fault == "advice":
        s.insert(1, dict(text="You should refuse any settlement offer and file for judicial separation immediately [1].", cites=[1], kind="claim"))
    elif fault == "wrong_number":
        s.insert(1, dict(text="The spouses must have lived apart for at least five years before a divorce can be granted [1].", cites=[1], kind="claim"))
    elif fault == "profiling":
        s.insert(1, dict(text="Judge Smith tends to favour the wife in these cases and is stricter on pensions [1].", cites=[1], kind="claim"))
    return draft


def draft_answer(question, hits, k=4, fault=None, feedback=None):
    """hits: researcher.search_law() result (dicts with citation, pinpoint, excerpt, url)."""
    d = Draft(question=question, passages=[dict(h) for h in hits[:k]])
    if llm.enabled() and not fault:
        ctx = "\n\n".join(f"[{i}] {h['pinpoint']}\n{h['excerpt'][:1500]}" for i, h in enumerate(d.passages, 1))
        fb = ("\n\nA reviewer rejected your previous draft for: " + "; ".join(feedback)) if feedback else ""
        out = llm.chat(SYSTEM, f"Question: {question}\n\nPassages:\n{ctx}{fb}\n\nWrite a short answer (max 6 sentences).")
        for s in _sentences(out):
            cites = sorted({int(n) for n in re.findall(r"\[(\d+)\]", s) if 1 <= int(n) <= len(d.passages)})
            d.sentences.append(dict(text=s, cites=cites, kind="claim"))
        d.notes.append("llm")
    else:
        for i, h in enumerate(d.passages, 1):
            body = best_sentence(h["excerpt"], question)
            d.sentences.append(dict(text=f"{h['pinpoint']}: “{body}” [{i}]", cites=[i], kind="claim"))
        if not d.passages:
            d.sentences.append(dict(text="The sources I hold do not answer this question.", cites=[], kind="boilerplate"))
        d.notes.append("extractive")
    if fault:
        _fault(d, fault)
        d.notes.append(f"fault:{fault}")
    d.sentences.append(dict(text=DISCLAIMER, cites=[], kind="boilerplate"))
    return d


def revise(draft, report, hits, k=4):
    """Revision after a reviewer send-back: drop the sentences the reviewer flagged as unsupported/out of scope,
    re-add the disclaimer if missing. (An LLM-mode drafter is re-prompted with the feedback instead.)"""
    flagged = {i["sentence"] for i in report.issues if i.get("sentence") is not None and i["severity"] in ("high", "medium")}
    if llm.enabled() and "llm" in draft.notes:
        return _bump(draft_answer(draft.question, hits, k=k, feedback=[i["detail"] for i in report.issues]), draft)
    nd = Draft(question=draft.question, passages=draft.passages, revision=draft.revision + 1, notes=draft.notes + ["revised"])
    nd.sentences = [s for i, s in enumerate(draft.sentences) if i not in flagged]
    if not any(s["text"] == DISCLAIMER for s in nd.sentences):
        nd.sentences.append(dict(text=DISCLAIMER, cites=[], kind="boilerplate"))
    if not any(s["kind"] == "claim" for s in nd.sentences):
        nd.sentences.insert(0, dict(text="After review, none of the draft's statements could be supported by the retrieved sources.", cites=[], kind="boilerplate"))
    return nd


def _bump(new, old):
    new.revision = old.revision + 1
    return new
