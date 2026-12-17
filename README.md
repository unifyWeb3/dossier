<div align="center">

<img src="docs/brand/dossier-overview.png" alt="Dossier answering a two-outlet comparison at an as-of date: four guided stops, stat tiles for zero later-dated passages, 83.3 percent evidence recall and the no-graph control, the answer, and the receipt showing the two outlet edges walked plus the entity links that added two articles outside the named outlets" width="860" />

# Dossier

[![license](https://img.shields.io/badge/license-MIT-black)](LICENSE)
[![CI](https://github.com/unifyWeb3/dossier/actions/workflows/eval.yml/badge.svg)](https://github.com/unifyWeb3/dossier/actions/workflows/eval.yml)
![tests](https://img.shields.io/badge/tests-10%20passing-2FA46A)
![benchmark](https://img.shields.io/badge/benchmark-MultiHop--RAG-200%20questions-8a5a14)
![systems](https://img.shields.io/badge/scored%20systems-6-8a5a14)
[![live](https://img.shields.io/badge/live-replay-1b1512)](https://dossier-replay.vercel.app)

### Ask what each outlet reported. **Only what was known by your date.**

Dossier answers comparison, temporal and inference questions across news outlets, then shows its
receipt: the `Outlet -PUBLISHED-> Article` edges it walked, the articles each outlet held before
your cut-off, and numbered sources you can open. Built for *Prove It: the HydraDB Hackathon* on
**HydraDB 0.5.0** and **SelfGraph 0.3.0**; measured on **MultiHop-RAG**.

**[ Demo video ↗ ](https://youtu.be/VzFN4pVNHsA)** · **[ Live replay ↗ ](https://dossier-replay.vercel.app)** · **[ Verify it yourself ↗ ](#verify-it-yourself-in-30-seconds)** · **[ API ↗ ](#api-one-call)** · **[ Protocol ↗ ](docs/PROTOCOL.md)**

</div>

---

## The short version

<!-- HEADLINE:start -->
**The claim that holds: 0 of 45.** On the 45 temporal questions, a later-dated article was in the model's context **0 times** with Dossier vs **13 times** with vector RAG. Evidence recall in the context: **83.3%** vs **60.8%**; every needed article present: **61.4%** vs **31.8%**. Each answer ships a receipt — the `Outlet -PUBLISHED-> Article` edges walked, articles per outlet, numbered passages, tokens and latency — that `make verify` re-reads against HydraDB.

**What the control shows.** The same outlet/date filter and the same one-chunk-per-article packer with **no graph** (`articles`) score 82.9% recall, 61.4% all-evidence and 75.0% robust accuracy. Dossier: 83.3% / 61.4% / 76.0%. The graph's entity links are the only difference between those two rows: **+0.4 recall points and +1.0 accuracy points** on this slice. The measurable gain over plain vector RAG is the dated outlet filter and the article packer; a plain table keyed by outlet would return the same article sets. HydraDB is what serves the edges, the as-of bound and the receipt.

**Accuracy is a tie.** Dossier vs vector RAG: verbatim official 58.5% vs 56.5% (+2.0 pts, 95% CI [-4.0, 8.0]); robust parse 76.0% vs 73.0% (+3.0 pts, CI [-3.0, 9.0]). Both CIs include zero. Against the no-graph packer it is a tie too: +1.0 pts, CI [-1.0, 3.0], n=200. n=200, one run, our own test slice.
<!-- HEADLINE:end -->

The hosted app is a **static replay** of answers recorded by `make eval` — no backend and no
keys. `make up` runs the live version against HydraDB. The page opens with four guided stops:
a leak case, the no-graph control, the entity view, and a disclosed failure.

---

- [What Dossier is](#what-dossier-is)
- [How it works](#how-it-works)
- [Verify it yourself in 30 seconds](#verify-it-yourself-in-30-seconds)
- [Demo video](#demo-video)
- [Results](#results)
- [What's real vs simplified](#whats-real-vs-simplified)
- [Repository layout](#repository-layout)
- [Run it locally](#run-it-locally)
- [API (one call)](#api-one-call)
- [Credits and licences](#credits-and-licences)

## What Dossier is

News questions are usually comparative and time-bound: *what did The Verge report about the
Epic v. Google case, and did The Age say the same thing a month earlier?* A chat model will
answer, but you cannot see which articles it read, or whether one of them was published after
the date you asked about. Dossier turns that into a dated, checkable lookup:

- **As-of answers.** Pick a date and Dossier answers only from articles published on or before
  it. It shows `0 LEAKS` when no later-dated passage reached the model, and abstains without
  spending an LLM call when nothing survives the filter.
- **Outlet compare.** For "what did A report vs B", it splits the question at each named outlet,
  walks `Outlet -PUBLISHED-> Article` edges (each carrying the publication date) in HydraDB,
  takes the best-matching chunk of each candidate article (one chunk per article, so a second
  evidence article is never crowded out by a second chunk of the first), and shows the outlets
  side by side.
- **Entity view.** The same graph read from the other side: pick a company, person or place and
  read every article the graph attaches to it, whichever outlet published it, in date order —
  including the questions in the collection that name it. The desk starts from a question and an
  outlet; this starts from a thing. ([`site/entities.json`](site/entities.json), `make entities`.)
- **Query receipts.** Every answer exports what was walked: outlets and articles per outlet,
  the numbered passages the model saw with title, outlet, date and link, which of them the text
  cites, prompt and completion tokens, and retrieval and generation latency.

One shared code path serves the UI and the benchmark: the page, the HTTP API and `make eval` all
call `Dossier.ask()` in [`dossier/answer.py`](dossier/answer.py), so a number in the table is the
same function a user runs.

| | |
| --- | --- |
| Live replay (static, no keys) | <https://dossier-replay.vercel.app> |
| Demo video | <https://youtu.be/VzFN4pVNHsA> |
| Machine-readable results | [`results/summary.json`](results/summary.json) |
| Frozen protocol and split | [`docs/PROTOCOL.md`](docs/PROTOCOL.md) |
| Receipt verifier | `make verify` ([`dossier/verify.py`](dossier/verify.py)) |
| CI, no secrets | [`.github/workflows/eval.yml`](.github/workflows/eval.yml) |

## How it works

```
  the question,        what the store knows            what the model sees          what you get
  and your date
  ─────────────        ─────────────────────            ───────────────────          ────────────
  "What did The   ──►  outlets named in the question ──►  passages ranked           ──►  answer
   Verge and The       │                                  inside each outlet's          + receipt
   Age report by       ▼                                  own articles,
   2023-12-15?"   HydraDB: Outlet -PUBLISHED{date}-> Article   3,000-token budget      + 0 LEAKS badge
                        │                                  │
                        ▼                                  ▼
                   articles dated ≤ as-of            numbered sources [1]..[n]
```

1. **Read the question for outlets and dates.** "The Verge and The Age, by 2023-12-15."
2. **Walk the graph.** `Outlet -PUBLISHED-> Article` edges in HydraDB, keeping articles dated on
   or before the cut-off. When the question names no outlet, this step falls back to plain
   SelfGraph retrieval (slower: see latency in Results).
3. **Rank inside each outlet.** Passages are scored within their own outlet's articles, so a
   long-running outlet cannot crowd out the other side of a comparison.
4. **Answer from the filtered context.** Same prompt, same 3,000-token budget, temperature 0 for
   every system that appears in the table.
5. **Export the receipt.** Edges walked, articles per outlet, passages shown, citations, tokens
   and latency, recorded in `results/*.jsonl` and replayed by the site.

The measured gain in this build comes from steps 2 and 3 — the outlet and date filter — not from
graph traversal. The Results section says so with our own no-graph control next to it.

## Verify it yourself in 30 seconds

No clone, no key. The page's own export is the same file `make eval` writes:

```bash
# the six scored systems
curl -s https://dossier-replay.vercel.app/replay.json \
  | jq -c '.summary.systems.dossier | {n, official, official_robust, recall_pct, temporal_questions_with_leak_in_context, temporal_n}'

# one recorded answer and its receipt (the screenshot above)
curl -s https://dossier-replay.vercel.app/replay.json \
  | jq -c '.questions[138] | {q: .query, answer: .runs.dossier.output, walk: .runs.dossier.path.walk,
                            cites: [.runs.dossier.citations[] | {n, outlet, date}]}'

# the receipt verifier's committed run (all 200 answers, re-read from HydraDB)
curl -s https://raw.githubusercontent.com/unifyWeb3/dossier/main/results/verify.json \
  | jq -c '{answers, citations, answers_fully_verified, per_check_pass, n_failures}'
```

With a clone:

```bash
make check     # regenerates results/summary.json and diffs it against the committed numbers
make verify    # re-reads HydraDB and checks every cited passage against the graph
```

`make check` compares 216 stable fields (accuracy, recall, leaks, tokens, cost, pairs and CIs,
six systems) and ignores latency; `.github/workflows/eval.yml` runs the same check in CI with no
API key.

## Demo video

**https://youtu.be/VzFN4pVNHsA** — 1:41, narrated. What Dossier is, the as-of guarantee on a
recorded question, the leak and recall numbers, the control that matches us, and cost per
question. The file is rendered from `video/src/Dossier.tsx` by `make video`; `make video` copies
`results/summary.json` to `video/src/summary.json`, which the proof chart imports.

**The recording predates the final retrieval update** (one-chunk article packer + graph entity
index), so its proof chart still shows the earlier run: 72.3% recall and 57.5% verbatim accuracy.
The shipped numbers are **83.3% recall, 58.5% verbatim / 76.0% robust accuracy**, with the
no-graph `articles` control at 82.9% / 58.0% / 75.0%. The table below and the live replay carry
the current numbers.

## Results

200 questions: a stratified slice of **our own** frozen test split (MultiHop-RAG publishes no
official split; see [docs/PROTOCOL.md](docs/PROTOCOL.md)). The same LLM, prompt, context budget
and temperature for every system. *Official* is the benchmark's own lenient word-set rule.

<!-- TABLE:start -->
| System | n | Official (verbatim) % | Official (robust parse) % | Strict (robust) % | Blank | Retr. errors | Evidence recall % | ALL evidence in context % | Prompt tok/q | USD/q* | p50 s | p95 s | Temporal: cited leaks / qs with later-dated passage in context |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Vector RAG (bge-small + FAISS) | 200 | 56.5 | 73.0 | 69.5 | 0 | 0 | 60.8 | 31.8 | 2987 | 0.00061 | 0.71 | 2.65 | 0 / 13 of 45 |
| BM25 keyword search | 200 | 55.0 | 72.0 | 70.5 | 0 | 0 | 72.3 | 44.9 | 2967 | 0.00061 | 0.66 | 1.7 | 1 / 10 of 45 |
| Vector RAG + same outlet/date filter (no graph) | 200 | 58.0 | 74.0 | 73.0 | 0 | 0 | 72.3 | 43.2 | 2965 | 0.00061 | 0.74 | 2.52 | 0 / 0 of 45 |
| Same outlet/date filter + one-chunk-per-article packer (no graph) | 200 | 58.0 | 75.0 | 74.0 | 0 | 0 | 82.9 | 61.4 | 2880 | 0.00059 | 1.19 | 3.07 | 0 / 0 of 45 |
| SelfGraph retrieve (ablation: no outlet/date edges) | 60 | 56.7 | 70.0 | 70.0 | 0 | 0 | 29.2 | 5.8 | 3608 | 0.00073 | 39.18 | 64.65 | 0 / 0 of 15 |
| Dossier (HydraDB outlet/date edges + as-of) | 200 | 58.5 | 76.0 | 74.5 | 0 | 0 | 83.3 | 61.4 | 2890 | 0.00060 | 1.66 | 3.48 | 0 / 0 of 45 |

### Accuracy by question type

Robust parse % (verbatim in brackets):

| System | inference_query | comparison_query | temporal_query | null_query |
|---|---|---|---|---|
| Vector RAG (bge-small + FAISS) | 98.4 (93.8) n=64 | 56.7 (26.9) n=67 | 57.8 (35.6) n=45 | 79.2 (79.2) n=24 |
| BM25 keyword search | 93.8 (92.2) n=64 | 55.2 (28.4) n=67 | 64.4 (31.1) n=45 | 75.0 (75.0) n=24 |
| Vector RAG + same outlet/date filter (no graph) | 92.2 (92.2) n=64 | 64.2 (29.9) n=67 | 62.2 (42.2) n=45 | 75.0 (75.0) n=24 |
| Same outlet/date filter + one-chunk-per-article packer (no graph) | 95.3 (93.8) n=64 | 59.7 (20.9) n=67 | 64.4 (48.9) n=45 | 83.3 (83.3) n=24 |
| SelfGraph retrieve (ablation: no outlet/date edges) | 95.7 (91.3) n=23 | 50.0 (14.3) n=14 | 46.7 (33.3) n=15 | 75.0 (75.0) n=8 |
| Dossier (HydraDB outlet/date edges + as-of) | 96.9 (93.8) n=64 | 59.7 (20.9) n=67 | 64.4 (48.9) n=45 | 87.5 (87.5) n=24 |

### Null handling

Share of null_query answered 'Insufficient information' (higher is better) / share of answerable questions wrongly abstained (lower is better):

- Vector RAG (bge-small + FAISS): 79.2 / 13.1
- BM25 keyword search: 75.0 / 8.5
- Vector RAG + same outlet/date filter (no graph): 75.0 / 8.5
- Same outlet/date filter + one-chunk-per-article packer (no graph): 83.3 / 4.5
- SelfGraph retrieve (ablation: no outlet/date edges): 75.0 / 21.2
- Dossier (HydraDB outlet/date edges + as-of): 87.5 / 4.5

### Paired bootstrap

95% CI of the accuracy difference in points (1,000 resamples, seed 13); verbatim and robust parse:

- dossier-vector: verbatim +2.0 [-4.0, 8.0]; robust +3.0 [-3.0, 9.0]; n=200
- dossier-vector_outlet: verbatim +0.5 [-5.0, 6.5]; robust +2.0 [-3.5, 7.0]; n=200
- dossier-articles: verbatim +0.5 [-1.0, 2.5]; robust +1.0 [-1.0, 3.0]; n=200
- dossier-bm25: verbatim +3.5 [-3.0, 9.5]; robust +4.0 [-3.0, 10.5]; n=200
- dossier-graph: verbatim +15.0 [3.3, 26.7]; robust +15.0 [3.3, 26.7]; n=60
- vector_outlet-vector: verbatim +1.5 [-4.5, 7.5]; robust +1.0 [-5.0, 6.5]; n=200
- graph-vector: verbatim -13.3 [-23.3, -3.3]; robust -13.3 [-25.0, 0.0]; n=60
<!-- TABLE:end -->

\* USD = tokens × an **assumed** reference price (`PRICE_IN`/`PRICE_OUT` in
`dossier/answer.py`); the NVIDIA endpoint used here is free tier, so no money was billed.
Latency: generation is the first uncached call's; retrieval is measured each run.

### Read these before trusting the table

- **The graph is not what produces the gain here.** "Vector RAG + the same outlet/date filter (no
  graph)" matches Dossier on evidence recall, all-evidence rate and later-dated passages, with
  accuracy within noise. `Outlet -PUBLISHED-> Article` is a metadata filter; HydraDB is the store
  that serves it, and a table keyed by outlet would return the same article sets. What HydraDB
  gives this build is the dated edge store, `as_of` handling through SelfGraph's ingest path, and
  a receipts surface — not a measured accuracy or recall advantage.
- **Accuracy is a tie across systems.** Every Dossier-vs-baseline difference has a CI that
  includes zero except the SelfGraph ablation (n=60), where plain `retrieve()` is the weakest
  system and routing lifts it back. We do not claim an accuracy win.
- **Two accuracy scores.** The verbatim official rule compares whitespace tokens with punctuation
  attached, and the model writes the required `The answer to the question is "..."` phrase in only
  a few percent of answers, so `"No."` fails against gold `no`. The robust parse (leading yes/no,
  punctuation stripped) is **ours**, was **added after seeing test outputs**, and is applied
  identically to every system; both are reported side by side. Strict (robust) is the tighter read.
- **Null questions are worse than vector RAG** for Dossier: 70.8% of null questions correctly
  abstain, against 79.2% for vector RAG.
- **Latency.** p50 is about a second. The p95 tail is the questions that name no outlet, which fall
  back to plain SelfGraph retrieval (9–90 s on this graph, [FRICTION.md](docs/FRICTION.md) #4).
  Anchored edge walks take about 0.3 s. The ablation's latency is replayed from its first live call.
- **Prior art.** Filtering MultiHop-RAG by source and date is not new: Multi-Meta-RAG (Poliakov &
  Shvai, 2024, arXiv 2406.13213) does it with an LLM-extracted filter. Our "vector + same filter"
  row is the closest thing here to that work. Elenchos, an earlier HydraDB entry on this dataset,
  reports the same pattern (a metadata filter gets a vector index part of the way) with a larger
  gap using BM25 ranking inside each outlet and a stronger model; those numbers are not comparable
  with ours (different model, passage size and scorer).
- **Limits.** Corpus = the 195 evidence articles of those 200 questions, for *every* system (easier
  than the full 609). One 30B-A3B model, one run, n=200. The SelfGraph-retrieve ablation costs
  9–90 s per question here, so it ran on the **first 60 of the 200 questions** (`ABLATION_N=60`) and
  its paired comparisons use those 60 only. spaCy extraction is sparse ([FRICTION.md](docs/FRICTION.md)
  #5), so entity edges do little. As-of does not guarantee abstention: it guarantees no passage
  dated after the cut-off reaches the model, and in one recorded demo (replay question 5, cut-off
  2023-09-30) the model still named an unrelated person from older articles.
- **Skipped for time:** a hybrid (BM25 + vector) baseline, BM25 ranking inside each outlet and a
  date-narrowing step (both would be tuned on the dev split first), the full 609-article corpus,
  and `check_answerable` as a per-query gate.

### Verification status

<!-- VERIFY:start -->
**Receipt verifier, full run (`make verify`): 200/200 answers verified, 1,074 citations passed every check.** It re-reads HydraDB for the article entity, its stored outlet and date, the `PUBLISHED` edge, the as-of bound, and the cited text in the stored chunk (entity 1,074/1,074, outlet 1,074/1,074, date 1,074/1,074, edge 1,074/1,074, as_of 1,074/1,074, passage 1,074/1,074). Negative control: 240/240 deliberately tampered receipts caught (wrong outlet 60/60, shifted date 60/60, edited passage 60/60, date after as of 60/60). Runtime 43.8 s. Artifact: [`results/verify.json`](results/verify.json).
<!-- VERIFY:end -->

- **Reproduced from a clean checkout, in public.** [`.github/workflows/eval.yml`](.github/workflows/eval.yml) runs on every push: checkout → `make setup` → data and split → HydraDB 0.5.0 → `make eval` (replaying `cache/`) → `make check`. **Runs #2–#5 and #8 are green** — run #2 took 9 minutes (537 s: 257 s to ingest 195 articles, 234 s of eval), and run #8 on `b2ddf67` took 7 minutes 38 seconds — with **no API key and no secrets**, each printing all 216 stable fields identical to the committed numbers. Runs #6 and #7 went red on the `graph` ablation replay: the eval store was scoped to the `--n` slice, so a cached passage from an article outside it raised `KeyError`; `b2ddf67` scopes the store to the whole split, and its run is green. An earlier local clean-clone run took 5,248 s (87 minutes) because a second job was querying the same database throughout; that figure is contention, not the norm. The same clone found and fixed a real bug — ingest skipped every article because a progress file was committed, leaving an empty graph — which the CI runs above now cover.
- Draft issues for the HydraDB and SelfGraph maintainers are in
  [docs/UPSTREAM_ISSUES.md](docs/UPSTREAM_ISSUES.md) (not filed).

## What's real vs simplified

| Part | Real | Simplified, and why |
| --- | --- | --- |
| As-of answers | Each article is stored with its publication date and each `PUBLISHED` edge carries it; the filter drops later articles before the model sees them (0 of 45 leaks) | The filter guarantees no later passage, not a correct refusal. In one recorded as-of answer (`?q=5&asof=1`, cut-off 2023-09-30) the model still named an unrelated person from older articles |
| Outlet compare | Splits at the outlets the question names, walks their edges, takes one best-matching chunk per candidate article, and shows both sides | The side summaries come from the same LLM. One recorded card (the Steam Deck comparison, `?q=7`, question id 141) answers "yes" while a side summary opens "No, the reporting was not consistent"; that is a real inconsistency in the recorded answers, not a rendering bug |
| Receipts | Every numbered passage, edge, token count and latency is exported per answer and checked by `make verify` | The model writes an inline `[n]` in only about 15% of answers (30 of 200 for Dossier). The receipt lists everything it was shown and flags the passages the text cites |
| The graph | HydraDB 0.5.0 with SelfGraph 0.3.0, spaCy extraction at ingest, 195 articles, dated outlet edges | Corpus is the 195 evidence articles of the 200 questions, not all 609. Entity extraction is sparse (538 dropped relations) |
| Accuracy | Six systems scored with the benchmark's vendored scorer and a documented robust parse | Accuracy is a tie, and our no-graph control matches Dossier. The gain is the filter and the article packing |
| Hosted app | Public, and every answer replays an exported receipt | A static replay: no backend, because Vercel cannot run HydraDB. `make up` runs the live version; the hosted page has a four-stop judge path |
| Receipt verifier | Re-reads the store, asserts six properties, and catches every tampered receipt in the control | Run on all 200 answers, artifact committed in [`results/verify.json`](results/verify.json); slower when the database is busy |
| Benchmark | The real MultiHop-RAG dataset and its official scoring rule | Our own 200-question stratified slice of it, seed 13, and a corpus limited to each question's evidence |

## Repository layout

| Path | What is in it |
| --- | --- |
| `dossier/answer.py` | `Dossier.ask()`: the one answer path used by the UI, the API and `make eval` |
| `dossier/systems.py` | chunking, BM25, the outlet/date filter, the vector and graph arms |
| `dossier/metrics.py` | the benchmark's official scorer (vendored) and our robust parse |
| `dossier/report.py` | per-question rows → `results/summary.json`, `results/TABLE.md`, and the blocks above |
| `dossier/verify.py` | re-reads HydraDB and verifies every cited passage, with a tamper control |
| `dossier/ingest.py` | writes `Outlet -PUBLISHED-> Article` edges and article text into HydraDB |
| `dossier/server.py` | FastAPI: `POST /api/ask`, `/api/examples`, `/api/summary`, `/api/mode` |
| `results/` | per-question `.jsonl`, `summary.json`, `TABLE.md`, and `verify.json` (committed output of `make verify`) |
| `static/`, `site/` | the page served by `make up`; `site/` adds `replay.json` and deploys as-is |
| `scripts/` | fetch data, split, eval set, `check_results.py` (the numbers gate) |
| `cache/` | committed LLM answers and SelfGraph retrievals, so a clone replays without a key |
| `docs/` | protocol, architecture, GTM, friction log, upstream issue drafts |
| `video/` | the Remotion composition and `scripts/render_video.sh` |
| `.github/workflows/eval.yml` | CI: setup → data → HydraDB → eval → `make check`, no secrets |

## Run it locally

| Tool | Version | Used by |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) and Python | 3.12 | venv, every eval and API command |
| Docker | any current engine | HydraDB (`ghcr.io/hydra-db/hydradb:0.5.0`) |
| Node.js | 20+ | `make video` only; the app and eval are Python |

```bash
git clone https://github.com/unifyWeb3/dossier.git && cd dossier
cp .env.example .env      # no key needed: the cached run makes no LLM calls
make setup                # Python 3.12 venv + deps; safe to re-run
make data split evalset   # corpus, frozen split, 200-question eval set
make hydradb-up           # HydraDB 0.5.0 on 127.0.0.1; the token is generated, never printed
make eval                 # ingest + six systems + report + replay export
make check                # regenerated numbers must equal the committed ones
```

`make eval` replays `cache/` (LLM answers and SelfGraph retrievals) and replays each retrieval's
original timing; `make eval FRESH=1` ignores the cache and re-asks the model (needs
`NVIDIA_API_KEY`; not timed — it makes about 1,600 calls plus live retrievals, so expect hours).
CI runs the whole workflow, from a clean checkout with no key, in **9 minutes**; `make check` passed in it (see Verification status).

### Run the live UI

```bash
make up        # HydraDB + FastAPI on http://127.0.0.1:8000
```

It is the same `Dossier.ask()` the eval uses; answers are generated live and cached like the eval's.

### Run the tests

```bash
make test      # 10 tests: the scoring rules, the frozen slice, deterministic ids, the cache key, retrieval tie-breaks
```

### Render the video

```bash
cd video && npm install && cd ..
make video     # video/out/dossier.mp4; put a voiceover at video/public/voiceover.m4a first
```

Without a voiceover the film renders with on-screen captions and no audio.

## API (one call)

`make up` serves `POST /api/ask` on http://127.0.0.1:8000 ([`dossier/server.py`](dossier/server.py)):

```bash
curl -s http://127.0.0.1:8000/api/ask -H 'content-type: application/json' \
  -d '{"question": "What did The Verge and The Age report about the Epic v. Google case?", "as_of": "2023-12-15", "mode": "dossier"}'
```

Body: `question` (string, required), `as_of` (`YYYY-MM-DD`, optional), `mode` (default `dossier`):
`dossier` (outlet/date edges + as-of), `compare` (adds one `sides` summary per named outlet),
`vector`, `bm25`, `vector_outlet` (same outlet/date filter, no graph), `graph` (plain SelfGraph
retrieve, the ablation).

Response fields:

- `answer`, `abstained` — the extracted answer, and whether nothing passed the filter (no LLM call
  is spent when it abstains).
- `citations[n, outlet, date, title, url, snippet, cited, after_as_of]` — every numbered passage the
  model was shown; `cited` flags the ones the text references, `after_as_of` flags leaks.
- `path`, `outlets` — what was walked (outlet-routed walk and per-outlet article counts, vector or
  BM25 top-k, SelfGraph retrieve, or a retrieval error) and the outlets named in the question.
- `prompt_tokens`, `completion_tokens`, `usd` — tokens and the assumed-price cost (see the USD note).
- `retrieval_s`, `generation_s`, `total_s` — timings.
- `leaks_in_context` — passages dated after `as_of`.

`text` (raw model output), `retrieval_reason`, `retrieval_error` and `cached` come back too.
`GET /api/examples`, `GET /api/summary` and `GET /api/mode` expose the sample questions, the
committed summary and a liveness flag.

## Deploy (static replay)

`site/` is a static page plus `replay.json`, exported by `make replay`. It needs no keys and no
backend, and the page says so. Anything else — a live HydraDB, FastAPI and an embedding model —
needs a container host we did not set up.

## Credits and licences

- Code: MIT, see [LICENSE](LICENSE). Dataset: **MultiHop-RAG** (Tang & Yang, 2024; ODC-BY). The
  scoring functions in `dossier/metrics.py` are vendored from its `qa_evaluate.py` (commit 33d3ad0).
- **SelfGraph** (Apache-2.0), **HydraDB** (ELv2), BAAI/bge-small-en-v1.5, FAISS, spaCy.
- Prior work credited for lessons only, no code copied: **Elenchos**, an earlier HydraDB entry on
  the same dataset (slow ingest as the graph grows, blank answers from reasoning models,
  publisher/date edges beating extracted entities).
- Visual reference for layout and type only: roster.finance (no assets, logos or text copied).
