"""Dev-split gate: the disjoint 100 questions used to choose a retrieval policy before the test slice is touched.

Reads results_dev/*.jsonl (make dev-eval) and prints the same fields dossier.report writes for the test slice,
plus paired bootstrap differences against the two controls. Nothing here reads results/ (the test slice).

    python -m dossier.run_eval --split dev --systems vector,vector_outlet,articles,dossier
    python scripts/dev_gate.py
"""
import json
import sys
from pathlib import Path

from dossier.common import ROOT, queries
from dossier.metrics import bootstrap_diff, official_robust, strict_robust
from dossier.report import NAMES, TYPES, summarize

DEV = ROOT / "results_dev"


def load():
    q = queries()
    d = {}
    for f in sorted(DEV.glob("*.jsonl")):
        rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        for r in rows:
            r["official_r"] = official_robust(r["output"], r["gold"])
            r["strict_r"] = strict_robust(r["output"], r["gold"])
            r["has_ev"] = bool(q[r["qid"]]["evidence_list"])
        d[f.stem] = rows
    return d


def main():
    d = load()
    if not d:
        sys.exit("no results_dev/*.jsonl; run make dev-eval first")
    q = queries()
    print(f"dev split: {len(q)} questions defined, {max(len(v) for v in d.values())} run\n")
    for s, rows in d.items():
        m = summarize(rows)
        print(f"{NAMES.get(s, s):70s} n={m['n']:3d} verbatim={m['official']:5.1f} robust={m['official_robust']:5.1f} "
              f"strict={m['strict_robust']:5.1f} recall={m['recall_pct']:5.1f} all-evidence={m['all_evidence_pct']:5.1f} "
              f"abstain={m['false_abstain_pct']} tok/q={m['prompt_tokens_per_q']} p50={m['latency_p50_s']}")
    print("\nby type (verbatim %):")
    head = "".join(f"{t.replace('_query', ''):>12s}" for t in TYPES if any(r["type"] == t for r in next(iter(d.values()))))
    print(f"{'':70s}{head}")
    for s, rows in d.items():
        print(f"{NAMES.get(s, s):70s}" + "".join(f"{summarize(rows)['by_type'][t]['official'] if t in summarize(rows)['by_type'] else 0:12.1f}"
                                                 for t in TYPES if any(r["type"] == t for r in next(iter(d.values())))))
    print("\npaired bootstrap vs the two controls (official accuracy, robust parse):")
    for a in d:
        for b in ("vector_outlet", "articles"):
            if a == b or b not in d:
                continue
            ra = {r["qid"]: r for r in d[a]}; rb = {r["qid"]: r for r in d[b]}
            common = sorted(set(ra) & set(rb))
            for key, label in (("official", "verbatim"), ("official_r", "robust")):
                diff, lo, hi = bootstrap_diff([ra[i][key] for i in common], [rb[i][key] for i in common])
                star = "" if lo <= 0 <= hi else "  *"
                print(f"  {a:12s} - {b:14s} {label:9s} {100 * diff:+6.1f} pts  CI [{100 * lo:+6.1f}, {100 * hi:+6.1f}]  n={len(common)}{star}")


if __name__ == "__main__":
    main()
