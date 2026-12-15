"""Metrics. has_intersection and extract_answer are vendored VERBATIM from
MultiHop-RAG qa_evaluate.py (https://github.com/yixuantt/MultiHop-RAG, commit 33d3ad0, ODC-BY dataset / repo credit
to Yixuan Tang and Yi Yang). The official rule is lenient (any shared word counts), so we also report a strict match."""
import re, string
import numpy as np


def has_intersection(prediction: str, gold: str) -> bool:
    return bool(set(prediction.split()).intersection(gold.split()))


def extract_answer(text: str) -> str:
    match = re.search(r'The answer to the question is "(.*?)"', text)
    return match.group(1) if match else text
# ---- end vendored code ----


def official(model_text: str, gold: str) -> bool:
    return has_intersection(extract_answer(model_text).lower(), gold.lower())


def norm(s: str) -> str:
    s = s.lower().strip().strip("<>")
    s = "".join(c for c in s if c not in string.punctuation.replace("-", ""))
    s = re.sub(r"\b(the|a|an)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def strict(model_text: str, gold: str) -> bool:
    return norm(extract_answer(model_text)) == norm(gold)


def is_insufficient(model_text: str) -> bool:
    return "insufficient information" in extract_answer(model_text).lower()


def bootstrap_diff(a, b, n=1000, seed=13):
    """95% CI of mean(a)-mean(b), paired resample over questions."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), (n, len(a)))
    d = (a[idx] - b[idx]).mean(1)
    return float(a.mean() - b.mean()), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))
