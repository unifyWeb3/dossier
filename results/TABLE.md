| System | n | Official (verbatim) % | Official (robust parse) % | Strict (robust) % | Blank | Retr. errors | Evidence recall % | ALL evidence in context % | Prompt tok/q | USD/q* | p50 s | p95 s | Temporal: cited leaks / qs with later-dated passage in context |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Vector RAG (bge-small + FAISS) | 200 | 56.5 | 73.0 | 69.5 | 0 | 0 | 60.8 | 31.8 | 2987 | 0.00061 | 0.73 | 2.59 | 0 / 13 of 45 |
| BM25 keyword search | 200 | 55.0 | 72.0 | 70.5 | 0 | 0 | 72.3 | 44.9 | 2967 | 0.00061 | 0.68 | 1.72 | 1 / 10 of 45 |
| Vector RAG + same outlet/date filter (no graph) | 200 | 58.0 | 74.0 | 73.0 | 0 | 0 | 72.3 | 43.2 | 2965 | 0.00061 | 0.73 | 2.58 | 0 / 0 of 45 |
| SelfGraph retrieve (ablation: no outlet/date edges) | 60 | 56.7 | 70.0 | 70.0 | 0 | 0 | 29.2 | 5.8 | 3608 | 0.00073 | 39.18 | 64.65 | 0 / 0 of 15 |
| Dossier (HydraDB outlet/date edges + as-of) | 200 | 57.5 | 73.5 | 72.5 | 0 | 0 | 72.3 | 43.2 | 2996 | 0.00062 | 1.17 | 31.71 | 0 / 0 of 45 |

Official accuracy by question type, robust parse % (verbatim in brackets):

| System | inference_query | comparison_query | temporal_query | null_query |
|---|---|---|---|---|
| Vector RAG (bge-small + FAISS) | 98.4 (93.8) n=64 | 56.7 (26.9) n=67 | 57.8 (35.6) n=45 | 79.2 (79.2) n=24 |
| BM25 keyword search | 93.8 (92.2) n=64 | 55.2 (28.4) n=67 | 64.4 (31.1) n=45 | 75.0 (75.0) n=24 |
| Vector RAG + same outlet/date filter (no graph) | 92.2 (92.2) n=64 | 64.2 (29.9) n=67 | 62.2 (42.2) n=45 | 75.0 (75.0) n=24 |
| SelfGraph retrieve (ablation: no outlet/date edges) | 95.7 (91.3) n=23 | 50.0 (14.3) n=14 | 46.7 (33.3) n=15 | 75.0 (75.0) n=8 |
| Dossier (HydraDB outlet/date edges + as-of) | 92.2 (92.2) n=64 | 64.2 (29.9) n=67 | 62.2 (42.2) n=45 | 70.8 (70.8) n=24 |

Null handling (%): share of null_query answered 'Insufficient information' (higher is better) / share of answerable questions wrongly abstained (lower is better):

- Vector RAG (bge-small + FAISS): 79.2 / 13.1
- BM25 keyword search: 75.0 / 8.5
- Vector RAG + same outlet/date filter (no graph): 75.0 / 8.5
- SelfGraph retrieve (ablation: no outlet/date edges): 75.0 / 21.2
- Dossier (HydraDB outlet/date edges + as-of): 70.8 / 8.5

Paired bootstrap, 95% CI of the accuracy difference in points (1,000 resamples, seed 13); verbatim and robust parse:

- dossier-vector: verbatim +1.0 [-5.5, 7.5]; robust +0.5 [-6.0, 6.5]; n=200
- dossier-vector_outlet: verbatim -0.5 [-2.5, 1.5]; robust -0.5 [-2.5, 1.5]; n=200
- dossier-bm25: verbatim +2.5 [-4.5, 9.0]; robust +1.5 [-5.5, 8.0]; n=200
- dossier-graph: verbatim +13.3 [3.3, 25.0]; robust +16.7 [3.3, 30.0]; n=60
- vector_outlet-vector: verbatim +1.5 [-4.5, 7.5]; robust +1.0 [-5.0, 6.5]; n=200
- graph-vector: verbatim -13.3 [-23.3, -3.3]; robust -13.3 [-25.0, 0.0]; n=60
