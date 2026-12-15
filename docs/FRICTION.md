# SelfGraph / HydraDB friction log

1. **`SELFGRAPH_START_LOCAL` is ignored by SelfGraph 0.3.0.** Run the HydraDB 0.5.0 container yourself (`make hydradb-up`) and connect with `SELFGRAPH_STORE=hydradb`, `SELFGRAPH_URI=bolt://127.0.0.1:7687`, `SELFGRAPH_AUTH`.
2. **Token file ownership.** The container runs as uid 10001 and the token file is mode 0600, so the host user cannot read it. Workaround: a throwaway root container does the `chown` and writes a gitignored copy for the Python client (`scripts/hydradb_up.sh`), no sudo.
3. **`check_answerable` is too slow to use per query.** On a graph of 195 articles it had not returned after 4+ minutes (HydraDB node at ~100% CPU), so we abstain on `retrieve`'s own `no_seeds_matched` / empty context instead.
4. **Plain `retrieve()` costs 9-52 s per question** on this graph (seeding scores every entity; cost grows linearly with graph size, as the docs say). Anchoring on `Outlet -PUBLISHED-> Article` edges via `neighbors()` takes ~0.3 s. This is the main reason the routed path is fast.
5. **spaCy NER drops relations.** 538 `extraction_partial_failure` warnings on 195 articles, mostly "unresolved extracted entity reference 'X': multiple entity types match" (the same name tagged as several entity types). Extracted entity relations are therefore sparse; the outlet/date edges we write ourselves carry the routing. See `artifacts/ingest_warnings.jsonl`.
6. **Ingest speed varies.** ~1 s/article alone, 8-18 s/article while another CPU-heavy job (embedding) competes for 4 cores.
7. **Passage ids carry no URL.** `sv:<hash>:chunk:n`; to map a passage back to its article we match passage text against the same chunker's output.
8. **Ingest smoke-test rows** (`smoke://x`, a made-up company) remain in the store; they match no benchmark query.
