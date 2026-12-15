# Architecture

```
                  ┌────────────── Dossier.ask(question, as_of, mode)  (dossier/answer.py) ──────────────┐
 FastAPI UI ─────▶│                                                                                      │◀──── make eval
 (static page)    │  mode=dossier: named outlets ─▶ HydraDB: Outlet -PUBLISHED{published_at}-> Article    │      (dossier/run_eval.py)
                  │                 keep Article.published_at <= as_of                                     │
                  │                 rank passages inside each outlet (bge-small), order by date           │
                  │                 no articles / no context ─▶ abstain, no LLM call                       │
                  │  mode=graph:   SelfGraph retrieve(query, numbered, as_of)   (ablation)                 │
                  │  mode=vector:  bge-small + FAISS top-k                       (baseline)                │
                  │  ─▶ shared prompt, one LLM, temperature 0 ─▶ answer + receipt                          │
                  └────────────────────────────────────────────────────────────────────────────────────────┘
 Ingest (dossier/ingest.py): per article insert.facts(Outlet, Article, PUBLISHED edge + date) and
 insert.text(title+body, source_id=url, event_time=published_at) via SelfGraph level="balanced" (spaCy, no LLM).
```
Receipt = outlets, edges walked and article counts, ranked passages with `[n]` -> outlet/date/title/url, tokens, retrieval and generation time.
The static replay (`site/`) is exported from `results/*.jsonl` and a few demo questions run through the same code (`dossier/export_replay.py`).
