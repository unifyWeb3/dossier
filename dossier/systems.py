"""Retrieval arms. All arms share: chunks (SelfGraph chunk_text defaults, 512 tok / 64 overlap), answer prompt,
context token budget, LLM, temperature 0."""
import hashlib, json, math, re, time, unicodedata
from collections import defaultdict
from pathlib import Path
import numpy as np
from selfgraph.extraction.chunking import chunk_text, count_tokens
from dossier.common import *

BUDGET = 3000   # context tokens, identical for every arm
EMB_MODEL = "BAAI/bge-small-en-v1.5"
QPREFIX = "Represent this sentence for searching relevant passages: "

PROMPT = """Answer the question using only the numbered records below. Answer briefly and cite the records you used as [n].
If the records do not support an answer, answer "Insufficient information".
End your reply with exactly: The answer to the question is "<answer>"

Records:
{context}

Question: {question}"""


class Store:
    """Local chunk list = the same text/chunking SelfGraph stored; plus bge embeddings in a FAISS flat index."""
    def __init__(self, ids=None):
        import faiss
        from sentence_transformers import SentenceTransformer
        # Corpus scope: the evidence articles of the selected split (what `make ingest` loads into HydraDB). Every arm uses exactly this set.
        ids = ids if ids is not None else eval_ids()
        done = set(evidence_urls(ids))
        self.arts = {a["url"]: a for a in corpus() if a["url"] in done}
        self.chunks = []  # dicts: url, text
        for a in self.arts.values():
            for c in chunk_text(f'{a["title"]}\n\n{a["body"]}'):
                self.chunks.append({"url": a["url"], "text": c.text})
        self.by_url = {}
        for i, c in enumerate(self.chunks):
            self.by_url.setdefault(c["url"], []).append(i)
        self.key = {c["text"][:120]: c["url"] for c in self.chunks}
        self.model = SentenceTransformer(EMB_MODEL, device="cpu")
        tag = hashlib.sha1("\n".join(sorted(done)).encode()).hexdigest()[:12]
        f = ROOT / f"artifacts/chunk_emb_{tag}.npy"
        legacy = ROOT / "artifacts/chunk_emb.npy"
        if not f.exists() and tag == hashlib.sha1("\n".join(sorted(evidence_urls(eval_ids()))).encode()).hexdigest()[:12] and legacy.exists():
            f = legacy   # the committed test-corpus cache predates per-split names
        if f.exists() and np.load(f).shape[0] == len(self.chunks):
            self.emb = np.load(f)
        else:
            self.emb = self.model.encode([c["text"] for c in self.chunks], batch_size=32, normalize_embeddings=True,
                                         show_progress_bar=False).astype("float32")
            np.save(f, self.emb)
        self.index = faiss.IndexFlatIP(self.emb.shape[1]); self.index.add(self.emb)
        srcs = sorted({a["source"] for a in self.arts.values()})
        self.outlets = {}
        for s in srcs:
            for al in {s, re.split(r"\s[|\-]\s", s)[0].strip()}:
                self.outlets[al.lower()] = s

    def qvec(self, q):
        return self.model.encode([QPREFIX + q], normalize_embeddings=True).astype("float32")

    def named_outlets(self, q):
        ql = q.lower(); found = []
        for al in sorted(self.outlets, key=len, reverse=True):
            if re.search(r"(?<![a-z])" + re.escape(al) + r"(?![a-z])", ql) and self.outlets[al] not in found:
                found.append(self.outlets[al])
        return found

    def header(self, url):
        a = self.arts[url]; return f'{a["source"]} | {a["published_at"][:10]} | {a["title"]}'

    def pack(self, chunk_ids, budget=BUDGET):
        """Number chunks [1..n] (header + text) until the token budget; returns (context, urls_in_order)."""
        ctx, urls, _ = self.pack_ids(chunk_ids, budget)
        return ctx, urls

    def pack_ids(self, chunk_ids, budget=BUDGET):
        """As pack(), also returning the chunk ids that made it into the context."""
        parts, urls, kept, used = [], [], [], 0
        for ci in chunk_ids:
            c = self.chunks[ci]; txt = f'[{len(parts)+1}] {self.header(c["url"])}\n{c["text"]}'
            t = count_tokens(txt)
            if used + t > budget:
                if parts: break
                txt = txt[: budget * 3]; t = budget
            parts.append(txt); urls.append(c["url"]); kept.append(ci); used += t
        return "\n\n".join(parts), urls, kept

    def vector_ids(self, q, k=60, allowed=None):
        D, I = self.index.search(self.qvec(q), len(self.chunks) if allowed else k)
        ids = [int(i) for i in I[0]]
        if allowed is not None:
            ids = [i for i in ids if i in allowed]
        return ids[:k]


