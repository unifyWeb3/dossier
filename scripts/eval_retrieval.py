"""Retrieval-only comparison (no LLM calls) on the dev split.

Arms share chunks, the 3000-token budget, and the outlet/date rules:
  vector                  bge-small + FAISS top-k, no date/outlet awareness
  vector_outlet           current control: named-outlet + as-of filter, round-robin chunk packer
  vector_outlet_articles  ablation: same filter, the new one-chunk-per-article packer, no entity links
  entity                  graph arm: + articles linked to the question's entities (Evidence rows)

Reported: evidence recall (micro), all-evidence coverage (every evidence article in the context),
context tokens, retrieval seconds. Differences are paired per question with a 95% bootstrap CI.

Usage: PYTHONPATH=. python scripts/eval_retrieval.py [--split dev|test] [--n N] [--misses]
"""
import argparse, json
from statistics import mean

from selfgraph.extraction.chunking import count_tokens
from dossier.common import ROOT, dev_ids, eval_ids, queries
from dossier.metrics import bootstrap_diff
from dossier.systems import (BUDGET, GRAPH_INDEX, GraphIndex, Store, retrieve_entity, retrieve_vector,
                             retrieve_vector_outlet, retrieve_vector_outlet_articles)


def as_of_of(it):
    if it["question_type"] == "temporal_query" and it["evidence_list"]:
        return max(e["published_at"] for e in it["evidence_list"])[:10]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--misses", action="store_true", help="list questions the entity arm fixes or breaks")
    a = ap.parse_args()

    ids = (dev_ids() if a.split == "dev" else eval_ids())[: a.n]
    q = queries()
    assert GRAPH_INDEX.exists(), "run scripts/build_graph_index.py first"
    store = Store(ids)
    gi = GraphIndex(outlet_names=set(store.outlets) | set(store.outlets.values()))
    print(f"split={a.split} questions={len(ids)} articles={len(store.arts)} chunks={len(store.chunks)} budget={BUDGET}")

    arms = {
        "vector": lambda it: retrieve_vector(store, it["query"]),
        "vector_outlet": lambda it: retrieve_vector_outlet(store, it["query"], as_of=as_of_of(it)),
        "vector_outlet_articles": lambda it: retrieve_vector_outlet_articles(store, it["query"], as_of=as_of_of(it)),
        "entity": lambda it: retrieve_entity(store, gi, it["query"], as_of=as_of_of(it)),
    }
    rows = {name: [] for name in arms}
    for i in ids:
        it = q[i]
        ev = {e["url"] for e in it["evidence_list"]}
        for name, fn in arms.items():
            r = fn(it)
            got = set(r["urls"])
            rows[name].append({"qid": i, "type": it["question_type"], "n": len(ev), "hit": len(ev & got),
                               "all": bool(ev) and ev <= got, "tok": count_tokens(r["context"]),
                               "urls": got})

    def summary(name):
        rs = [r for r in rows[name] if r["n"]]
        recall = sum(r["hit"] for r in rs) / sum(r["n"] for r in rs)
        allc = sum(r["all"] for r in rs) / len(rs)
        print(f"{name:26s} recall={recall:.3f} all-evidence={allc:.3f} ({sum(r['all'] for r in rs)}/{len(rs)}) "
              f"ws/q={mean(r['tok'] for r in rs):.0f}")
        for ty in sorted({r["type"] for r in rs}):
            tr = [r for r in rs if r["type"] == ty]
            print(f"    {ty:18s} n={len(tr):3d} recall={sum(r['hit'] for r in tr) / sum(r['n'] for r in tr):.3f} "
                  f"all={sum(r['all'] for r in tr) / len(tr):.3f}")
        return rs

    print()
    for name in arms:
        summary(name)

    def per_q(name):
        return [r["hit"] / r["n"] if r["n"] else 0.0 for r in rows[name] if r["n"]]

    def per_all(name):
        return [1.0 if r["all"] else 0.0 for r in rows[name] if r["n"]]

    print("\npaired differences vs entity (95% bootstrap CI, per question):")
    for base in ("vector", "vector_outlet", "vector_outlet_articles"):
        for metric, f in (("recall", per_q), ("all-evidence", per_all)):
            d, lo, hi = bootstrap_diff(per_q("entity") if metric == "recall" else per_all("entity"), f(base))
            print(f"  entity - {base:24s} {metric:12s} {d:+.3f}  [{lo:+.3f}, {hi:+.3f}]")

    if a.misses:
        print("\nquestions where entity and vector_outlet_articles differ:")
        for e, c in zip(rows["entity"], rows["vector_outlet_articles"]):
            if e["n"] and (e["all"] != c["all"]):
                qq = q[e["qid"]]
                print(f"  {e['qid']:5d} {e['type']:18s} n={e['n']} entity_all={e['all']} control_all={c['all']} | {qq['query'][:110]}")


if __name__ == "__main__":
    main()
