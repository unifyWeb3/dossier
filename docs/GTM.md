# Go-to-market

**Who pays.** Due-diligence, compliance/KYC and markets-research teams, and newsroom researchers: people who must state what each outlet reported and what was knowable on a given date, and who cannot use an answer they cannot trace to a dated source.

**Why now / why they pay.** Today the substitute is an analyst searching outlet by outlet and reading, or a generic RAG chat whose answers cannot be tied to a date. In our own run (see README, generated table) vector RAG put post-cutoff reporting into the context for a share of temporal questions, because it has no notion of "known on day X"; Dossier's as-of filter removed that by construction. The product is the receipt: outlet, date, passage and a link for every claim.

**Honest weakest part.** The accuracy gain over vector RAG in our slice is small (see the CI in the README). The defensible value is traceability and as-of correctness, not a large accuracy jump, and a vector index with metadata filters could add date filtering. Willingness to pay is unvalidated: no customer interviews were done.

**Pricing sketch.** Per-seat research tier; API tier priced per 1,000 questions with our measured token cost per question (README table) as the floor. Comparable paid categories: media-monitoring platforms, financial-news terminals, and compliance adverse-media screening tools (category only, no figures claimed).
