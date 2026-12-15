| System | n | Official acc % | Strict acc % | Blank | Recall % | Prompt tok/q | USD/q* | p50 s | p95 s | Temporal leaks (cited / qs with leak in ctx) |
|---|---|---|---|---|---|---|---|---|---|---|
| Vector RAG (bge-small + FAISS) | 200 | 56.5 | 55.0 | 0 | 60.8 | 2987 | 0.00061 | 0.73 | 2.59 | 0 / 13 of 45 |
| Dossier (as-of + outlet/date routing) | 200 | 57.5 | 57.0 | 0 | 72.3 | 2996 | 0.00062 | 1.06 | 34.59 | 0 / 0 of 45 |

Official accuracy by question type (%):

| System | inference_query | comparison_query | temporal_query | null_query |
|---|---|---|---|---|
| Vector RAG (bge-small + FAISS) | 93.8 (n=64) | 26.9 (n=67) | 35.6 (n=45) | 79.2 (n=24) |
| Dossier (as-of + outlet/date routing) | 92.2 (n=64) | 29.9 (n=67) | 42.2 (n=45) | 70.8 (n=24) |

Null handling (%): share of null_query answered 'Insufficient information' (higher is better) / share of answerable questions wrongly abstained (lower is better):

- Vector RAG (bge-small + FAISS): 79.2 / 13.1
- Dossier (as-of + outlet/date routing): 70.8 / 8.5

Paired bootstrap, 95% CI of the accuracy difference in points (1,000 resamples, seed 13):

- dossier-vector:official: +1.0 pts, CI [-5.5, 7.5], n=200
- dossier-vector:strict: +2.0 pts, CI [-4.0, 8.0], n=200
