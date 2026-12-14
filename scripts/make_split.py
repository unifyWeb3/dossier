"""Draw disjoint dev and test samples from MultiHop-RAG, stratified by question_type.

Allocation is proportional with largest-remainder rounding, so each split's type mix
matches the full set as closely as integer counts allow. Query ids are row indices
into the pinned MultiHopRAG.json. Output: data/splits/split.json.
"""

import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

SEED = 13
SIZES = {"dev": 100, "test": 600}
ROOT = Path(__file__).resolve().parent.parent
QUERIES = ROOT / "data" / "raw" / "MultiHopRAG.json"
OUT = ROOT / "data" / "splits" / "split.json"


def allocate(counts: dict[str, int], n: int) -> dict[str, int]:
    total = sum(counts.values())
    exact = {k: n * v / total for k, v in counts.items()}
    alloc = {k: int(x) for k, x in exact.items()}
    by_remainder = sorted(counts, key=lambda k: (-(exact[k] - alloc[k]), k))
    for k in by_remainder[: n - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def main() -> None:
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))
    by_type: dict[str, list[int]] = defaultdict(list)
    for i, q in enumerate(queries):
        by_type[q["question_type"]].append(i)

    rng = random.Random(SEED)
    pools = {t: rng.sample(ids, len(ids)) for t, ids in sorted(by_type.items())}
    counts = {t: len(ids) for t, ids in pools.items()}

    splits: dict[str, list[int]] = {}
    taken = {t: 0 for t in pools}
    for name, n in SIZES.items():
        alloc = allocate(counts, n)
        chosen: list[int] = []
        for t, k in alloc.items():
            chosen += pools[t][taken[t] : taken[t] + k]
            taken[t] += k
        splits[name] = sorted(chosen)

    assert not set(splits["dev"]) & set(splits["test"]), "dev and test overlap"
    summary = {
        name: {t: sum(queries[i]["question_type"] == t for i in ids) for t in sorted(pools)}
        for name, ids in splits.items()
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {
                "seed": SEED,
                "source": "MultiHopRAG.json",
                "source_sha256": hashlib.sha256(QUERIES.read_bytes()).hexdigest(),
                "population": counts,
                "strata": summary,
                **splits,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"population": counts, "strata": summary}, indent=1))


if __name__ == "__main__":
    main()
