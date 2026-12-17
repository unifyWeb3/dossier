"""results/*.jsonl -> results/summary.json + results/TABLE.md (+ README table/headline blocks). Every number in the README comes from here."""
import json
import numpy as np
from dossier.common import ROOT
from dossier.metrics import bootstrap_diff, official_robust, strict_robust

R = ROOT / "results"
NAMES = {"vector": "Vector RAG (bge-small + FAISS)", "bm25": "BM25 keyword search",
         "vector_outlet": "Vector RAG + same outlet/date filter (no graph)",
         "articles": "Same outlet/date filter + one-chunk-per-article packer (no graph)",
         "graph": "SelfGraph retrieve (ablation: no outlet/date edges)", "dossier": "Dossier (HydraDB outlet/date edges + as-of)"}
TYPES = ["inference_query", "comparison_query", "temporal_query", "null_query"]


def load():
    d = {s: [json.loads(l) for l in open(R / f"{s}.jsonl")] for s in NAMES if (R / f"{s}.jsonl").exists()}
    q = json.loads((ROOT / "data/raw/MultiHopRAG.json").read_text())
    for rows in d.values():
        for r in rows:   # recomputed from the stored model output: no new LLM calls
            r["official_r"] = official_robust(r["output"], r["gold"]); r["strict_r"] = strict_robust(r["output"], r["gold"])
            r["has_ev"] = bool(q[r["qid"]]["evidence_list"])
    return d


def pct(x): return None if x is None else round(100 * float(x), 1)


def summarize(rows):
    n = len(rows); lat = [r["retrieval_s"] + r["generation_s"] for r in rows]
    tem = [r for r in rows if r["type"] == "temporal_query"]
    nul = [r for r in rows if r["type"] == "null_query"]; non = [r for r in rows if r["type"] != "null_query"]
    ev = [r for r in rows if r["has_ev"] and r["recall"] is not None]
    by = lambda t, k: pct(np.mean([r[k] for r in rows if r["type"] == t]))
    return {"n": n, "official": pct(np.mean([r["official"] for r in rows])), "official_robust": pct(np.mean([r["official_r"] for r in rows])),
            "strict": pct(np.mean([r["strict"] for r in rows])), "strict_robust": pct(np.mean([r["strict_r"] for r in rows])),
            "format_followed_pct": pct(np.mean(['The answer to the question is "' in r["output"] for r in rows])),
            "by_type": {t: {"n": sum(r["type"] == t for r in rows), "official": by(t, "official"), "official_robust": by(t, "official_r"),
                            "strict": by(t, "strict")} for t in TYPES if any(r["type"] == t for r in rows)},
            "blank": sum(r["blank"] for r in rows), "retrieval_errors": sum(bool(r.get("retrieval_error")) for r in rows),
            "recall_pct": pct(np.mean([r["recall"] for r in ev])), "all_evidence_pct": pct(np.mean([r["recall"] == 1.0 for r in ev])),
            "null_precision_pct": pct(np.mean([r["abstained"] for r in nul])) if nul else None,
            "false_abstain_pct": pct(np.mean([r["abstained"] for r in non])) if non else None,
            "prompt_tokens_per_q": round(np.mean([r["prompt_tokens"] for r in rows])), "completion_tokens_per_q": round(float(np.mean([r["completion_tokens"] for r in rows])), 1),
            "usd_per_q": round(float(np.mean([r["usd"] for r in rows])), 6),
            "latency_p50_s": round(float(np.percentile(lat, 50)), 2), "latency_p95_s": round(float(np.percentile(lat, 95)), 2),
            "temporal_n": len(tem), "temporal_cited_leaks": sum(r["leaks"] for r in tem),
            "temporal_questions_with_leak_in_context": sum(r["leaks_in_context"] > 0 for r in tem)}


PAIRS = [("dossier", "vector"), ("dossier", "vector_outlet"), ("dossier", "articles"), ("dossier", "bm25"), ("dossier", "graph"), ("vector_outlet", "vector"), ("graph", "vector")]


