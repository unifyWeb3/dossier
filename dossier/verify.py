"""Receipt verifier: re-reads HydraDB and checks every citation in results/dossier.jsonl against the graph itself.

For each cited passage:
  entity   the Article entity exists in HydraDB
  outlet   the outlet stored on that Article equals the receipt's outlet
  date     the published_at stored on that Article equals the receipt's date
  edge     the relation  Outlet -PUBLISHED-> Article  exists in HydraDB
  as_of    the graph's own date is on or before the answer's as-of date (when it has one)
  passage  the passage text is present in the Chunk nodes HydraDB stored for that article's source
A compliance reviewer can run this without trusting the LLM or this repo's JSON. A negative control tampers with
copies of real receipts (wrong outlet, shifted date, edited passage) and confirms each tampering is caught.
Usage: python -m dossier.verify [--n N] [--no-passage]    -> results/verify.json
"""
import asyncio, json, re, sys, time
from datetime import date, timedelta
from selfgraph import SelfGraph
from dossier.common import *

CHECKS = ["entity", "outlet", "date", "edge", "as_of", "passage"]
squash = lambda s: re.sub(r"\s+", " ", s).strip()


class Verifier:
    def __init__(self, g, passages=True):
        self.g, self.passages = g, passages
        self._ent, self._edge, self._pas = {}, {}, {}

    async def entity(self, aid):
        if aid not in self._ent:
            self._ent[aid] = await self.g.entities.get(aid)
        return self._ent[aid]

    async def edge(self, oid, aid):
        k = (oid, aid)
        if k not in self._edge:
            page = await self.g.relations.list(from_entity=oid, type="PUBLISHED", to_entity=aid, limit=5)
            self._edge[k] = len(page.items) > 0
        return self._edge[k]

    async def chunks(self, url):
        """The stored text of one article, read straight from HydraDB: SourceVersion by source_id, then Chunk nodes by exact sid."""
        if url not in self._pas:
            run = self.g.store.run_cypher
            sids = [r["sv.sid"] for r in (await run("MATCH (sv:SourceVersion {source_id: $u}) RETURN sv.sid", {"u": url})).rows]
            out = []
            for sid in sids:
                i = 0
                while True:
                    rows = (await run("MATCH (c:Chunk {sid: $s}) RETURN c.text", {"s": f"{sid}:chunk:{i}"})).rows
                    if not rows: break
                    out.append(squash(rows[0]["c.text"])); i += 1
            self._pas[url] = out
        return self._pas[url]

    async def passage(self, url, snippet):
        want = squash(snippet)[:80]
        return any(want in t for t in await self.chunks(url))

    async def check(self, c, as_of):
        aid, oid = article_id(c["url"]), outlet_id(c["outlet"])
        ent = await self.entity(aid)
        r = {"entity": ent is not None}
        gd = (ent.properties.get("published_at") or "")[:10] if ent else ""
        r["outlet"] = bool(ent) and ent.properties.get("outlet") == c["outlet"]
        r["date"] = bool(ent) and gd == c["date"]
        r["edge"] = await self.edge(oid, aid)
        r["as_of"] = True if not as_of else (bool(gd) and gd <= as_of)
        r["passage"] = (await self.passage(c["url"], c["snippet"])) if self.passages else True
        return r


async def main():
    load_env()
    n = None if "--n" not in sys.argv else int(sys.argv[sys.argv.index("--n") + 1])
    passages = "--no-passage" not in sys.argv
    rows = [json.loads(l) for l in open(ROOT / "results/dossier.jsonl")][:n]
    t0 = time.time()
    tot = {k: 0 for k in CHECKS}; ncit = 0; bad = []; ans_ok = 0
    async with SelfGraph.from_env(level="balanced") as g:
        V = Verifier(g, passages)
        sample = None
        for row in rows:
            ok_all = True
            for c in row["citations"]:
                r = await V.check(c, row.get("as_of"))
                ncit += 1
                for k in CHECKS: tot[k] += r[k]
                if not all(r.values()):
                    ok_all = False; bad.append({"qid": row["qid"], "n": c["n"], "url": c["url"], "failed": [k for k, v in r.items() if not v]})
                if sample is None and row.get("as_of") and c["after_as_of"] is False:
                    sample = {"qid": row["qid"], "as_of": row["as_of"], "citation": {k: c[k] for k in ("n", "outlet", "date", "title", "url")}, "checks": r}
            ans_ok += ok_all
        # negative control: tamper with real receipts and make sure each tampering is caught
        pool = [(row, c) for row in rows for c in row["citations"]][:60]
        outlets = sorted({c["outlet"] for _, c in pool})
        caught = {"wrong_outlet": [0, 0], "shifted_date": [0, 0], "edited_passage": [0, 0], "date_after_as_of": [0, 0]}
        for row, c in pool:
            other = next(o for o in outlets if o != c["outlet"])
            t = dict(c, outlet=other); r = await V.check(t, None); caught["wrong_outlet"][1] += 1; caught["wrong_outlet"][0] += not (r["edge"] and r["outlet"])
            t = dict(c, date=(date.fromisoformat(c["date"]) + timedelta(days=400)).isoformat()); r = await V.check(t, None)
            caught["shifted_date"][1] += 1; caught["shifted_date"][0] += not r["date"]
            if passages:
                t = dict(c, snippet=squash(c["snippet"])[::-1]); r = await V.check(t, None)
                caught["edited_passage"][1] += 1; caught["edited_passage"][0] += not r["passage"]
            cutoff = (date.fromisoformat(c["date"]) - timedelta(days=1)).isoformat()
            r = await V.check(c, cutoff); caught["date_after_as_of"][1] += 1; caught["date_after_as_of"][0] += not r["as_of"]
    out = {"answers": len(rows), "citations": ncit, "answers_fully_verified": ans_ok,
           "per_check_pass": {k: tot[k] for k in CHECKS}, "passage_check_ran": passages, "failures": bad[:25], "n_failures": len(bad),
           "negative_control": {k: {"caught": a, "of": b} for k, (a, b) in caught.items()}, "sample_receipt": sample,
           "runtime_s": round(time.time() - t0, 1)}
    (ROOT / "results/verify.json").write_text(json.dumps(out, indent=1))
    print(f"answers fully verified: {ans_ok}/{len(rows)}  citations: {ncit}  runtime {out['runtime_s']}s")
    print("per-check pass:", {k: f"{tot[k]}/{ncit}" for k in CHECKS})
    print("negative control caught:", {k: f"{a}/{b}" for k, (a, b) in caught.items()})
    if bad: print("first failures:", bad[:3])
    sys.exit(0 if not bad and all(a == b for a, b in caught.values()) else 1)

asyncio.run(main())
