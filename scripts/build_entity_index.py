"""Export the graph's entity -> article links for the static site: site/entities.json.

Only the benchmark corpus (the 195 evidence articles of the 200-query slice) is exported, so the page shows
exactly the collection `make eval` scored. The page is the one surface the outlet/date filter cannot produce:
pick a company, person or place and read every article the graph attaches to it, across outlets, in date order.
"""
import json, re
from collections import Counter, defaultdict

from dossier.common import ROOT, corpus, eval_ids, evidence_urls, queries
from dossier.systems import GRAPH_INDEX, norm_entity, _ENTITY_STOP

MIN_ARTICLES = 2          # a one-article entity is a lookup, not a dossier
MAX_ENTITIES = 1500
KEEP_TYPES = {"Person", "Organization", "Place", "Work", "Product", "Group", "Facility", "Event", "Law", "Language"}


def main():
    d = json.loads(GRAPH_INDEX.read_text())
    urls = set(evidence_urls(eval_ids()))
    arts = {a["url"]: a for a in corpus() if a["url"] in urls}
    order = sorted(arts, key=lambda u: (arts[u]["published_at"], u))
    idx = {u: i for i, u in enumerate(order)}
    # a media outlet is a publisher, not a subject; same test GraphIndex uses for candidates
    outlets = {frozenset(norm_entity(a["source"]).split()) for a in arts.values()}
    q = queries()
    asked = [(i, q[i]["query"].lower()) for i in eval_ids()]

    def questions_for(names):
        """Benchmark questions that name this entity outright (not just ones sharing an article with it)."""
        found = set()
        for n in names:
            nl = n.lower().strip()
            if len(nl) < 3:
                continue
            pat = re.compile(r"(?<![a-z0-9])" + re.escape(nl) + r"(?![a-z0-9])")
            found.update(i for i, s in asked if pat.search(s))
        return sorted(found)

    merged = defaultdict(lambda: {"arts": set(), "types": Counter(), "aliases": set()})
    for e in d["entities"]:
        k = norm_entity(e["name"]); toks = frozenset(k.split())
        if (e["type"] not in KEEP_TYPES or len(k) < 2 or k in _ENTITY_STOP or k[0].isdigit()
                or len(toks) > 5 or any(toks <= o for o in outlets)):
            continue
        mine = {idx[u] for u in d["entity_sources"].get(e["id"], ()) if u in idx}
        if not mine:
            continue
        m = merged[k]
        m["name"] = min(m.get("name", e["name"].strip()), e["name"].strip(), key=len)
        m["arts"] |= mine
        m["types"][e["type"]] += len(mine)
        m["aliases"].update(a for a in (e["aliases"] or []) if len(a) <= 40)

    rows = []
    for m in merged.values():
        if len(m["arts"]) < MIN_ARTICLES:
            continue
        aliases = sorted(m["aliases"])[:4]
        rows.append({"name": m["name"], "type": m["types"].most_common(1)[0][0], "arts": sorted(m["arts"]),
                     "aliases": aliases, "qids": questions_for([m["name"], *aliases])})
    rows.sort(key=lambda r: (-len(r["arts"]), r["name"].lower()))
    rows = rows[:MAX_ENTITIES]

    payload = {
        "articles": [[arts[u]["source"], arts[u]["published_at"][:10], arts[u]["title"], u] for u in order],
        "entities": rows,
        "built_at": d.get("built_at"),
    }
    out = ROOT / "site/entities.json"
    out.write_text(json.dumps(payload, separators=(",", ":")))
    sources = [a[0] for a in payload["articles"]]
    multi = sum(1 for r in rows if len({sources[i] for i in r["arts"]}) >= 2)
    asked = sum(1 for r in rows if r["qids"])
    print(f"site/entities.json {out.stat().st_size // 1024} KB; {len(rows)} entities "
          f"({multi} spanning 2+ outlets, {asked} used by a benchmark question); {len(order)} articles")
    print("by type:", dict(Counter(r["type"] for r in rows).most_common()))


if __name__ == "__main__":
    main()
