# Draft upstream issues

**Status: drafts only.** Nothing here has been filed. No issue, PR, comment or message was posted to any upstream repository. A human should review, trim, and file.

Environment for every draft: SelfGraph 0.3.0, HydraDB 0.5.0 image `ghcr.io/hydra-db/hydradb:0.5.0`, Python 3.12, Linux, 4 cores, local store dir. Graph: **195 articles** (`docs/PROTOCOL.md` corpus scope), written by `dossier/ingest.py` (`insert.facts` for `Outlet` / `Article` / `Outlet -PUBLISHED-> Article`, then `insert.text` with `source_id=url`, `event_time=published_at`), extraction tier `level="balanced"` (spaCy NER, no LLM calls).

## What is verified vs not

| Claim | Source |
| --- | --- |
| 195-article graph; ingest shape | `docs/PROTOCOL.md` (corpus scope), `dossier/ingest.py` |
| `retrieve()` latency 4.7-110.9 s, p50 37.9 s (n=60) | `results/graph.jsonl` (`retrieval_s`); `docs/FRICTION.md` #4 quotes 9-52 s |
| Anchored `neighbors()` walk ~0.3 s | `docs/FRICTION.md` #4 — not re-timed by me |
| `StoreError ... 29999 ms`, first ablation run died at 19 questions | `artifacts/eval_graph.log`; `artifacts/graph_partial_run1.jsonl` (19 rows) |
| `check_answerable` did not return in 4+ min, node at ~100% CPU | `docs/FRICTION.md` #3 — single observation, never re-run |
| 538 `extraction_partial_failure` warnings on 195 articles | `docs/FRICTION.md` #5 |
| Current warnings file: 1,777 rows (1,569 partial-failure, 195 `ner_extraction`, 13 `entity_merged`); 459 unique url+message partial-failure pairs; 1,163 rows `multiple entity types match` over 274 distinct names; 401 rows `control or surrogate characters` | `artifacts/ingest_warnings.jsonl` (append-only, so rows repeat) |
| `settings_from_env` derives `SELFGRAPH_<FIELD>` from `GraphSettings` fields; `START_LOCAL` absent from installed 0.3.0 | `selfgraph/runtime.py:139-155`; `grep -r SELFGRAPH_START_LOCAL site-packages/selfgraph` → no hits |
| `_scan_seeds` "Rank every entity as a seed ... streaming id-ordered pages" | `selfgraph/retrieval.py:535-575` |
| `check_answerable` falls back to `scan_entities` (read every entity) when the store lacks `seed_candidates` | `selfgraph/retrieval.py:2213-2221`, `selfgraph/_maintenance.py:104` |
| `HydraDBStore.seed_candidates` exists but `_seed` does not call it | `selfgraph/stores/pg_hydradb.py:482`, `selfgraph/retrieval.py:736-743` |
| Bolt query timeout surfaces as plain `StoreError`; pg store maps its own statement timeout to `TransientError("store_busy")` | `selfgraph/stores/_cypher.py:214-234`, `selfgraph/stores/pg_hydradb.py:405` |
| `ContextRecord` = `kind, id, text, labels, n` — no source or url | `selfgraph/models.py:1144-1161` |
| Passage id is the chunk id; the source version `sv` is in hand when passages are built | `selfgraph/retrieval.py:1131-1140` |
| uid 10001 / 0600 / container-cat workaround | `scripts/hydradb_up.sh`, `docs/FRICTION.md` #2 |
| Upstream conventions, existing related issues (#1598, #1632, #310, #182, #447) | GitHub issue lists, read 2026-12-15 |

**Unverified:** which docs page states `SELFGRAPH_START_LOCAL` (we only know it was documented from our own friction note); whether upstream requires mode 0600 on the token file (that is what *we* chose); whether `check_answerable`'s slowness is the same code path as `retrieve`'s seeding (plausible from the code, not measured separately); whether the `29999 ms` limit is configurable today by any env var.

---

## Draft 1 — `SELFGRAPH_START_LOCAL` ignored

**Title:** Bug: `SELFGRAPH_START_LOCAL` is ignored by SelfGraph 0.3.0 although it is documented
**Repo:** hydra-db/selfgraph · suggested labels: `area: store`, `area: cli-mcp`, `docs`, `bug`
**Versions:** SelfGraph 0.3.0, HydraDB 0.5.0 (`ghcr.io/hydra-db/hydradb:0.5.0`), Python 3.12

**What happened:** Setting `SELFGRAPH_START_LOCAL=1` starts nothing and raises nothing; the process then fails later when it tries to reach a node that was never launched. In 0.3.0 the variable is not read at all: `settings_from_env` only maps `GraphSettings` fields to `SELFGRAPH_<FIELD>` (`selfgraph/runtime.py:139-155`) and there is no `start_local` field, nor any other reference to the name in the installed package.

**Minimal reproduction:**
```bash
export SELFGRAPH_START_LOCAL=1 SELFGRAPH_STORE=hydradb SELFGRAPH_URI=bolt://127.0.0.1:7687
python -c "
from selfgraph import SelfGraph
g = SelfGraph.from_env()
print(g.store)
"
```
With nothing listening on 7687, the next read fails; no node was started.

**Expected vs actual:** Expected (per the docs) a local HydraDB node comes up and `from_env()` connects to it. Actual: the variable is ignored silently, no node starts, and the first query fails with a connection error.

**Evidence:** `grep -rn SELFGRAPH_START_LOCAL .venv/lib/python3.12/site-packages/selfgraph` → no matches on 0.3.0. Our `docs/FRICTION.md` #1 records the same day-one result. Upstream PRs hydra-db/selfgraph#1321 and #1357 (merged 2026-12-13) do reference the variable, so the documented behaviour may simply belong to a later release than 0.3.0.

**Suggested fix or workaround:** Workaround we used: run the container ourselves (`scripts/hydradb_up.sh`) and connect with `SELFGRAPH_STORE=hydradb`, `SELFGRAPH_URI=bolt://127.0.0.1:7687`, `SELFGRAPH_AUTH`. Suggested fix: either support the variable in 0.3.x, or make an unsupported-but-documented `SELFGRAPH_*` name fail loudly instead of being dropped, and note the minimum version in the docs.

---

## Draft 2 — seeding scans every entity

**Title:** Perf: `retrieve` and `check_answerable` rank seeds by paging every entity, so cost grows linearly with graph size
**Repo:** hydra-db/selfgraph · suggested labels: `area: retrieval`, `area: store`, `store: hydradb`, `perf`
**Versions:** SelfGraph 0.3.0, HydraDB 0.5.0, Python 3.12
**Related (already open, may overlap):** hydra-db/selfgraph#1598, #1632 — please cross-link or close as duplicate rather than filing twice.

**What happened:** On a 195-article graph, one plain `retrieve()` costs tens of seconds, and `check_answerable()` did not return in over four minutes. Both reach `_seed` → `_scan_seeds`, whose own docstring says it "Rank[s] every entity as a seed ... streaming id-ordered pages" (`retrieval.py:535-575`), accumulating corpus statistics over every page; `HydraDBStore` does not change that path. On a store without `seed_candidates`, `check_answerable` adds a separate full `scan_entities` pass (`retrieval.py:2213-2221`).

**Minimal reproduction:**
```python
import asyncio, time
from selfgraph import SelfGraph

async def main():
    async with SelfGraph.from_env(level="balanced") as g:
        for q in ["How did the Fed's September decision affect bank stocks?",
                  "What did OpenAI announce about its board?"]:
            t = time.time()
            r = await g.retrieve(q, numbered=True, budget_tokens=3000)
            print(round(time.time() - t, 1), r.reason, len(r.context_records), len(r.seeds))
        # the call that never returned here:
        # await asyncio.wait_for(g.check_answerable(q), timeout=240)

asyncio.run(main())
```

**Expected vs actual:** Expected a query-time cost that does not scale with total entity count (or at least a documented, tunable ceiling). Actual: full entity scan per call — 4.7-110.9 s per `retrieve()` on 195 articles, and `check_answerable` past 4 minutes.

**Evidence:** `results/graph.jsonl` n=60: min 4.7 s, p50 37.9 s, p95 71.0 s, max 110.9 s. Anchored `neighbors(outlet, direction="out", types=["PUBLISHED"], depth=1, limit=1000)` completes in ~0.3 s on the same graph (`docs/FRICTION.md` #4) — that edge walk is what our routed path uses instead. `check_answerable` on the same 195-article graph had not returned after 4+ minutes with the node at ~100% CPU (`docs/FRICTION.md` #3), so it was dropped from the pipeline.

**Suggested fix or workaround:** `HydraDBStore.seed_candidates` already exists (`stores/pg_hydradb.py:482`, a bounded per-table name lookup) but `_seed` never uses it; `check_answerable` only uses it for a branch. Ask: let the store supply the ranked seed candidates (or an index-backed name/term lookup with corpus stats) so `retrieve` does not page every entity, and expose it as the same store hook in both paths. Workaround: we bypass seeding entirely and anchor on `Outlet -PUBLISHED-> Article` edges with `neighbors()`, ranking passages in-process.

---

## Draft 3 — 29,999 ms query limit

**Title:** A plain query is killed at 29,999 ms under CPU contention and the client sees a generic `StoreError`; make the limit configurable and name the operation
**Repo:** hydra-db/hydradb · suggested labels: `bug`, `hot-path`, `needs-design`
**Versions:** SelfGraph 0.3.0 client over HydraDB 0.5.0 (`ghcr.io/hydra-db/hydradb:0.5.0`), Python 3.12, neo4j Bolt driver, 4 cores
**Related:** hydra-db/hydradb#182 (query timeout coverage), #447 (MATCH times out where WHERE does not), #366 (admission control)

**What happened:** With an unrelated CPU-heavy job (embedding, also on the same 4 cores) running, one `retrieve()` raised:
`StoreError: HydraDB query failed: {neo4j_code: Neo.ClientError.Transaction.Terminated} {message: cypher_edge_sources exceeded query timeout after 29999 ms; limit is 29999 ms} {gql_status: 50N42}`
The ceiling is per statement, not per call: our successful `retrieve()` calls took 4.7-110.9 s in total while their individual statements stayed under it, and one seeding statement crossed it once another job took the cores.

**Minimal reproduction:**
```python
import asyncio
from selfgraph import SelfGraph

async def main():
    async with SelfGraph.from_env(level="balanced") as g:
        # run an embedding job on every other core to reproduce the contention
        for q in ["What did Nvidia say about AI chip export rules?",
                  "Which bank reported the largest loss in 2023?"]:
            print(await g.retrieve(q, numbered=True, budget_tokens=3000))

asyncio.run(main())
```

**Expected vs actual:** Expected either a configurable limit (env var / driver setting) documented for self-hosted images, and a client-side typed error a caller can branch on. Actual: a fixed ~30 s server limit; we could find no setting for it in the client or in the container run flags we use (`scripts/hydradb_up.sh` sets none), and the client maps it to a plain `StoreError` (`stores/_cypher.py:214-234`) rather than the retryable `store_busy` class the Postgres-wire store uses for its own statement timeout (`stores/pg_hydradb.py:405`).

**Evidence:** `artifacts/eval_graph.log:20` and `:82` (full traceback); the first ablation run stopped at 19 of 200 questions (`artifacts/graph_partial_run1.jsonl`, 19 rows, no results after it). Anchored `neighbors()` walks on the same graph never hit the limit.

**Suggested fix or workaround:** Ask: (a) expose the limit (setting or env var) with its default in the docs; (b) include the SelfGraph *operation* and the query text hash/length, not only the internal statement name, so a caller can tell a seeding scan from an edge walk; (c) classify it as retryable/busy on the client. Our workaround: catch the exception per question, record it as `retrieval_error` with no answer, and keep the run alive (`dossier/answer.py:122-124`); the routed path avoids the unanchored query altogether.

---

## Draft 4 — multi-type name drops the relation

**Title:** Bug: spaCy-tier extraction drops a relation when one name is tagged with several entity types, and the warning does not say which types
**Repo:** hydra-db/selfgraph · suggested labels: `area: extraction`, `bug`, `P2`
**Versions:** SelfGraph 0.3.0 (`level="balanced"`), HydraDB 0.5.0, Python 3.12

**What happened:** On 195 news articles, extraction emitted 538 `extraction_partial_failure` warnings, mostly `unresolved extracted entity reference 'X': multiple entity types match`. The relation is dropped, the message names no candidate types, and nothing in the result says which type won. So the extracted relation layer is sparse and the graph's useful edges in our run are the ones we wrote ourselves (`Outlet -PUBLISHED-> Article`).

**Minimal reproduction:**
```python
import asyncio
from selfgraph import SelfGraph

TEXT = """Baltimore beat the Ravens in the divisional round. Baltimore's defence held,
and the Ravens' Gibbs return was overturned."""

async def main():
    async with SelfGraph.from_env(level="balanced") as g:
        r = await g.insert.text(TEXT, source_id="demo://one")
        print([(w.code, w.message) for w in r.warnings])

asyncio.run(main())
```

**Expected vs actual:** Expected either a deterministic tie-break (same surface form concentrates on one entity, e.g. majority type or the type already used for that name in this namespace) or a warning that lists the candidate types so a caller can disambiguate or alias them. Actual: the relation is dropped with `multiple entity types match` and no candidate list; the same name recurs across articles, so the loss repeats.

**Evidence:** `artifacts/ingest_warnings.jsonl`: 1,569 partial-failure rows (459 unique url+message pairs) against 195 articles; 1,163 rows are `multiple entity types match` over 274 distinct names — e.g. `'Baltimore'`, `'Raiders'`, `'OpenAI'` (72 rows), `'AI'` (72 rows), `'Google'` (46 rows). Our `docs/FRICTION.md` #5 records the 538 count from the ingest run itself. Adjacent loss mode in the same file: 401 rows `dropped an extracted entity: entity name cannot contain control or surrogate characters`.

**Suggested fix or workaround:** Ask for a deterministic tie-break plus a warning that includes the candidate types (and ideally the resolution it would pick). Workaround: treat the extracted relations as best-effort and write the routing edges explicitly in `insert.facts`, which is deterministic and survives re-ingest.

---

## Draft 5 — passages carry no source

**Title:** Passage records in `RetrievalResult.context_records` carry no `source_id`/url, so a caller must re-chunk the corpus to cite a passage
**Repo:** hydra-db/selfgraph · suggested labels: `area: retrieval`, `feature`, `needs-design`
**Versions:** SelfGraph 0.3.0, HydraDB 0.5.0, Python 3.12

**What happened:** A passage record's `id` is `sv:<hash>:chunk:n` and the record carries only `kind, id, text, labels, n` (`models.py:1144-1161`). The `sv` prefix is not invertible without the store, so a caller that wants to show "this passage came from article X at URL Y" cannot. We re-chunk the whole corpus with the identical `chunk_text` call and key chunks by the first 120 characters of text (`dossier/systems.py:37`, `dossier/answer.py:51`) — a fragile join that breaks on any chunking change.

**Minimal reproduction:**
```python
import asyncio
from selfgraph import SelfGraph

async def main():
    async with SelfGraph.from_env(level="balanced") as g:
        r = await g.retrieve("What did the Fed decide in September?", numbered=True, budget_tokens=3000)
        for rec in r.context_records:
            if rec.kind == "passage":
                print(rec.id, getattr(rec, "source_id", None), getattr(rec, "url", None))
                break

asyncio.run(main())
```
Observed: `sv:...:chunk:3 None None`.

**Expected vs actual:** Expected the passage record to expose the source it came from (`source_id` as passed to `insert.text`, and/or the source version id). Actual: only the opaque chunk id and the text.

**Evidence:** `models.py:1144-1161` (`ContextRecord` fields). The value is already in scope where passages are built: `_collect_passages` iterates `(sv, texts)` pairs and keys each passage on `sv_dist[sv]` before returning chunk ids (`retrieval.py:1131-1140`), and `SourceVersion` has `source_id` (`models.py:568-575`). Every citation in the graph arm of our pipeline goes through this join (`dossier/answer.py:49-53`), and the re-chunk has to match our chunker and 3,000-token budget exactly to line up.

**Suggested fix or workaround:** Carry `source_version` and `source_id` on passage `ContextRecord`s (additive, no behaviour change), or return a `{chunk_id: source_id}` map alongside. Workaround: re-chunk with the same `chunk_text` settings and match on `text[:120]`; assert the match rate in tests so a chunking change fails loudly instead of silently dropping citations.

---

## Draft 6 — auth-token file ownership

**Title:** Docs: the auth-token file must be readable by uid 10001, and a 0600 file leaves the host user unable to read it — document the recipe
**Repo:** hydra-db/hydradb · suggested labels: `docs`, `bug`
**Versions:** HydraDB 0.5.0 (`ghcr.io/hydra-db/hydradb:0.5.0`), Linux host, Docker, Python 3.12 client over Bolt
**Related:** hydra-db/hydradb#101, #310 (unreadable auth-token file surfaced as a raw error)

**What happened:** The node runs as uid 10001 and reads `GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token`. Creating the token the obvious way (`head -c 24 /dev/urandom | base64 > auth-token; chmod 600 auth-token`) leaves it owned by the host user, so the container cannot read it; and once it is chowned to 10001 with mode 0600 the *host* Python client cannot read it either. We needed a throwaway root container to `chown` and a second one to `cat` a host-readable copy — without sudo, but not something a reader would derive from the docs.

**Minimal reproduction:**
```bash
mkdir -p .hydradb && head -c 24 /dev/urandom | base64 > .hydradb/auth-token && chmod 600 .hydradb/auth-token
docker run -d --name hydradb -p 127.0.0.1:7687:7687 \
  -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -v "$PWD/.hydradb/store:/data" \
  ghcr.io/hydra-db/hydradb:0.5.0
docker logs hydradb     # node cannot read the token
python -c "open('.hydradb/auth-token').read()"   # host can, before the chown
```

**Expected vs actual:** Expected one documented recipe: file readable by uid 10001, mounted read-only, and a client-side way to pass the same secret without handing it to the host user twice. Actual: neither the ownership requirement nor the 0600-vs-host-read conflict is stated, so a reader finds it by failing. *(The exact failure text we saw was not captured — unverified; we switched to the workaround instead of debugging the message.)*

**Evidence:** `scripts/hydradb_up.sh:9-17` — token created, `chmod 600`, then `docker run --rm --user 0 --entrypoint chown ... 10001:10001` for both the token file and the store dir, then `docker run --rm --user 0 --entrypoint cat ... > auth-token.local` to produce a gitignored host-readable copy for the Python client; documented in `docs/FRICTION.md` #2. The store directory has the same uid problem and the same fix.

**Suggested fix or workaround:** Document the recipe (host generates the secret, one root container chowns the token and store dir to 10001, a second `cat` produces a 0600 host-only copy for the client, both gitignored), and state the uid and mount mode in the token-file section. Optionally accept the token from `SELFGRAPH_AUTH` only (already supported by the client) and say so, so the 0600 file is not needed on the host at all. Our workaround is exactly the script above; the token is never printed.

---

## Docs contribution idea

Cookbook page for **hydra-db/mintlify-docs**: *Date-routed news desk: `Outlet -PUBLISHED->` edges + `as_of`*. Shape it like the existing small cookbooks (one page, no extra CI steps, a fictional corpus); the two claims to demonstrate are (a) as-of retrieval that cannot leak a later article, and (b) a routed edge walk that stays fast where unanchored `retrieve()` seeds over the whole graph.

Outline (no implementation):

- **The problem** — a question about a past date must not answer from a later article; unanchored `retrieve()` over a growing graph pays a per-query seeding cost that grows with the graph.
- **Model the corpus** — one `Outlet` entity and one `Article` entity per story, with `published_at` on both the entity and the `PUBLISHED` relation; `insert.facts` writes the structure, `insert.text` writes the body with `source_id` and `event_time`.
- **Walk the routing edges** — `neighbors(outlet, direction="out", types=["PUBLISHED"], depth=1, limit=..., as_of=...)`, and what to do when the walk returns nothing.
- **Pick and rank inside the allowed set** — rank passages only among articles the walk allowed, keep one shared token budget, and order the context by date.
- **Ask as of a date** — what `as_of` means for entities, relations and source versions, and how the inclusive end-of-day cut-off is expressed.
- **Prove the no-leak property** — a check that every cited passage is dated on or before the as-of date, and a deliberate leak case that must fail the check.
- **Compare the two paths** — same 3,000-token budget, routed edge walk versus plain `retrieve()`: latency and citations side by side, with the caveat that the numbers are one run on one small graph.
- **Limits** — small corpus, no tuning, extraction from the spaCy tier only (relations are sparse), and pointers to the related issues rather than workarounds baked into the page.