def retrieve_vector(store, q):
    ctx, urls, kept = store.pack_ids(store.vector_ids(q))
    return {"context": ctx, "urls": urls, "kept": kept, "path": {"kind": "vector top-k"}}


GRAPH_INDEX = ROOT / "artifacts/graph_index.json"

_MONTHS = frozenset("january february march april may june july august september october november december".split())
_DAYS = frozenset("monday tuesday wednesday thursday friday saturday sunday".split())
# Capitalized words that are question scaffolding, not names. `norm_entity` lowercases before this check.
_ENTITY_STOP = _MONTHS | _DAYS | frozenset("""
the a an and or but if then than that this these those which what who whom whose when where why how
did does do is are was were has have had be been being will would can could should may might must
according article articles report reports reported news latest new first last next previous
company companies firm firms business businesses ceo president chief executive
one two three four five six seven eight nine ten hundred thousand million billion trillion
first second third fourth fifth sixth seventh eighth ninth tenth
""".split())
_CAP = re.compile(r"[A-Z][\w&.'’-]*(?:\s+[A-Z][\w&.'’-]*){0,5}")


def norm_entity(s):
    """Lowercase, straighten quotes, trim punctuation, drop a possessive: 'Google’s' -> 'google'."""
    s = unicodedata.normalize("NFKC", str(s)).lower()
    s = s.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'}))
    s = re.sub(r"^[\s\"'(\[]+|[\s\"'),.;:!?]+$", "", s)
    s = re.sub(r"'s$", "", s)
    return re.sub(r"\s+", " ", s).strip()


class GraphIndex:
    """Entity -> article links exported from the graph (scripts/build_graph_index.py).

    This is the graph's memory of what each article is about. Query mentions are matched by exact
    normalized name; articles are scored by the IDF of the query names they carry, so a rare
    company in the question weighs more than a country that every article mentions.
    """
    def __init__(self, path=GRAPH_INDEX, outlet_names=()):
        d = json.loads(Path(path).read_text())
        self.built_at = d.get("built_at")
        self.sources = {k: set(v) for k, v in d["entity_sources"].items()}
        outlets = [frozenset(norm_entity(o).split()) for o in outlet_names]
        outlets = [o for o in outlets if o]
        self.name = defaultdict(set)
        for e in d["entities"]:
            if e["type"] in ("Outlet", "Article") or e["id"] not in self.sources:
                continue
            for n in [e["name"], *(e["aliases"] or [])]:
                k = norm_entity(n)
                toks = frozenset(k.split())
                if (len(k) >= 2 and k not in _ENTITY_STOP and not k[0].isdigit()
                        and not any(toks <= o for o in outlets)):
                    self.name[k].add(e["id"])

    def matches(self, q, corpus_urls):
        """[(normalized name, [(entity id, idf), ...])] for each capitalized span that links into the corpus."""
        n = len(corpus_urls)
        out, seen = [], set()
        for m in _CAP.finditer(q):
            k = norm_entity(m.group(0))
            if len(k) < 2 or k in seen or k in _ENTITY_STOP or k[0].isdigit():
                continue
            seen.add(k)
            found = []
            for eid in sorted(self.name.get(k, ())):   # deterministic: set order varies with PYTHONHASHSEED
                urls = self.sources[eid] & corpus_urls
                if urls:
                    found.append((eid, math.log((n + 1) / (len(urls) + 0.5))))
            if found:
                out.append((k, sorted(found, key=lambda t: (-t[1], t[0]))))
        return out

    def article_scores(self, q, corpus_urls):
        """{article url: IDF-weighted count of the query entities the article carries}, and the matches."""
        per_url = defaultdict(float)
        names = []
        for k, found in self.matches(q, corpus_urls):
            best = {}
            for eid, idf in found:
                for u in sorted(self.sources[eid] & corpus_urls):   # sorted: float sums must not depend on set order
                    best[u] = max(best.get(u, 0.0), idf)
            for u in sorted(best):
                per_url[u] += best[u]
            names.append({"name": k, "entities": [(eid, round(idf, 2)) for eid, idf in found[:3]]})
        return per_url, names


def _best_chunks(store, urls, q):
    """The best-matching chunk of each article, by cosine to the question."""
    qv = store.qvec(q)[0]
    out = {}
    for u in sorted(urls):
        ids = store.by_url.get(u)
        if ids:
            i = max(ids, key=lambda i: (float(store.emb[i] @ qv), -i))   # lowest chunk id wins an exact tie
            out[u] = (float(store.emb[i] @ qv), i)
    return out


