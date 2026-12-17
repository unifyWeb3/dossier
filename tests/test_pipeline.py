import json
from dossier.common import ROOT, eval_ids, queries, article_id, outlet_id
from dossier.answer import eod

def test_eval_slice_is_stratified_subset_of_test():
    split = json.loads((ROOT / "data/splits/split.json").read_text())
    ids = eval_ids(); assert len(ids) == 200 and set(ids) <= set(split["test"]) and not set(ids) & set(split["dev"])


def test_dev_split_is_disjoint_and_usable():
    from dossier.common import dev_ids
    ids = dev_ids(); split = json.loads((ROOT / "data/splits/split.json").read_text())
    assert len(ids) == 100 and set(ids) == set(split["dev"]) and not set(ids) & set(eval_ids())

def test_eod_inclusive():
    assert eod("2023-10-05") == "2023-10-05T23:59:59+00:00" and eod(None) is None

def test_ids_deterministic():
    assert article_id("u") == article_id("u") and outlet_id("The Verge") == "outlet:the-verge"

def test_llm_cache_key_stable(tmp_path, monkeypatch):
    import dossier.llm as l
    monkeypatch.setattr(l, "CACHE", tmp_path)
    (tmp_path).mkdir(exist_ok=True)
    import hashlib
    msgs = [{"role": "user", "content": "x"}]
    key = hashlib.sha256(json.dumps([l.MODEL, msgs, l.PARAMS], sort_keys=True).encode()).hexdigest()
    (tmp_path / f"{key}.json").write_text(json.dumps({"text": "hi", "prompt_tokens": 1, "completion_tokens": 1, "latency_s": 0.1, "finish": "stop"}))
    assert l.chat(msgs)["cached"] is True


def test_retrieval_tie_breaks_do_not_depend_on_input_order():
    """Equal-scoring articles must pack identically however the caller's set happens to iterate."""
    import numpy as np
    from selfgraph.extraction.chunking import count_tokens
    from dossier.systems import pack_articles, _candidate_order

    class S:
        def __init__(self):
            self.arts = {u: {"source": "A", "published_at": "2023-01-01", "title": u} for u in ("u1", "u2")}
            self.chunks = [{"url": "u1", "text": "aaa"}, {"url": "u2", "text": "bbb"}]
            self.by_url = {"u1": [0], "u2": [1]}
            self.emb = np.array([[1.0, 0.0], [1.0, 0.0]], dtype="float32")

        def qvec(self, q):
            return np.array([[1.0, 0.0]], dtype="float32")

        def header(self, u):
            return u

        def pack_ids(self, ids, budget=3000):
            parts, urls, kept, used = [], [], [], 0
            for ci in ids:
                txt = f'[{len(parts)+1}] {self.header(self.chunks[ci]["url"])}\n{self.chunks[ci]["text"]}'
                t = count_tokens(txt)
                if used + t > budget:
                    break
                parts.append(txt); urls.append(self.chunks[ci]["url"]); kept.append(ci); used += t
            return "\n\n".join(parts), urls, kept

    s = S()
    a = pack_articles(s, "q", ["u1", "u2"], score={"u1": 0.5, "u2": 0.5})
    b = pack_articles(s, "q", ["u2", "u1"], score={"u1": 0.5, "u2": 0.5})
    assert a["urls"] == b["urls"]
    assert _candidate_order(s, "q", ("A",), ["u1", "u2"])[0] == _candidate_order(s, "q", ("A",), ["u2", "u1"])[0]
