import json, os, re, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    """Load .env and the HydraDB token into os.environ. Never prints values."""
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    tok = ROOT / ".hydradb/auth-token.local"
    if tok.exists():
        os.environ.setdefault("SELFGRAPH_AUTH", tok.read_text().strip())
    os.environ.setdefault("SELFGRAPH_STORE", "hydradb")
    os.environ.setdefault("SELFGRAPH_URI", "bolt://127.0.0.1:7687")


def corpus():
    return json.loads((ROOT / "data/raw/corpus.json").read_text())


def queries():
    return json.loads((ROOT / "data/raw/MultiHopRAG.json").read_text())


def eval_ids(n=None):
    ids = json.loads((ROOT / "data/splits/eval200.json").read_text())["ids"]
    return ids[:n] if n else ids


def split_ids(name="test"):
    """Query ids of a named split from data/splits/split.json (dev 100 / test 600, seed 13)."""
    return json.loads((ROOT / "data/splits/split.json").read_text())[name]


def dev_ids(n=None):
    ids = split_ids("dev")
    return ids[:n] if n else ids


def evidence_urls(ids):
    q = queries()
    return sorted({e["url"] for i in ids for e in q[i]["evidence_list"]})


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def outlet_id(source):
    return f"outlet:{slug(source)}"


def article_id(url):
    return "article:" + hashlib.sha1(url.encode()).hexdigest()[:12]
