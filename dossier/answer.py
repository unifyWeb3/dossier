"""The product's answer path. The FastAPI UI and `make eval` both call Dossier.ask(); nothing else answers questions.

modes:
  dossier : as-of filter + Outlet -PUBLISHED-> Article routing + entity-linked articles the filter misses, one
            chunk per article + date order + abstain
  articles: control, the same outlet/date routing and packer with no entity links
  graph   : ablation, plain SelfGraph retrieve() without outlet/date routing (as_of still applied when given)
  vector  : baseline, bge-small + FAISS top-k, same chunks/budget/prompt/LLM (cannot filter by date)
"""
import asyncio, hashlib, json, re, time
from selfgraph import SelfGraph
from dossier import llm
from dossier.common import *
from dossier.metrics import extract_answer, is_insufficient
from dossier.systems import *

PRICE_IN, PRICE_OUT = 0.20, 0.60   # USD per 1M tokens. ASSUMPTION, not a quoted price: NVIDIA endpoint is free tier.


def eod(as_of):
    """'2023-10-05' -> '2023-10-05T23:59:59+00:00' (inclusive end of day)."""
    return None if not as_of else (as_of if "T" in as_of else as_of + "T23:59:59+00:00")


class Dossier:
    def __init__(self, ids=None):
        load_env()
        self.store = Store(ids)
        self.bm25 = BM25([c["text"] for c in self.store.chunks])
        self.g = None
        self.gi = GraphIndex(outlet_names=set(self.store.outlets) | set(self.store.outlets.values())) if GRAPH_INDEX.exists() else None

    async def __aenter__(self):
        self.g = await SelfGraph.from_env(level="balanced").__aenter__()
        return self

    async def __aexit__(self, *a):
        await self.g.__aexit__(*a)

    # ---- retrieval -------------------------------------------------------------------------------------------
    async def _graph_plain(self, q, as_of, fresh=False):
        """SelfGraph retrieve(), cached on disk (it costs 9-90 s here). A hit replays the original elapsed time. FRESH bypasses."""
        f = ROOT / "cache" / ("ret_" + hashlib.sha256(json.dumps([q, eod(as_of), BUDGET, "selfgraph-0.3.0-balanced"]).encode()).hexdigest() + ".json")
        if f.exists() and not fresh:
            return json.loads(f.read_text())
        t = time.time(); out = await self._graph_plain_live(q, as_of); out["elapsed"] = time.time() - t
        f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(out)); return out

    async def _graph_plain_live(self, q, as_of):
        r = await self.g.retrieve(q, numbered=True, budget_tokens=BUDGET, as_of=eod(as_of))
        recs, urls = [], []
        for rec in r.context_records:
            if rec.kind == "passage":
                u = self.store.key.get(rec.text[:120])
                if u:
                    recs.append({"n": rec.n, "url": u, "snippet": rec.text[:240]}); urls.append(u)
        rels = [rec.text for rec in r.context_records if rec.kind == "relation"][:12]
        return {"context": r.context, "records": recs, "reason": r.reason,
                "path": {"kind": "SelfGraph retrieve (bfs)", "seeds": [(s.id, round(s.score, 2)) for s in r.seeds][:12], "relations": rels}}

    def _local_allowed(self, as_of, outs):
        """Same outlet + date filter as the graph walk, from local metadata (control: no graph)."""
        cutoff = eod(as_of)
        return {u for u, a in self.store.arts.items() if a["source"] in outs and (not cutoff or a["published_at"] <= cutoff)}

    async def _entity(self, q, as_of, outs):
        """The product's retrieval: walk Outlet -PUBLISHED-> Article, then add entity-linked articles.

        The walk gives the dated receipt trail; the entity links are what the outlet/date filter cannot
        reproduce, because they cross outlets and need no word overlap with the question."""
        if self.gi is None:
            raise RuntimeError("artifacts/graph_index.json is missing; run `make graph-index`")
        st, cutoff, walked, named = self.store, eod(as_of), [], set()
        for o in outs:
            nb = await self.g.neighbors(outlet_id(o), direction="out", types=["PUBLISHED"], depth=1, limit=1000, as_of=cutoff)
            us = [n.entity.properties.get("url") for n in nb.neighbors]
            us = [u for u in us if u in st.arts and (not cutoff or st.arts[u]["published_at"] <= cutoff)]
            named |= set(us)
            walked.append({"outlet": o, "edge": "PUBLISHED", "articles_walked": len(us)})
        r = retrieve_entity(st, self.gi, q, as_of=as_of, named=named if outs else None)
        r["path"]["walk"] = walked
        r["records"] = [{"n": k + 1, "url": u, "snippet": st.chunks[r["kept"][k]]["text"][:240]}
                        for k, u in enumerate(r["urls"])]
        return r

    async def _articles(self, q, as_of, outs):
        """Control: outlet/date routing and the article packer, no entity links (the graph is not consulted)."""
        r = retrieve_articles(self.store, q, as_of=as_of)
        r["records"] = [{"n": k + 1, "url": u, "snippet": self.store.chunks[ci]["text"][:240]}
                        for k, (u, ci) in enumerate(zip(r["urls"], r["kept"]))]
        return r

    async def _routed(self, q, as_of, outs, local=False):
        st, walked, allowed = self.store, [], set()
        cutoff = eod(as_of)
        if local:
            allowed = self._local_allowed(as_of, outs)
            walked = [{"outlet": o, "edge": "metadata filter (no graph)", "articles_walked": sum(1 for u in allowed if st.arts[u]["source"] == o)} for o in outs]
        for o in ([] if local else outs):
            nb = await self.g.neighbors(outlet_id(o), direction="out", types=["PUBLISHED"], depth=1, limit=1000, as_of=cutoff)
            us = [n.entity.properties.get("url") for n in nb.neighbors]
            us = [u for u in us if u in st.arts and (not cutoff or st.arts[u]["published_at"] <= cutoff)]
            allowed |= set(us)
            walked.append({"outlet": o, "edge": "PUBLISHED", "articles_walked": len(us)})
        if not allowed:
            return {"context": "", "records": [], "reason": "no_articles_before_date" if as_of else "no_outlet_articles",
                    "path": {"kind": "outlet-routed", "walk": walked}}
        qv = st.qvec(q)[0]
        per = {}
        for o in outs:
            ids = [i for u in sorted(allowed) if st.arts[u]["source"] == o for i in st.by_url.get(u, [])]
            ids.sort(key=lambda i: (-float(st.emb[i] @ qv), i)); per[o] = ids
        picked, seen = [], set()
        for r in range(60):
            for o in outs:
                if r < len(per[o]) and per[o][r] not in seen:
                    picked.append(per[o][r]); seen.add(per[o][r])
        keep, used = [], 0
        for ci in picked:
            t = count_tokens(st.chunks[ci]["text"]) + 40
            if used + t > BUDGET: break
            keep.append(ci); used += t
        keep.sort(key=lambda i: (st.arts[st.chunks[i]["url"]]["published_at"], i))
        ctx, urls = st.pack(keep)
        recs = [{"n": k + 1, "url": u, "snippet": st.chunks[keep[k]]["text"][:240]} for k, u in enumerate(urls)]
        return {"context": ctx, "records": recs, "reason": None,
                "path": {"kind": "outlet-routed", "walk": walked, "per_outlet": {o: sum(1 for r in recs if st.arts[r["url"]]["source"] == o) for o in outs}}}

    def _bm25(self, q):
        st = self.store; ids = self.bm25.rank(q); ctx, urls = st.pack(ids)
        recs = [{"n": k + 1, "url": u, "snippet": st.chunks[ids[k]]["text"][:240]} for k, u in enumerate(urls)]
        return {"context": ctx, "records": recs, "reason": None, "path": {"kind": "BM25 keyword search"}}

    def _vector(self, q):
        st = self.store
        ids = st.vector_ids(q)
        ctx, urls = st.pack(ids)
        recs = [{"n": k + 1, "url": u, "snippet": st.chunks[ids[k]]["text"][:240]} for k, u in enumerate(urls)]
        return {"context": ctx, "records": recs, "reason": None, "path": {"kind": "vector top-k (bge-small, FAISS)"}}

    # ---- the one entry point -----------------------------------------------------------------------------------
    async def ask(self, question, as_of=None, mode="dossier", fresh=False):
        st = self.store; t0 = time.time()
        outs = st.named_outlets(question) if mode in ("dossier", "articles", "vector_outlet") else []
        err = None
        try:
            if mode == "vector": r = self._vector(question)
            elif mode == "bm25": r = self._bm25(question)
            elif mode == "vector_outlet": r = await self._routed(question, as_of, outs, local=True) if outs else self._vector(question)
            elif mode == "articles": r = await self._articles(question, as_of, outs)
            elif mode == "dossier": r = await self._entity(question, as_of, outs)
            else: r = await self._graph_plain(question, as_of, fresh)
        except Exception as e:   # e.g. HydraDB's 30 s query limit on unanchored SelfGraph retrieve (FRICTION.md #9)
            err = f"{type(e).__name__}: {str(e)[:120]}"
            r = {"context": "", "records": [], "reason": "retrieval_error", "path": {"kind": "retrieval error", "error": err}}
        t1 = time.time()
        cutoff = eod(as_of)
        cites = []
        for rec in r["records"]:
            a = st.arts[rec["url"]]
            cites.append({"n": rec["n"], "url": rec["url"], "outlet": a["source"], "date": a["published_at"][:10],
                          "title": a["title"], "snippet": rec["snippet"], "after_as_of": bool(cutoff and a["published_at"] > cutoff)})
        out = {"question": question, "mode": mode, "as_of": as_of, "outlets": outs, "citations": cites,
               "path": r["path"], "retrieval_reason": r.get("reason"), "retrieval_error": err, "abstained": False, "text": "", "answer": "",
               "prompt_tokens": 0, "completion_tokens": 0, "usd": 0.0, "generation_s": 0.0, "cached": None}
        if not r["context"].strip():   # nothing the graph can support: abstain without spending an LLM call
            out.update(abstained=True, answer="Insufficient information",
                       text="Retrieval failed (store query timeout); no answer was generated." if err else f"Insufficient information: nothing published on or before {as_of} supports this question." if as_of
                       else "Insufficient information: the graph holds nothing matching this question.")
        else:
            msg = [{"role": "user", "content": PROMPT.format(context=r["context"], question=question)}]
            d = await asyncio.to_thread(llm.chat, msg, fresh)
            out.update(text=d["text"], answer=extract_answer(d["text"]), prompt_tokens=d["prompt_tokens"],
                       completion_tokens=d["completion_tokens"], generation_s=d["latency_s"], cached=d["cached"],
                       usd=(d["prompt_tokens"] * PRICE_IN + d["completion_tokens"] * PRICE_OUT) / 1e6)
            out["abstained"] = is_insufficient(d["text"])
        used = {int(x) for x in re.findall(r"\[(\d+)\]", out["text"])}
        for c in cites: c["cited"] = c["n"] in used
        out["leaks"] = sum(1 for c in cites if c["after_as_of"] and c["cited"])
        out["leaks_in_context"] = sum(1 for c in cites if c["after_as_of"])
        out["retrieval_s"] = r.get("elapsed", t1 - t0); out["total_s"] = time.time() - t0
        return out


