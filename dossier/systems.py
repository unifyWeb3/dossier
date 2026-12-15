"""Retrieval arms. All arms share: chunks (SelfGraph chunk_text defaults, 512 tok / 64 overlap), answer prompt,
context token budget, LLM, temperature 0."""
import json, re, time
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
    def __init__(self):
        import faiss
        from sentence_transformers import SentenceTransformer
        # Corpus scope: the articles ingested into HydraDB (evidence of the eval slice). Both arms use exactly this set.
        done = set((ROOT / "artifacts/ingested.txt").read_text().split("\n"))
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
        f = ROOT / "artifacts/chunk_emb.npy"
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
        parts, urls, used = [], [], 0
        for ci in chunk_ids:
            c = self.chunks[ci]; txt = f'[{len(parts)+1}] {self.header(c["url"])}\n{c["text"]}'
            t = count_tokens(txt)
            if used + t > budget:
                if parts: break
                txt = txt[: budget * 3]; t = budget
            parts.append(txt); urls.append(c["url"]); used += t
        return "\n\n".join(parts), urls

    def vector_ids(self, q, k=60, allowed=None):
        D, I = self.index.search(self.qvec(q), len(self.chunks) if allowed else k)
        ids = [int(i) for i in I[0]]
        if allowed is not None:
            ids = [i for i in ids if i in allowed]
        return ids[:k]


def retrieve_vector(store, q):
    ctx, urls = store.pack(store.vector_ids(q))
    return {"context": ctx, "urls": urls, "path": {"kind": "vector top-k"}}


def retrieve_vector_outlet(store, q):
    """Control: outlet routing from local metadata, no graph."""
    outs = store.named_outlets(q)
    if not outs:
        return retrieve_vector(store, q) | {"routed": False}
    return _routed(store, q, outs, {u for u in store.arts if store.arts[u]["source"] in outs}, graph_path=None)


def _routed(store, q, outs, urls_allowed, graph_path):
    per = {}
    qv = store.qvec(q)[0]
    for o in outs:
        ids = [i for u in urls_allowed if store.arts[u]["source"] == o for i in store.by_url.get(u, [])]
        ids.sort(key=lambda i: -float(store.emb[i] @ qv))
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
