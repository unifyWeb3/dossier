"""Build artifacts/graph_index.json: the entity -> source links the answer path reads.

The graph is the record: Entity nodes carry the names, and an Evidence node (target_id = entity,
source_id = article URL) says the article is about that entity. This script exports exactly those
two sets so retrieval can ask "which articles mention this entity" without a 30 s graph scan per
question. Rebuild it after an ingest changes the graph.

Usage: PYTHONPATH=. python scripts/build_graph_index.py [--out PATH]
"""
import argparse, asyncio, json, time
from pathlib import Path

from dossier.common import ROOT, load_env
from selfgraph import SelfGraph
from selfgraph._serde import L_ENTITY, L_EVIDENCE

DEFAULT_OUT = ROOT / "artifacts/graph_index.json"


async def main(out):
    load_env()
    t0 = time.time()
    async with SelfGraph.from_env(level="balanced") as g:
        entities, cursor = [], None
        while True:
            page = await g.entities.list(limit=1000, cursor=cursor)
            entities += [{"id": e.id, "type": e.type, "name": e.name, "aliases": e.aliases} for e in page.items]
            if not page.next_cursor:
                break
            cursor = page.next_cursor
        print(f"entities {len(entities)} {time.time() - t0:.0f}s", flush=True)

        links = {}
        skip = 0
        while True:
            rows = await g.store.match_nodes(g.namespace, L_EVIDENCE, order_by="id", skip=skip, limit=1000)
            if not rows:
                break
            for r in rows:
                target, source = r.get("target_id"), r.get("source_id")
                if target and isinstance(source, str) and source.startswith(("http://", "https://")):
                    links.setdefault(target, set()).add(source)
            skip += len(rows)
            if len(rows) < 1000:
                break
        print(f"evidence {sum(len(v) for v in links.values())} links over {len(links)} entities "
              f"{time.time() - t0:.0f}s", flush=True)

    payload = {"built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "entity_count": len(entities),
               "evidence_count": sum(len(v) for v in links.values()),
               "entities": entities,
               "entity_sources": {k: sorted(v) for k, v in links.items()}}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(payload))
    print(f"wrote {out} {Path(out).stat().st_size / 1e6:.1f} MB in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    asyncio.run(main(ap.parse_args().out))