COMPARE_PROMPT = """Using only the numbered records below, say in one or two sentences what {outlet} reported that is relevant to the question. Cite records as [n]. If they say nothing relevant, reply "Nothing relevant reported."

Records:
{context}

Question: {question}"""


async def compare(D, question, as_of=None, fresh=False):
    """Outlet compare (UI/replay only; the scored answer is Dossier.ask). One summary per named outlet, built only from
    that outlet's own ranked passages, then the combined receipt from ask()."""
    full = await D.ask(question, as_of=as_of, mode="dossier", fresh=fresh)
    sides = []
    for o in full["outlets"]:
        mine = [c for c in full["citations"] if c["outlet"] == o]
        if not mine:
            sides.append({"outlet": o, "summary": "Nothing published by this outlet on or before the date supports this.", "citations": []}); continue
        ctx = "\n\n".join(f'[{c["n"]}] {c["date"]} | {c["title"]}\n{c["snippet"]}' for c in mine)
        d = await asyncio.to_thread(llm.chat, [{"role": "user", "content": COMPARE_PROMPT.format(outlet=o, context=ctx, question=question)}], fresh)
        sides.append({"outlet": o, "summary": d["text"].strip(), "citations": mine, "tokens": d["prompt_tokens"] + d["completion_tokens"]})
    full["sides"] = sides
    return full
