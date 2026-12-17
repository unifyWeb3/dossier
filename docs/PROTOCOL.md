# Evaluation protocol

MultiHop-RAG ships **no official train/test split**. The split and the eval slice below are *our* protocol, not the benchmark's.

## Data
- Corpus and queries: MultiHop-RAG (Tang & Yang, ODC-BY), pinned HuggingFace revision in `scripts/fetch_data.py`, SHA-256 verified.
- `data/splits/split.json`: dev 100 / test 600, stratified by `question_type`, seed 13 (`scripts/make_split.py`).
- `data/splits/eval200.json`: **200 queries drawn from the test split**, stratified by `question_type`, seed 13 (`scripts/make_eval_set.py`): 64 inference, 67 comparison, 45 temporal, 24 null.
- SHA-256: `7fa4712838a561f3...` (split.json), `a12010dc49859b34...` (eval200.json); full hashes: `sha256sum data/splits/*.json`.

## Corpus scope (a limitation, stated up front)
Both systems index **only the 195 articles that hold the evidence for the 200 queries**, not all 609. This makes retrieval easier than the full benchmark for *both* systems, so absolute accuracy is higher than a full-corpus run would give. Comparisons between systems are on identical corpora. Ingest of the remaining 414 articles was not run (time).

## Systems (same LLM, answer prompt, 3,000-token context budget, temperature 0, max_tokens 1024)
LLM: `nvidia/nemotron-3.5-lightning-30b-a3b` on NVIDIA's OpenAI-compatible endpoint, thinking off (`enable_thinking=false`). Five test calls before the run returned no blanks; blank answers are a reported metric.
- **vector**: SelfGraph `chunk_text` chunks (512 tokens, 64 overlap), BAAI/bge-small-en-v1.5 (CPU), FAISS flat inner product, top-k cut to the budget. Chunks carry an `outlet | date | title` header so the baseline can see outlet and date.
- **graph** (ablation): SelfGraph 0.3.0 on HydraDB 0.5.0, `level="balanced"` (spaCy NER, no LLM calls at ingest), `retrieve(query, numbered=True, budget_tokens=3000, as_of=...)`. No outlet/date routing.
- **dossier**: as-of filter + `Outlet -PUBLISHED-> Article` routing, then **one chunk per article**. If the question names outlets, walk each outlet's PUBLISHED edges in HydraDB (filtered to articles dated on or before as-of), rank the candidate articles by their best chunk (bge-small), put the best article of every named outlet first, then the rest by score, and append up to two articles that the query's **entity links** reach but the outlet filter does not (`EXTRA_ARTICLES`, minimum summed IDF 2.0). Order by date, answer, cite. Abstains without an LLM call when nothing before the as-of date supports the question.
- **articles** (control): the same outlet/date routing and the same one-chunk-per-article packer with **no entity links**. `dossier` and `articles` differ only by the appended entity articles, so the paired difference isolates the graph's contribution.
- Why one chunk per article: a multi-hop question needs every evidence article in the context, and two chunks of one article spend budget a second article needs.
- Ingest writes, per article, `insert.facts` (Outlet, Article, Outlet-PUBLISHED->Article with `published_at`) and `insert.text(title + body, source_id=url, event_time=published_at)`.

## As-of and leaks
Only temporal questions get an as-of date: the date of the latest evidence article (inclusive end of day). Vector RAG cannot filter by date and is scored with the same cut-off to *count* leaks. **Leak** = a passage in the context (or cited by the answer) dated after the as-of date. A date filter on vector metadata would also remove leaks; the claim here is only about the systems as built.

## Metrics
- **Official**: `has_intersection` / `extract_answer` vendored verbatim from MultiHop-RAG `qa_evaluate.py` (word-set overlap, lenient). Headline, because it is the benchmark's own rule.
- **Strict**: normalised exact match, reported next to it because the official rule is lenient.
- Blank answers, abstention rate on null vs answerable questions, retrieval recall (share of evidence articles present in the context), tokens, USD per question (assumed price constant in `dossier/answer.py`: NVIDIA's endpoint is free tier, so USD is *tokens x an assumed reference price*, not a bill), p50/p95 latency (retrieval + generation; generation time is replayed from the first uncached call).
- 95% bootstrap CI (1,000 resamples, seed 13), paired over questions.

## What was tuned, and on what
Budget, chunk size, answer prompt, temperature and the LLM were fixed before any scoring and never changed.
The **retrieval policy** was chosen on the **dev split** (100 questions that share no query and no article with the
200-question test slice, `tests/test_pipeline.py::test_splits_are_disjoint`), *before* the test slice was re-scored.

Dev retrieval, 88 questions that have evidence (`scripts/eval_retrieval.py`, article in context = retrieved):

| arm | evidence recall | every evidence article in context |
|---|---|---|
| vector top-k | 0.676 | 0.409 |
| vector + outlet/date filter (round-robin chunks) | 0.775 | 0.511 |
| vector + filter + one chunk per article (`articles`, control) | 0.860 | 0.682 |
| `articles` + entity-linked extras (`dossier`) | 0.869 | 0.705 |

Dev accuracy, all 100 questions (`make dev-eval`): vector 56.0, vector + filter 57.0, `articles` 56.0, `dossier` 57.0
verbatim. `dossier` − `articles` is +1.0 pts, 95% CI [−2.0, +5.0]: the graph's extras do not move accuracy on this
slice. What they do is put more of the evidence in the context (+2.3 points of all-evidence, 62 vs 60 of 88 questions).

Rejected on dev, so not shipped: entity reranking inside the outlet set (`cos + a·idf`, `cos + a·coverage`: neutral to
negative at every weight), outlet round-robin over articles (−0.6 to −5.8 pts recall), and a reserved entity slot in
the middle of the packed context (negative at every position and threshold).

The test slice (`results/`) is scored after that policy was frozen, once, with the shipped code. A 6-question smoke run
on the first six eval questions checked that the pipeline ran and timed retrieval; nothing was changed from its results.

**Reproducibility fix after the first run.** Retrieval built candidate and entity sets as Python `set`s, so
equal-scoring articles could order differently in each process (`PYTHONHASHSEED`), changing the context and the LLM
cache key. Ties are now ordered by article URL (lowest chunk id inside an article), and the affected test rows were
re-run once with the fixed code. The tie-break is fixed and arbitrary; it was not selected by accuracy. A replay under
two different hash seeds now produces identical contexts for all 200 questions.

## Skipped for time
Hybrid (BM25 + vector) baseline; the full 609-article corpus; the depth/k/strategy sweep; `check_answerable` as a per-query gate (it did not return within 4 minutes on this graph, see FRICTION.md).
