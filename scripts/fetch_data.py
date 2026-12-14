"""Download MultiHop-RAG at a pinned revision and verify each file's SHA-256.

Fails loudly on any hash mismatch so a changed upstream file cannot slip into an evaluation.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

REVISION = "71ac0d0bd1f951d2d6b70311f7d2ae404e1ffa82"
BASE = f"https://huggingface.co/datasets/yixuantt/MultiHopRAG/resolve/{REVISION}"
FILES = {
    "corpus.json": "20b61b5ab84de84a927420c5d265b7ec8d859ae49980699958a787ade9e4d28f",
    "MultiHopRAG.json": "03cfb4926461f868684903aadc8024447bdda5bb3f6804741424cce338515bff",
}
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        path = RAW / name
        if not path.exists() or sha256(path) != expected:
            tmp = path.with_suffix(".part")
            urllib.request.urlretrieve(f"{BASE}/{name}", tmp)
            tmp.replace(path)
        actual = sha256(path)
        if actual != expected:
            print(f"FAIL {name}: sha256 {actual} != {expected}", file=sys.stderr)
            return 1
        print(f"ok {name} {actual}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