def pack_articles(store, q, candidates, priority=(), score=None):
    """One chunk per article: priority articles first, then by score; the context is packed in date order.

    Why one chunk per article: a multi-hop question needs every evidence article in the context, and
    two chunks of the same article spend budget that a second article needs. `priority` keeps a
    named outlet in the context even when its score is below a bridge article's.
    """
    best = _best_chunks(store, candidates, q)
    score = score or {}
    picked, seen = [], set()
    for u in priority:
        if u in best and u not in seen:
            seen.add(u); picked.append(best[u][1])
    rest = sorted((u for u in best if u not in seen), key=lambda u: (-score.get(u, 0.0), -best[u][0], u))
    picked += [best[u][1] for u in rest]
    keep, used = [], 0
    for ci in picked:
        t = count_tokens(store.chunks[ci]["text"]) + 40
        if used + t > BUDGET:
            break
        keep.append(ci); used += t
    keep.sort(key=lambda i: (store.arts[store.chunks[i]["url"]]["published_at"], i))
    ctx, urls, kept = store.pack_ids(keep)
    return {"context": ctx, "urls": urls, "kept": kept}


BASE_ARTICLES = 6      # outlet evidence comes from the top-ranked article of each named outlet, then the rest by score
EXTRA_ARTICLES = 2     # entity-linked articles appended after that base
EXTRA_MIN = 2.0        # minimum summed IDF a query entity must carry in an article to be appended


def _candidate_order(store, q, outs, cand):
    """Ranked articles for one question: the best article of every named outlet first, then the rest by cosine."""
    best = _best_chunks(store, cand, q)
    score = {u: best[u][0] for u in best}
    priority = []
    for o in outs:
        urls_o = sorted(u for u in cand if store.arts[u]["source"] == o)
        if urls_o:
            priority.append(max(urls_o, key=lambda u: (score[u], u)))
    order = priority + sorted((u for u in cand if u not in priority), key=lambda u: (-score[u], u))
    return order, best


def retrieve_entity(store, gi, q, as_of=None, named=None):
    """Graph arm: the outlet/date candidates, plus up to two entity-linked articles the filter misses.

    The base is the same article packer the `articles` control uses, so the only thing separating the two
    arms is where the graph's entity links add candidates. `named` lets the product pass the set it walked
    from Outlet -PUBLISHED-> Article; a caller without an open graph gets the same set from local metadata.
    """
    cutoff = (as_of + "T23:59:59+00:00") if as_of and "T" not in as_of else as_of
    corpus = {u for u, a in store.arts.items() if not cutoff or a["published_at"] <= cutoff}
    outs = store.named_outlets(q)
    if named is None:
        named = {u for u in corpus if store.arts[u]["source"] in outs} if outs else set()
    named = set(named) & corpus
    ent_scores, matches = gi.article_scores(q, corpus)
    if not outs:   # nothing to route on: entity links join the plain vector shortlist
        chunk_ids = {i for u in corpus for i in store.by_url.get(u, [])}
        cand = corpus | {store.chunks[i]["url"] for i in store.vector_ids(q, k=60, allowed=chunk_ids)}
        order, best = _candidate_order(store, q, (), cand)
        score = {u: ent_scores.get(u, 0.0) + best[u][0] for u in best}
        r = pack_articles(store, q, set(best), priority=sorted(order, key=lambda u: (-score[u], u)), score=score)
        r.update(routed=False, path={"kind": "entity + vector", "outlets": [], "entity_matches": matches,
                                     "entity_articles": len(ent_scores), "candidates": len(best), "extras": []})
        return r
    order, base = _candidate_order(store, q, outs, named)
    extras = [u for u in sorted(ent_scores, key=lambda u: (-ent_scores[u], u))
              if u not in named and ent_scores[u] >= EXTRA_MIN][:EXTRA_ARTICLES]
    best = _best_chunks(store, named | set(extras), q) if extras else base
    score = {u: best[u][0] for u in best}
    seq = order[:BASE_ARTICLES] + extras + [u for u in order[BASE_ARTICLES:] if u not in extras]
    r = pack_articles(store, q, set(best), priority=seq, score=score)
    r.update(routed=True, path={"kind": "entity-routed", "outlets": outs, "entity_matches": matches,
                                "entity_articles": len(ent_scores), "candidates": len(best),
                                "extras": [{"url": u, "idf": round(ent_scores[u], 2)} for u in extras]})
    return r


