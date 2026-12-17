"""Ingest articles into HydraDB via SelfGraph (level=balanced: spaCy, no LLM calls).

Per article: insert.facts (Outlet, Article, Outlet -PUBLISHED-> Article with date) then
insert.text(body, source_id=url, event_time=published_at). Idempotent: skips stored sources.
Usage: python -m dossier.ingest [--all] [--split dev|test]   (default: evidence articles of the 200-question eval slice)
"""
import asyncio, json, sys, time
from selfgraph import SelfGraph
from dossier.common import *

async def retry(fn, label, tries=3):
    """HydraDB drops long queries at 30 s; one slow article should not end the run."""
    for k in range(tries):
        try:
            return await fn()
        except Exception as e:
            if k == tries - 1:
                raise
            print(f"retry {label} {k + 1}/{tries - 1} after {type(e).__name__}: {str(e)[:120]}", flush=True)
            await asyncio.sleep(5)

async def main():
    load_env()
    argv = sys.argv[1:]
    split = argv[argv.index("--split") + 1] if "--split" in argv else "test"
    ids = eval_ids() if split == "test" else split_ids(split)
    urls = None if "--all" in argv else set(evidence_urls(ids))
    arts = [a for a in corpus() if urls is None or a["url"] in urls]
    warn = open(ROOT / "artifacts/ingest_warnings.jsonl", "a")
    t0 = time.time(); n = 0
    async with SelfGraph.from_env(level="balanced") as g:
        for a in arts:
            # idempotent + resumable: the graph itself is the record of what is ingested (the Article entity is written LAST)
            if await g.entities.get(article_id(a["url"])) is not None:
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
            r2 = await retry(lambda: g.insert.text(f'{a["title"]}\n\n{a["body"]}', source_id=a["url"],
                                     event_time=a["published_at"],
                                     metadata={"title": a["title"], "outlet": a["source"], "published_at": a["published_at"]}), "text")
            r1 = await retry(lambda: g.insert.facts(facts, source_id="meta:" + a["url"], event_time=a["published_at"]), "facts")
            for w in list(r1.warnings) + list(r2.warnings):
                warn.write(json.dumps({"url": a["url"], "code": w.code, "msg": w.message[:300]}) + "\n")
            n += 1
            print(f"{n}/{len(arts)} {time.time()-ts:.1f}s total {time.time()-t0:.0f}s", flush=True)
    print("DONE", n, "new;", len(arts), "in scope")

asyncio.run(main())