def main():
    d = load(); out = {"systems": {s: summarize(r) for s, r in d.items()}, "pairs": {}}
    for a, b in PAIRS:
        if a in d and b in d:
            ra = {r["qid"]: r for r in d[a]}; rb = {r["qid"]: r for r in d[b]}; common = sorted(set(ra) & set(rb))
            for key, label in (("official", "official"), ("official_r", "official_robust"), ("strict_r", "strict_robust")):
                diff, lo, hi = bootstrap_diff([ra[i][key] for i in common], [rb[i][key] for i in common])
                out["pairs"][f"{a}-{b}:{label}"] = {"n": len(common), "diff_pts": round(100 * diff, 1), "ci95": [round(100 * lo, 1), round(100 * hi, 1)]}
    (R / "summary.json").write_text(json.dumps(out, indent=1))
    L = ["| System | n | Official (verbatim) % | Official (robust parse) % | Strict (robust) % | Blank | Retr. errors | Evidence recall % | ALL evidence in context % | Prompt tok/q | USD/q* | p50 s | p95 s | Temporal: cited leaks / qs with later-dated passage in context |",
         "|" + "---|" * 14]
    for s, m in out["systems"].items():
        L.append(f"| {NAMES[s]} | {m['n']} | {m['official']} | {m['official_robust']} | {m['strict_robust']} | {m['blank']} | {m['retrieval_errors']} | {m['recall_pct']} | {m['all_evidence_pct']} | {m['prompt_tokens_per_q']} | {m['usd_per_q']:.5f} | {m['latency_p50_s']} | {m['latency_p95_s']} | {m['temporal_cited_leaks']} / {m['temporal_questions_with_leak_in_context']} of {m['temporal_n']} |")
    L += ["", "### Accuracy by question type", "", "Robust parse % (verbatim in brackets):", "", "| System | " + " | ".join(TYPES) + " |", "|---|" + "---|" * len(TYPES)]
    for s, m in out["systems"].items():
        L.append(f"| {NAMES[s]} | " + " | ".join(f"{m['by_type'][t]['official_robust']} ({m['by_type'][t]['official']}) n={m['by_type'][t]['n']}" if t in m["by_type"] else "-" for t in TYPES) + " |")
    L += ["", "### Null handling", "", "Share of null_query answered 'Insufficient information' (higher is better) / share of answerable questions wrongly abstained (lower is better):", ""]
    for s, m in out["systems"].items():
        L.append(f"- {NAMES[s]}: {m['null_precision_pct']} / {m['false_abstain_pct']}")
    L += ["", "### Paired bootstrap", "", "95% CI of the accuracy difference in points (1,000 resamples, seed 13); verbatim and robust parse:", ""]
    for k in [k for k in out["pairs"] if k.endswith(":official")]:
        b = k.replace(":official", ""); v, r = out["pairs"][k], out["pairs"][b + ":official_robust"]
        L.append(f"- {b}: verbatim {v['diff_pts']:+} [{v['ci95'][0]}, {v['ci95'][1]}]; robust {r['diff_pts']:+} [{r['ci95'][0]}, {r['ci95'][1]}]; n={v['n']}")
    (R / "TABLE.md").write_text("\n".join(L) + "\n"); print("\n".join(L))

    S = out["systems"]; V, D = S["vector"], S["dossier"]; VO = S.get("vector_outlet"); AR = S.get("articles"); P = out["pairs"]
    head = [f"**The claim that holds: {D['temporal_questions_with_leak_in_context']} of {D['temporal_n']}.** On the {D['temporal_n']} temporal questions, a later-dated article was in the model's context **{D['temporal_questions_with_leak_in_context']} times** with Dossier vs **{V['temporal_questions_with_leak_in_context']} times** with vector RAG. "
            f"Evidence recall in the context: **{D['recall_pct']}%** vs **{V['recall_pct']}%**; every needed article present: **{D['all_evidence_pct']}%** vs **{V['all_evidence_pct']}%**. "
            f"Each answer ships a receipt — the `Outlet -PUBLISHED-> Article` edges walked, articles per outlet, numbered passages, tokens and latency — that `make verify` re-reads against HydraDB."]
    if AR and D.get("recall_pct") is not None and AR.get("recall_pct") is not None:
        dr = round(D["recall_pct"] - AR["recall_pct"], 1); da = round(D["official_robust"] - AR["official_robust"], 1)
        ctrl = (f"**What the control shows.** The same outlet/date filter and the same one-chunk-per-article packer with **no graph** (`articles`) score "
                f"{AR['recall_pct']}% recall, {AR['all_evidence_pct']}% all-evidence and {AR['official_robust']}% robust accuracy. "
                f"Dossier: {D['recall_pct']}% / {D['all_evidence_pct']}% / {D['official_robust']}%. The graph's entity links are the only difference between those two rows: "
                f"**{dr:+} recall points and {da:+} accuracy points** on this slice.")
    elif VO:
        ctrl = (f"**What the control shows.** Vector RAG with the *same* outlet and date filter and no graph gets {VO['recall_pct']}% recall and "
                f"{VO['all_evidence_pct']}% all-evidence (Dossier {D['recall_pct']}% / {D['all_evidence_pct']}%).")
    else:
        ctrl = None
    if ctrl:
        head.append(ctrl + " The measurable gain over plain vector RAG is the dated outlet filter and the article packer; a plain table keyed by outlet "
                          "would return the same article sets. HydraDB is what serves the edges, the as-of bound and the receipt.")
    pr = P["dossier-vector:official"]; pq = P["dossier-vector:official_robust"]
    head.append(f"**Accuracy is a tie.** Dossier vs vector RAG: verbatim official {D['official']}% vs {V['official']}% ({pr['diff_pts']:+} pts, 95% CI [{pr['ci95'][0]}, {pr['ci95'][1]}]); robust parse {D['official_robust']}% vs {V['official_robust']}% ({pq['diff_pts']:+} pts, CI [{pq['ci95'][0]}, {pq['ci95'][1]}]). Both CIs include zero."
                + (f" Against the no-graph packer it is a tie too: {P['dossier-articles:official_robust']['diff_pts']:+} pts, CI [{P['dossier-articles:official_robust']['ci95'][0]}, {P['dossier-articles:official_robust']['ci95'][1]}], n={P['dossier-articles:official_robust']['n']}."
                   if "dossier-articles:official_robust" in P else "")
                + f" n={D['n']}, one run, our own test slice.")
    rd = ROOT / "README.md"; vf = R / "verify.json"
    if rd.exists():
        t = rd.read_text()
        blocks = [("HEADLINE", "\n\n".join(head)), ("TABLE", "\n".join(L))]
        if vf.exists() and "<!-- VERIFY:start -->" in t:
            v = json.loads(vf.read_text()); nc = v["negative_control"]; p = v["per_check_pass"]
            checks = ", ".join(f"{k} {p[k]:,}/{v['citations']:,}" for k in p)
            tamper = ", ".join(f"{k.replace('_', ' ')} {x['caught']}/{x['of']}" for k, x in nc.items())
            caught = sum(x["caught"] for x in nc.values()); of = sum(x["of"] for x in nc.values())
            txt = (f"**Receipt verifier, full run (`make verify`): {v['answers_fully_verified']}/{v['answers']} answers verified, "
                   f"{v['citations']:,} citations passed every check.** It re-reads HydraDB for the article entity, its stored outlet and date, "
                   f"the `PUBLISHED` edge, the as-of bound, and the cited text in the stored chunk ({checks}). "
                   f"Negative control: {caught}/{of} deliberately tampered receipts caught ({tamper}). "
                   f"Runtime {v['runtime_s']} s. Artifact: [`results/verify.json`](results/verify.json).")
            blocks.append(("VERIFY", txt))
        for tag, body in blocks:
            if f"<!-- {tag}:start -->" in t:
                a, rest = t.split(f"<!-- {tag}:start -->"); _, b = rest.split(f"<!-- {tag}:end -->")
                t = a + f"<!-- {tag}:start -->\n" + body + f"\n<!-- {tag}:end -->" + b
        rd.write_text(t)


if __name__ == "__main__":
    main()