def retrieve_articles(store, q, as_of=None):
    """Control: the same article packer on the outlet/date candidates, with no entity links."""
    outs = store.named_outlets(q)
    if not outs:
        return retrieve_vector(store, q) | {"routed": False}
    cutoff = (as_of + "T23:59:59+00:00") if as_of and "T" not in as_of else as_of
    named = {u for u, a in store.arts.items() if a["source"] in outs and (not cutoff or a["published_at"] <= cutoff)}
    order, best = _candidate_order(store, q, outs, named)
    r = pack_articles(store, q, named, priority=order, score={u: best[u][0] for u in best})
    r.update(routed=True, path={"kind": "outlet-routed, article packing", "outlets": outs})
    return r


# kept for older callers / the retrieval harness
retrieve_vector_outlet_articles = retrieve_articles



def retrieve_vector_outlet(store, q, as_of=None):
    """Control: outlet routing from local metadata, no graph."""
    outs = store.named_outlets(q)
    if not outs:
        return retrieve_vector(store, q) | {"routed": False}
    return _routed(store, q, outs, {u for u in store.arts if store.arts[u]["source"] in outs}, graph_path=None, as_of=as_of)


def _routed(store, q, outs, urls_allowed, graph_path, as_of=None):
    cutoff = (as_of + "T23:59:59+00:00") if as_of and "T" not in as_of else as_of
    if cutoff:
        urls_allowed = {u for u in urls_allowed if store.arts[u]["published_at"] <= cutoff}
    per = {}
    qv = store.qvec(q)[0]
    for o in outs:
        ids = [i for u in sorted(urls_allowed) if store.arts[u]["source"] == o for i in store.by_url.get(u, [])]
        ids.sort(key=lambda i: (-float(store.emb[i] @ qv), i))
        per[o] = ids
    # round-robin across outlets so each named outlet gets budget, then order the picked chunks by date
    picked, seen = [], set()
    for r in range(60):
        for o in outs:
            if r < len(per[o]) and per[o][r] not in seen:
                picked.append(per[o][r]); seen.add(per[o][r])
    keep, used = [], 0
    for ci in picked:
        t = count_tokens(store.chunks[ci]["text"]) + 40
        if used + t > BUDGET: break
        keep.append(ci); used += t
    keep.sort(key=lambda i: (store.arts[store.chunks[i]["url"]]["published_at"], i))
    ctx, urls = store.pack(keep)
    return {"context": ctx, "urls": urls, "routed": True,
            "path": {"kind": "outlet-routed", "outlets": outs, "graph": graph_path}}


async def retrieve_graph(g, store, q):
    r = await g.retrieve(q, numbered=True, budget_tokens=BUDGET)
    urls = []
    for rec in r.context_records:
        if rec.kind == "passage":
            u = store.key.get(rec.text[:120])
            if u and u not in urls: urls.append(u)
    rels = [rec.text for rec in r.context_records if rec.kind == "relation"][:15]
    return {"context": r.context, "urls": urls, "tiers": r.tiers,
            "path": {"kind": "selfgraph bfs", "seeds": [(s.id, round(s.score, 2)) for s in r.seeds][:20],
                     "relations": rels}}


async def retrieve_graph_routed(g, store, q):
    outs = store.named_outlets(q)
    if not outs:
        return await retrieve_graph(g, store, q) | {"routed": False}
    allowed, walked = set(), []
    for o in outs:
        nb = await g.neighbors(outlet_id(o), direction="out", types=["PUBLISHED"], depth=1, limit=1000)
        us = [n.entity.properties.get("url") for n in nb.neighbors if n.entity.properties.get("url") in store.arts]
        allowed |= set(us); walked.append({"outlet": o, "articles_via_graph": len(us)})
    if not allowed:
        return await retrieve_graph(g, store, q) | {"routed": False}
    return _routed(store, q, outs, allowed, graph_path=walked)


class BM25:
    """Plain BM25 (k1=1.5, b=0.75) over the same chunks. Baseline only; no outlet or date awareness."""
    def __init__(self, texts):
        from collections import Counter
        self.tok = lambda t: re.findall(r"[a-z0-9]+", t.lower())
        docs = [self.tok(t) for t in texts]
        self.tf = [Counter(d) for d in docs]; self.len = np.array([len(d) for d in docs], float); self.avg = self.len.mean()
        df = Counter(w for d in docs for w in set(d)); n = len(docs)
        self.idf = {w: np.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def rank(self, q, k=60):
        qs = set(self.tok(q)); sc = np.zeros(len(self.tf))
        for i, tf in enumerate(self.tf):
            for w in qs:
                f = tf.get(w, 0)
                if f: sc[i] += self.idf[w] * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * self.len[i] / self.avg))
        return [int(i) for i in np.argsort(-sc)[:k]]
