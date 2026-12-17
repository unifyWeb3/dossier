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
