"""Export recorded answers to site/ (static replay: index.html + replay.json). No keys, no backend.
Recorded rows come from results/*.jsonl (make eval). Demo questions are additionally asked at several as-of dates
through the same Dossier.ask()/compare() code and cached like everything else."""
import asyncio, json, shutil
from datetime import date, timedelta
from dossier.answer import Dossier, compare
from dossier.common import *

KEEP = ("question", "answer", "text", "output", "pred", "abstained", "as_of", "outlets", "citations", "path", "prompt_tokens",
        "completion_tokens", "usd", "retrieval_s", "generation_s", "leaks", "leaks_in_context", "sides", "mode")
slim = lambda r: {k: r[k] for k in KEEP if k in r}


async def main():
    R = ROOT / "results"
    rows = {s: {r["qid"]: r for r in map(json.loads, open(R / f"{s}.jsonl"))} for s in ("vector", "dossier") if (R / f"{s}.jsonl").exists()}
    q = queries(); ids = eval_ids()
    demo = []
    for t in ("comparison_query", "inference_query", "temporal_query"):
        demo += [i for i in ids if q[i]["question_type"] == t and i in rows["dossier"] and len(rows["dossier"][i]["outlets"]) >= 2][:3]
    order = demo + [i for i in ids if i not in demo]
    out = []
    async with Dossier() as D:
        for i in order:
            it = q[i]; e = {"qid": i, "type": it["question_type"], "query": it["query"], "gold": it["answer"],
                            "runs": {s: slim(rows[s][i]) for s in rows if i in rows[s]}}
            for s in e["runs"]: e["runs"][s]["output"] = e["runs"][s].get("output", "")
            if i in demo:
                dates = sorted(x["published_at"][:10] for x in it["evidence_list"])
                first = date.fromisoformat(dates[0]); last = dates[-1]
                e["compare"] = slim(await compare(D, it["query"], None))
                e["runs"]["dossier_asof"] = {}
                for label, d in ((f"as of {(first - timedelta(days=1)).isoformat()} (before this reporting)", (first - timedelta(days=1)).isoformat()),
                                 (f"as of {dates[0]} (first report only)", dates[0]), (f"as of {last} (all reporting)", last)):
                    e["runs"]["dossier_asof"][label] = slim(await compare(D, it["query"], d))
            out.append(e)
    site = ROOT / "site"; site.mkdir(exist_ok=True)
    shutil.copy(ROOT / "static/index.html", site / "index.html")
    summ = json.loads((R / "summary.json").read_text()) if (R / "summary.json").exists() else {}
    (site / "replay.json").write_text(json.dumps({"summary": summ, "questions": out}, separators=(",", ":")))
    print("site/replay.json", (site / "replay.json").stat().st_size // 1024, "KB;", len(out), "questions;", len(demo), "with as-of series")

asyncio.run(main())
