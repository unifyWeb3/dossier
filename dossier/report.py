"""results/*.jsonl -> results/summary.json + results/TABLE.md. Every number in the README comes from here."""
import json
import numpy as np
from dossier.common import ROOT
from dossier.metrics import bootstrap_diff

R = ROOT / "results"
NAMES = {"vector": "Vector RAG (bge-small + FAISS)", "graph": "SelfGraph retrieve (ablation: no outlet/date edges)",
         "dossier": "Dossier (as-of + outlet/date routing)"}
TYPES = ["inference_query", "comparison_query", "temporal_query", "null_query"]


def load():
    return {s: [json.loads(l) for l in open(R / f"{s}.jsonl")] for s in NAMES if (R / f"{s}.jsonl").exists()}


def pct(x): return None if x is None else round(100 * x, 1)


def summarize(rows):
    n = len(rows); lat = [r["retrieval_s"] + r["generation_s"] for r in rows]
    tem = [r for r in rows if r["type"] == "temporal_query"]
    nul = [r for r in rows if r["type"] == "null_query"]; non = [r for r in rows if r["type"] != "null_query"]
    rec = [r["recall"] for r in rows if r["recall"] is not None]
    return {"n": n, "official": pct(np.mean([r["official"] for r in rows])), "strict": pct(np.mean([r["strict"] for r in rows])),
            "by_type": {t: {"n": sum(r["type"] == t for r in rows), "official": pct(np.mean([r["official"] for r in rows if r["type"] == t])),
                            "strict": pct(np.mean([r["strict"] for r in rows if r["type"] == t]))} for t in TYPES if any(r["type"] == t for r in rows)},
            "blank": sum(r["blank"] for r in rows), "retrieval_errors": sum(bool(r.get("retrieval_error")) for r in rows), "recall_pct": pct(np.mean(rec)),
            "null_precision_pct": pct(np.mean([r["abstained"] for r in nul])) if nul else None,
            "false_abstain_pct": pct(np.mean([r["abstained"] for r in non])) if non else None,
            "prompt_tokens_per_q": round(np.mean([r["prompt_tokens"] for r in rows])), "completion_tokens_per_q": round(np.mean([r["completion_tokens"] for r in rows]), 1),
            "usd_per_q": round(float(np.mean([r["usd"] for r in rows])), 6),
            "latency_p50_s": round(float(np.percentile(lat, 50)), 2), "latency_p95_s": round(float(np.percentile(lat, 95)), 2),
            "retrieval_p50_s": round(float(np.percentile([r["retrieval_s"] for r in rows], 50)), 2),
            "temporal_n": len(tem), "temporal_cited_leaks": sum(r["leaks"] for r in tem),
            "temporal_questions_with_leak_in_context": sum(r["leaks_in_context"] > 0 for r in tem)}


def main():
    d = load(); out = {"systems": {s: summarize(r) for s, r in d.items()}, "pairs": {}}
    for a, b in [("dossier", "vector"), ("dossier", "graph"), ("graph", "vector")]:
        if a in d and b in d:
            ra = {r["qid"]: r for r in d[a]}; rb = {r["qid"]: r for r in d[b]}; common = sorted(set(ra) & set(rb))
            for key in ("official", "strict"):
                diff, lo, hi = bootstrap_diff([ra[i][key] for i in common], [rb[i][key] for i in common])
                out["pairs"][f"{a}-{b}:{key}"] = {"n": len(common), "diff_pts": round(100 * diff, 1), "ci95": [round(100 * lo, 1), round(100 * hi, 1)]}
    (R / "summary.json").write_text(json.dumps(out, indent=1))
    L = ["| System | n | Official acc % | Strict acc % | Blank | Retrieval errors | Recall % | Prompt tok/q | USD/q* | p50 s | p95 s | Temporal leaks (cited / qs with leak in ctx) |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, m in out["systems"].items():
        L.append(f"| {NAMES[s]} | {m['n']} | {m['official']} | {m['strict']} | {m['blank']} | {m['retrieval_errors']} | {m['recall_pct']} | {m['prompt_tokens_per_q']} | {m['usd_per_q']:.5f} | {m['latency_p50_s']} | {m['latency_p95_s']} | {m['temporal_cited_leaks']} / {m['temporal_questions_with_leak_in_context']} of {m['temporal_n']} |")
    L += ["", "Official accuracy by question type (%):", "", "| System | " + " | ".join(TYPES) + " |", "|---|" + "---|" * len(TYPES)]
    for s, m in out["systems"].items():
        L.append(f"| {NAMES[s]} | " + " | ".join(f"{m['by_type'][t]['official']} (n={m['by_type'][t]['n']})" if t in m["by_type"] else "-" for t in TYPES) + " |")
    L += ["", "Null handling (%): share of null_query answered 'Insufficient information' (higher is better) / share of answerable questions wrongly abstained (lower is better):", ""]
    for s, m in out["systems"].items():
        L.append(f"- {NAMES[s]}: {m['null_precision_pct']} / {m['false_abstain_pct']}")
    L += ["", "Paired bootstrap, 95% CI of the accuracy difference in points (1,000 resamples, seed 13):", ""]
    for k, v in out["pairs"].items():
        L.append(f"- {k}: {v['diff_pts']:+} pts, CI [{v['ci95'][0]}, {v['ci95'][1]}], n={v['n']}")
    (R / "TABLE.md").write_text("\n".join(L) + "\n"); print("\n".join(L))
    V, D = out["systems"].get("vector"), out["systems"].get("dossier"); pr = out["pairs"].get("dossier-vector:official")
    head = (f"**Two results hold.** (1) **{D['temporal_questions_with_leak_in_context']} of {D['temporal_n']}** temporal questions get a later-dated article in Dossier's context, versus "
            f"**{V['temporal_questions_with_leak_in_context']} of {V['temporal_n']}** for vector RAG (as-of filtering, by construction). "
            f"(2) Evidence recall in the context is **{D['recall_pct']}%** versus **{V['recall_pct']}%**.\n\n"
            f"**Accuracy is a tie.** Official word-set accuracy is {D['official']}% (Dossier) vs {V['official']}% (vector RAG), difference {pr['diff_pts']:+} points, "
            f"95% CI [{pr['ci95'][0]}, {pr['ci95'][1]}], which includes zero. We do not claim an accuracy win. n={D['n']}, one run, our own test slice.")
    rd = ROOT / "README.md"
    if rd.exists() and "<!-- HEADLINE:start -->" in rd.read_text():
        t = rd.read_text(); a, rest = t.split("<!-- HEADLINE:start -->"); _, b = rest.split("<!-- HEADLINE:end -->")
        rd.write_text(a + "<!-- HEADLINE:start -->\n" + head + "\n<!-- HEADLINE:end -->" + b)
    if rd.exists() and "<!-- TABLE:start -->" in rd.read_text():
        t = rd.read_text(); a, rest = t.split("<!-- TABLE:start -->"); _, b = rest.split("<!-- TABLE:end -->")
        rd.write_text(a + "<!-- TABLE:start -->\n" + "\n".join(L) + "\n<!-- TABLE:end -->" + b)

if __name__ == "__main__":
    main()
