PY := PYTHONPATH=. .venv/bin/python
FRESH ?=
ABLATION_N ?= 60   # the SelfGraph-retrieve ablation costs 9-90 s/question here, so it runs on the first N eval questions
FLAGS := $(if $(FRESH),--fresh,)

.PHONY: verify video setup data split evalset hydradb-up hydradb-down ingest graph-index eval dev-eval report test check serve up replay entities

setup:            ## python 3.12 venv + deps (uv)
	uv venv --python 3.12 --allow-existing .venv
	uv pip install --python .venv/bin/python --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match \
	  torch sentence-transformers faiss-cpu numpy tiktoken openai pyyaml fastapi uvicorn pytest selfgraph==0.3.0 spacy \
	  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

data:             ## download MultiHop-RAG at the pinned revision, verify SHA-256
	python3 scripts/fetch_data.py
split:            ## frozen dev/test split (seed 13)
	python3 scripts/make_split.py
evalset:          ## 200-query slice of the test split (seed 13)
	$(PY) scripts/make_eval_set.py

hydradb-up:
	scripts/hydradb_up.sh
hydradb-down:
	docker rm -f hydradb

ingest:           ## idempotent, resumable: evidence articles of the 200 queries -> HydraDB via SelfGraph (level=balanced)
	$(PY) -m dossier.ingest
graph-index:      ## export Entity -> Article links from the graph (the answer path reads artifacts/graph_index.json)
	$(PY) scripts/build_graph_index.py

eval: ingest graph-index  ## ingest + all six systems on the 200 questions + results table. FRESH=1 bypasses the LLM cache
	$(PY) -m dossier.run_eval --systems vector,bm25,vector_outlet,articles,dossier $(FLAGS)
	$(PY) -m dossier.run_eval --systems graph --n $(ABLATION_N) $(FLAGS)
	$(PY) -m dossier.report
	$(PY) -m dossier.export_replay

report:
	$(PY) -m dossier.report
dev-eval:         ## same harness on the disjoint 100-question dev split (results_dev/, gitignored)
	$(PY) -m dossier.run_eval --split dev --systems vector,vector_outlet,articles,dossier $(FLAGS)
	$(PY) scripts/dev_gate.py

entities:         ## export the graph's entity -> article links for the Entities tab (site/entities.json)
	$(PY) scripts/build_entity_index.py

replay: entities
	$(PY) -m dossier.export_replay

test:
	$(PY) -m pytest -q tests

check:            ## verify the regenerated results/summary.json matches the committed numbers (stable fields, no latency)
	git show HEAD:results/summary.json > /tmp/committed_summary.json
	$(PY) scripts/check_results.py /tmp/committed_summary.json results/summary.json

serve:            ## live UI (needs HydraDB up and ingest done)
	$(PY) -m uvicorn dossier.server:app --host 127.0.0.1 --port 8000
up: hydradb-up ingest graph-index serve

video:            ## render video/out/dossier.mp4 (drop video/public/voiceover.mp3 or .m4a first for audio; otherwise captions only)
	scripts/render_video.sh

verify:           ## re-read HydraDB and verify every cited passage (entity, outlet, date, edge, as-of, passage text) + tamper control
	$(PY) -m dossier.verify
