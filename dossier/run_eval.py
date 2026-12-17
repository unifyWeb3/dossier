"""make eval: run every system through Dossier.ask() (the product's answer path) over the 200-query slice.
Writes results/<system>.jsonl (one row per question). Usage: python -m dossier.run_eval [--systems a,b] [--n N] [--fresh]
As-of: temporal questions get as_of = date of the latest evidence article; all other questions get none."""
import argparse, asyncio, json, time
from dossier.answer import *
from dossier.metrics import *

SYSTEMS = ["vector", "bm25", "vector_outlet", "articles", "graph", "dossier"]   # graph = ablation: no outlet/date routing


async def run(args):
    q = queries()
    # The store is scoped to the split's whole evidence corpus, not to a --n slice: the cached SelfGraph
    # ablation can return a passage from any article in that corpus.
    if args.split == "test":
        ids, scope = eval_ids(args.n), None
    else:
        scope = split_ids(args.split); ids = scope[:args.n]
    out_dir = ROOT / args.out; out_dir.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(args.conc)
    async with Dossier(scope) as D:
        for sysname in args.systems:
            rows = [None] * len(ids)
            part = open(out_dir / f"{sysname}.jsonl", "w")   # rows are appended as they finish, so a partial run is usable
            async def one(j, i):
                async with sem:
                    it = q[i]
                    as_of = max(e["published_at"] for e in it["evidence_list"])[:10] if it["question_type"] == "temporal_query" and it["evidence_list"] else None
                    a = await D.ask(it["query"], as_of=as_of, mode=sysname, fresh=args.fresh)
                    ev = {e["url"] for e in it["evidence_list"]}; got = {c["url"] for c in a["citations"]}
                    rows[j] = {"system": sysname, "qid": i, "type": it["question_type"], "query": it["query"], "gold": it["answer"],
                        "output": a["text"], "pred": a["answer"], "official": official(a["text"], it["answer"]),
                        "strict": strict(a["text"], it["answer"]), "blank": not a["text"].strip(),
                        "abstained": a["abstained"], "retrieval_error": a["retrieval_error"], "recall": (len(ev & got) / len(ev)) if ev else None,
                        "as_of": as_of, "leaks": a["leaks"], "leaks_in_context": a["leaks_in_context"],
                        "prompt_tokens": a["prompt_tokens"], "completion_tokens": a["completion_tokens"], "usd": a["usd"],
                        "retrieval_s": a["retrieval_s"], "generation_s": a["generation_s"], "cached": a["cached"],
                        "outlets": a["outlets"], "path": a["path"], "citations": a["citations"]}
                    part.write(json.dumps(rows[j]) + "\n"); part.flush()
            await asyncio.gather(*[one(j, i) for j, i in enumerate(ids)])
            part.close(); n = len(rows)
            print(f"{sysname}: n={n} official={sum(r['official'] for r in rows)/n:.3f} strict={sum(r['strict'] for r in rows)/n:.3f} "
                  f"blank={sum(r['blank'] for r in rows)} abstained={sum(r['abstained'] for r in rows)} retrieval_errors={sum(bool(r['retrieval_error']) for r in rows)}", flush=True)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default=",".join(SYSTEMS)); ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--fresh", action="store_true"); ap.add_argument("--split", default="test", choices=["test", "dev"])
    ap.add_argument("--out", default=None); ap.add_argument("--conc", type=int, default=2)
    a = ap.parse_args(); a.systems = a.systems.split(",")
    if a.out is None: a.out = "results" if a.split == "test" else "results_dev"
    t = time.time(); asyncio.run(run(a)); print(f"wall {time.time()-t:.0f}s")
