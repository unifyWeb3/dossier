"""Ingest articles into HydraDB via SelfGraph (level=balanced: spaCy, no LLM calls).

Per article: insert.facts (Outlet, Article, Outlet -PUBLISHED-> Article with date) then
insert.text(body, source_id=url, event_time=published_at). Idempotent: skips stored sources.
Usage: python -m dossier.ingest [--all]   (default: evidence articles of the eval slice)
"""
import asyncio, json, sys, time
from selfgraph import SelfGraph
from dossier.common import *

async def main():
    load_env()
    urls = None if "--all" in sys.argv else set(evidence_urls(eval_ids()))
    arts = [a for a in corpus() if urls is None or a["url"] in urls]
    done_f = ROOT / "artifacts/ingested.txt"
    done = set(done_f.read_text().split("\n")) if done_f.exists() else set()
    warn = open(ROOT / "artifacts/ingest_warnings.jsonl", "a")
    t0 = time.time(); n = 0
    async with SelfGraph.from_env(level="balanced") as g:
        for a in arts:
            if a["url"] in done:
                continue
            ts = time.time()
            aid, oid = article_id(a["url"]), outlet_id(a["source"])
            facts = {
                "entities": [
                    {"id": oid, "type": "Outlet", "name": a["source"]},
                    {"id": aid, "type": "Article", "name": a["title"],
                     "properties": {"url": a["url"], "published_at": a["published_at"], "outlet": a["source"]}},
                ],
                "relations": [{"from_entity": oid, "type": "PUBLISHED", "to_entity": aid,
                               "properties": {"published_at": a["published_at"]}}],
            }
            r1 = await g.insert.facts(facts, source_id="meta:" + a["url"], event_time=a["published_at"])
            r2 = await g.insert.text(f'{a["title"]}\n\n{a["body"]}', source_id=a["url"],
                                     event_time=a["published_at"],
                                     metadata={"title": a["title"], "outlet": a["source"], "published_at": a["published_at"]})
            for w in list(r1.warnings) + list(r2.warnings):
                warn.write(json.dumps({"url": a["url"], "code": w.code, "msg": w.message[:300]}) + "\n")
            done.add(a["url"]); n += 1
            done_f.write_text("\n".join(sorted(done)))
            print(f"{n}/{len(arts)} {time.time()-ts:.1f}s total {time.time()-t0:.0f}s", flush=True)
    print("DONE", len(done))

asyncio.run(main())
