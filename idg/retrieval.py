"""Retrieval core, adapted from the Version A tool (BM25 + optional dense, reciprocal-rank fusion).

Two ways to get a searcher:
  * PublicSearcher(path)  - offline, BM25-only, built in memory from data/public/legislation_chunks.jsonl
                            (statutes and court rules only). This is what CI and the default demo use.
  * the full local index  - see idg.researcher.load_backend(): wraps the Version A Searcher (statutes, rules,
                            judgments, guidance; hybrid BM25 + bge-small) when IDG_TOOL_DIR points at a local checkout.
"""
import json, math, os, pickle, re, glob
from collections import Counter, defaultdict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
INDEX = os.path.join(DATA, "index")
CHUNKS = os.path.join(DATA, "chunks.jsonl")
EMBED_MODEL = os.environ.get("IDT_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
MODEL_DIR = os.path.join(DATA, "models")

# ------------------------------------------------------------- tokenising

try:
    import snowballstemmer
    import functools
    _stem = functools.lru_cache(maxsize=200000)(snowballstemmer.stemmer("english").stemWord)
except Exception:              # stemmer optional
    _stem = lambda w: w

STOP = set("""a an and are as at be by for from has have he her his i in is it its of on or that the
their them they this to was were which with will would shall may not no such any all been being than
there these those if so do does did also into upon under other said where when who whom what""".split())

SEC = re.compile(r"\b(?:s|ss|sec|section|sections)\.?\s*(\d{1,4}[a-z]?)\b", re.I)
ORDER = re.compile(r"\b(?:o|order)\.?\s*(\d{1,3}[a-z]?)\b", re.I)

def tokenize(text):
    t = text.lower()
    t = SEC.sub(lambda m: f" sec{m.group(1)} ", t)
    t = ORDER.sub(lambda m: f" order{m.group(1)} ", t)
    t = re.sub(r"\[(\d{4})\]\s*ie(hc|sc|ca|cc|scdet)\s*(\d+)", r" \1ie\2\3 ", t)
    toks = re.findall(r"[a-z0-9]+", t)
    return [_stem(w) for w in toks if w not in STOP and len(w) > 1]

# ------------------------------------------------------------- query expansion
# Lay wording -> the statutory vocabulary used in the Acts and judgments. Added to the BM25 query only
# (the dense model already handles paraphrase). These are general synonyms for concepts, not answers:
# no section numbers or case names are injected.
EXPANSIONS = [
    (r"\binherit|\bbequest|\blegacy\b|\bestate of (his|her|a) (late )?(parent|father|mother)",
     "inheritance inherited gift property financial resources likely to have in the foreseeable future"),
    (r"\bfamily home|\bmatrimonial home|\bmarital home|\bthe house\b|\bour home\b",
     "family home right to occupy exclusion other spouse sale of the family home property adjustment order transfer"),
    (r"\bstay.at.home|\bhomemak|\bhousewife|\bhousehusband|\bwork in the home",
     "looking after the home caring for the family contribution welfare of the family"),
    (r"\b(gave|give|giving) up (a |her |his |their )?(career|job|work)|\bcareer break",
     "earning capacity relinquished foregone remunerative activity look after the home"),
    (r"\bnew (partner|spouse|wife|husband)|\bcohabit|\bremarr",
     "rights of any person other than the spouses remarried civil partnership"),
    (r"\bfactors?\b|\bconsiderations?\b|\bcriteria\b",
     "have regard to the following matters"),
    (r"\bconduct\b|\bmisbehaviou?r|\badultery|\bblame",
     "conduct unjust to disregard"),
    (r"\bpension",
     "pension adjustment order pension scheme benefit"),
    (r"\bmaintenance\b|\bspousal support\b|\bsupport payments?",
     "periodical payments maintenance order"),
    (r"\bsell|\bsale\b|\bmortgage",
     "sale conveyance consent of the other spouse"),
]
EXP_RX = [(re.compile(p, re.I), t) for p, t in EXPANSIONS]

def expand_query(q):
    extra = [t for rx, t in EXP_RX if rx.search(q)]
    return (q + " " + " ".join(extra)) if extra else q

# ------------------------------------------------------------- pinpointing
PARA_RX = re.compile(r"^\(\s?([a-z]{1,4})\s?\)\s*(.+)$", re.M)

def pinpoint(c, query, min_overlap=2):
    """For a statute passage that is a lettered list (e.g. s.20(2)(a)-(l)), return the citation narrowed to the
    paragraph that best matches the query, e.g. 'Family Law (Divorce) Act 1996, s.20(2)(f)'. Returns the
    passage citation unchanged when the passage is not a list or no paragraph clearly matches."""
    cit = c["citation"]
    if c["source_type"] != "legislation":
        return cit
    m = re.match(r"^(.*?, s\.\d+[A-Z]*\(\d+[A-Z]*\))", cit)
    if not m:
        return cit
    q = set(tokenize(expand_query(query)))
    best, bs, last = None, 0, None
    for pm in PARA_RX.finditer(c["text"]):
        letter, body = pm.group(1), pm.group(2)
        roman = re.fullmatch(r"[ivx]+", letter) and not (len(letter) == 1 and last and ord(letter) == ord(last) + 1)
        if roman and last:
            label = f"({last})({letter})"
        elif len(letter) == 1:
            label = f"({letter})"; last = letter
        else:
            continue
        ov = len(q & set(tokenize(body)))
        if ov > bs:
            best, bs = label, ov
    if best and bs >= min_overlap:
        return f"{m.group(1)}{best}"
    return cit

# ------------------------------------------------------------- BM25

class BM25:
    def __init__(self, docs_tokens, k1=1.4, b=0.75):
        self.k1, self.b = k1, b
        self.N = len(docs_tokens)
        self.dl = np.array([len(d) for d in docs_tokens], dtype=np.float32)
        self.avgdl = float(self.dl.mean())
        post = defaultdict(lambda: ([], []))
        for i, d in enumerate(docs_tokens):
            for w, c in Counter(d).items():
                post[w][0].append(i); post[w][1].append(c)
        self.post = {w: (np.array(a, dtype=np.int32), np.array(c, dtype=np.float32)) for w, (a, c) in post.items()}
        self.idf = {w: math.log(1 + (self.N - len(a) + 0.5) / (len(a) + 0.5)) for w, (a, _) in self.post.items()}

    def scores(self, q_tokens):
        s = np.zeros(self.N, dtype=np.float32)
        norm = self.k1 * (1 - self.b + self.b * self.dl / self.avgdl)
        for w in set(q_tokens):
            if w not in self.post:
                continue
            ids, tf = self.post[w]
            s[ids] += self.idf[w] * tf * (self.k1 + 1) / (tf + norm[ids])
        return s

# ------------------------------------------------------------- loading

def load_chunks():
    with open(CHUNKS, encoding="utf-8") as f:
        return [json.loads(l) for l in f]

_embedder = None
def embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding
        _embedder = TextEmbedding(EMBED_MODEL, cache_dir=MODEL_DIR)
    return _embedder

def load_embeddings(n):
    meta_p = os.path.join(INDEX, "emb_meta.json")
    if not os.path.exists(meta_p):
        return None
    meta = json.load(open(meta_p))
    parts = sorted(glob.glob(os.path.join(INDEX, "emb_[0-9]*.npy")), key=lambda p: int(re.findall(r"emb_(\d+)", p)[0]))
    if not parts:
        return None
    E = np.concatenate([np.load(p) for p in parts])
    if E.shape[0] != n:
        return None            # incomplete -> BM25 only
    return E

# ------------------------------------------------------------- boosts

def boost(c):
    st = c["source_type"]
    if st == "legislation":
        b = 1.30
        if "commencement-status" in c.get("file", "") or "(annotations)" in c["citation"]:
            b = 1.0
    elif st == "court_rules":
        b = 1.12
    elif st == "judgment":
        b = {"SC": 1.20, "CA": 1.14, "HC": 1.06, "CC": 1.0}.get(c.get("authority_level"), 1.0)
        if c.get("determination"):      # SC leave-to-appeal determinations: SC, but not merits rulings
            b = 1.0
    elif st == "guidance":
        b = 1.0
    elif st == "lrc_reports":
        b = 0.92
    else:                               # debates
        b = 0.88
    if c.get("superseded"):
        b *= 0.6
    return b

# ------------------------------------------------------------- searcher

class Searcher:
    """variant='full' (default) or 'eval' (data/index_eval/: TEST-dispute judgments and passages citing them
    removed; built by build_index.py --eval-variant). expand=True adds legal synonyms to the query (see EXPANSIONS)."""
    def __init__(self, use_dense=True, variant="full", expand=True):
        self.chunks = load_chunks()
        self.variant, self.expand = variant, expand
        E = load_embeddings(len(self.chunks)) if use_dense else None
        if variant == "eval":
            d = os.path.join(DATA, "index_eval")
            rows = np.load(os.path.join(d, "rows.npy"))
            with open(os.path.join(d, "bm25.pkl"), "rb") as f:
                self.bm25 = pickle.load(f)
            if self.bm25.N != len(rows):
                raise RuntimeError("index_eval is stale: re-run build_index.py --eval-variant")
            self.chunks = [self.chunks[i] for i in rows]
            E = E[rows] if E is not None else None
        else:
            with open(os.path.join(INDEX, "bm25.pkl"), "rb") as f:
                self.bm25 = pickle.load(f)
            if self.bm25.N != len(self.chunks):
                raise RuntimeError("bm25.pkl is stale: re-run build_index.py --bm25")
        self.E = E
        self._part_of = {}
        for c in self.chunks:
            for pid in c.get("standalone_of", []):
                self._part_of.setdefault(pid, []).append(c["id"])
        self.boosts = np.array([boost(c) for c in self.chunks], dtype=np.float32)
        self.mode = "hybrid" if self.E is not None else "bm25-only"

    def search(self, query, k=5, pool=200, rrf_k=60, per_doc=2, source_types=None, diversify=False,
               per_doc_key="file", expand=None, min_law=2):
        """per_doc_key='file' caps passages per document (a whole Act counts as one document);
        'section' caps per statute section instead (judgments and other sources still per document)."""
        n = len(self.chunks)
        expand = self.expand if expand is None else expand
        bm = self.bm25.scores(tokenize(expand_query(query) if expand else query))
        lists = [np.argsort(-bm)[:pool]]
        dense = None
        if self.E is not None:
            qv = np.array(list(embedder().query_embed([query]))[0], dtype=np.float32)
            dense = self.E @ qv
            lists.append(np.argsort(-dense)[:pool])
        fused = np.zeros(n, dtype=np.float32)
        for lst in lists:
            for r, i in enumerate(lst):
                fused[i] += 1.0 / (rrf_k + r + 1)
        fused *= self.boosts
        order = [int(i) for i in np.argsort(-fused) if fused[i] > 0]
        out, per, covered = [], Counter(), set()
        want = set(source_types) if source_types else None
        for i in order:
            c = self.chunks[i]
            if want and c["source_type"] not in want:
                continue
            # a standalone list passage and the part-passages it was assembled from are the same text
            if c["id"] in covered:
                continue
            key = c.get("file")
            if per_doc_key == "section" and c["source_type"] in ("legislation", "court_rules"):
                key = (key, c.get("section") or c["citation"])
            if per_doc and per[key] >= per_doc:
                continue
            per[key] += 1
            covered.add(c["id"]); covered.update(c.get("standalone_of", []))
            if not c.get("standalone"):
                covered.update(self._part_of.get(c["id"], []))
            out.append(dict(c, score=float(fused[i]), bm25=float(bm[i]),
                            dense=float(dense[i]) if dense is not None else None))
            if len(out) >= (k * 4 if diversify else k):
                break
        if diversify:
            out = diversify_types(out, k, min_law=min_law)
        return out[:k]

LAW = ("legislation", "court_rules")

def diversify_types(results, k, min_law=1):
    """Guarantee (if available in the candidate pool) at least `min_law` statute/rule passages and one judgment
    in top-k, preserving fused order otherwise. A promoted passage replaces the lowest-ranked passage whose
    type is over-represented (never the only judgment)."""
    top = list(results[:k]); rest = list(results[k:])
    def promote(ts, protect):
        cand = next((r for r in rest if r["source_type"] in ts), None)
        if not cand:
            return False
        cnt = Counter(r["source_type"] for r in top)
        for j in range(len(top) - 1, -1, -1):
            st = top[j]["source_type"]
            if st in ts or st in protect:
                continue
            if cnt[st] > 1 or st not in LAW + ("judgment",):
                top[j] = cand; rest.remove(cand)
                top.sort(key=lambda r: -r["score"]); return True
        return False
    while sum(r["source_type"] in LAW for r in top) < min_law:
        if not promote(LAW, ("judgment",) if sum(r["source_type"] == "judgment" for r in top) <= 1 else ()):
            break
    if not any(r["source_type"] == "judgment" for r in top):
        promote(("judgment",), LAW if sum(r["source_type"] in LAW for r in top) <= min_law else ())
    return top


class PublicSearcher(Searcher):
    """In-memory BM25-only searcher over the public passages (no judgments, no embeddings, no network)."""
    def __init__(self, path=None, expand=True):
        path = path or os.path.join(DATA, "public", "legislation_chunks.jsonl")
        with open(path, encoding="utf-8") as f:
            self.chunks = [json.loads(l) for l in f if l.strip()]
        self.variant, self.expand = "public", expand
        self.bm25 = BM25([tokenize(c["citation"] + " " + c["text"]) for c in self.chunks])
        self.E = None
        self._part_of = {}
        for c in self.chunks:
            for pid in c.get("standalone_of", []):
                self._part_of.setdefault(pid, []).append(c["id"])
        self.boosts = np.array([boost(c) for c in self.chunks], dtype=np.float32)
        self.mode = "bm25-only"
