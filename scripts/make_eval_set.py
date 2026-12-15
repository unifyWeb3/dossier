"""Draw the 200-query eval slice from the committed test split (seed 13, stratified by question_type).

MultiHop-RAG has no official split; this protocol is ours (see docs/PROTOCOL.md).
Output: data/splits/eval200.json  (query ids = row indices into MultiHopRAG.json)
"""
import json, random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
N, SEED = 200, 13
queries = json.loads((ROOT / "data/raw/MultiHopRAG.json").read_text())
split = json.loads((ROOT / "data/splits/split.json").read_text())
by_type = defaultdict(list)
for i in split["test"]:
    by_type[queries[i]["question_type"]].append(i)
total = sum(map(len, by_type.values()))
exact = {t: N * len(v) / total for t, v in by_type.items()}
alloc = {t: int(x) for t, x in exact.items()}
for t in sorted(exact, key=lambda t: (-(exact[t] - alloc[t]), t))[: N - sum(alloc.values())]:
    alloc[t] += 1
rng = random.Random(SEED)
ids = []
for t in sorted(by_type):
    ids += rng.sample(sorted(by_type[t]), alloc[t])
out = {"seed": SEED, "from": "split.json:test", "alloc": alloc, "ids": sorted(ids)}
(ROOT / "data/splits/eval200.json").write_text(json.dumps(out, indent=1))
print(alloc, len(ids))
