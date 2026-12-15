"""Compare a regenerated results/summary.json against the committed one on STABLE fields only.

Usage: python scripts/check_results.py <committed_summary.json> <new_summary.json>

Exit 0 when every compared field matches exactly, 1 on any difference, 2 on usage/read errors.
Latency (latency_p50_s, latency_p95_s) is measured live on each run, so it is deliberately not compared.
"""
import json
import sys

# Stable per-system numbers (see dossier/report.py:summarize).
SYSTEM_FIELDS = [
    "n", "official", "official_robust", "strict", "strict_robust",
    "blank", "retrieval_errors",
    "recall_pct", "all_evidence_pct", "null_precision_pct", "false_abstain_pct",
    "prompt_tokens_per_q", "completion_tokens_per_q", "usd_per_q",
    "temporal_n", "temporal_cited_leaks", "temporal_questions_with_leak_in_context",
]
TYPE_FIELDS = ["official", "official_robust", "strict"]
PAIR_FIELDS = ["diff_pts", "ci95"]

MISSING = object()


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(2)


def load(path):
    try:
        with open(path) as f:
            data = json.load(f)
    except OSError as e:
        die(f"cannot read {path}: {e}")
    except json.JSONDecodeError as e:
        die(f"{path} is not valid JSON: {e}")
    if not isinstance(data, dict):
        die(f"{path}: expected a JSON object at the top level")
    return data


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def same(a, b):
    """Exact value equality; JSON numbers compare by value (1 == 1.0), lists element-wise."""
    if a is MISSING or b is MISSING:
        return a is b
    if is_num(a) and is_num(b):
        return float(a) == float(b)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def show(v):
    if v is MISSING:
        return "<missing>"
    if isinstance(v, str) and v.startswith("<") and v.endswith(">"):
        return v   # structural marker such as <absent>/<present>
    if isinstance(v, (list, dict)):
        return json.dumps(v, separators=(", ", ": "))
    return repr(v) if isinstance(v, str) else str(v)


def walk_systems(old, new):
    """Yield (scope, field, committed, regenerated) for every stable system/type field."""
    so = old.get("systems") or {}
    sn = new.get("systems") or {}
    for system in sorted(set(so) | set(sn)):
        a = so.get(system, MISSING)
        b = sn.get(system, MISSING)
        if a is MISSING or b is MISSING:
            yield (f"systems.{system}", "<system>",
                   "<absent>" if a is MISSING else "<present>", "<absent>" if b is MISSING else "<present>")
            continue
        for field in SYSTEM_FIELDS:
            yield f"{system}", field, a.get(field, MISSING), b.get(field, MISSING)
        to = a.get("by_type") or {}
        tn = b.get("by_type") or {}
        for qtype in sorted(set(to) | set(tn)):
            ao = to.get(qtype, MISSING)
            bo = tn.get(qtype, MISSING)
            if ao is MISSING or bo is MISSING:
                yield (f"{system}.by_type.{qtype}", "<type>",
                       "<absent>" if ao is MISSING else "<present>", "<absent>" if bo is MISSING else "<present>")
                continue
            for field in TYPE_FIELDS:
                yield f"{system}.by_type.{qtype}", field, ao.get(field, MISSING), bo.get(field, MISSING)


def walk_pairs(old, new):
    po = old.get("pairs") or {}
    pn = new.get("pairs") or {}
    for key in sorted(set(po) | set(pn)):
        a = po.get(key, MISSING)
        b = pn.get(key, MISSING)
        if a is MISSING or b is MISSING:
            yield (f"pairs.{key}", "<pair>",
                   "<absent>" if a is MISSING else "<present>", "<absent>" if b is MISSING else "<present>")
            continue
        for field in PAIR_FIELDS:
            yield f"pairs.{key}", field, a.get(field, MISSING), b.get(field, MISSING)


def table(rows):
    head = ("scope", "field", "committed", "regenerated")
    widths = [max(len(head[i]), *(len(r[i]) for r in rows)) for i in range(4)]
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(head))
    out = [line, "  ".join("-" * w for w in widths)]
    for r in rows:
        out.append("  ".join(r[i].ljust(widths[i]) for i in range(4)))
    return "\n".join(out)


def main(argv):
    if len(argv) != 3:
        die("usage: python scripts/check_results.py <committed_summary.json> <new_summary.json>")
    old = load(argv[1])
    new = load(argv[2])

    checked = 0
    rows = []
    for scope, field, a, b in list(walk_systems(old, new)) + list(walk_pairs(old, new)):
        checked += 1
        if not same(a, b):
            rows.append((scope, field, show(a), show(b)))

    n_sys = len(old.get("systems") or {}) or len(new.get("systems") or {})
    if n_sys == 0:
        die("no systems found in either summary; nothing was compared")

    if rows:
        print(f"{len(rows)} mismatch(es) across {checked} compared fields "
              f"({n_sys} systems, latency excluded):\n")
        print(table(rows))
        print(f"\nFAIL: regenerated numbers differ from the committed ones in {argv[1]}")
        return 1

    print(f"OK: {checked} stable fields match exactly "
          f"({n_sys} systems, pairs diff_pts/ci95, latency excluded)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
