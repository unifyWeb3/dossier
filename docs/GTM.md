# Go-to-market

**Who pays.** Due-diligence, compliance/KYC and markets-research teams, and newsroom researchers: people who must state what each outlet reported and what was knowable on a given date, and who cannot use an answer they cannot trace to a dated source.

**Why now / why they pay.** Today the substitute is an analyst searching outlet by outlet and reading, or a generic RAG chat whose answers cannot be tied to a date. In our own run (see README, generated table) vector RAG put post-cutoff reporting into the context for a share of temporal questions, because it has no notion of "known on day X"; Dossier's as-of filter removed that by construction. The product is the receipt: outlet, date, passage and a link for every claim.

**Honest weakest part.** Our own control shows that vector RAG with the same outlet and date filter performs the same as Dossier on this benchmark, and accuracy is a tie across systems (see README). The defensible value is the workflow, not the retrieval: as-of answers that never see later reporting, outlet-by-outlet comparison, and a receipt for every claim. The graph database is not what delivers the measured numbers in this build. Willingness to pay is unvalidated: no customer interviews were done.

**Pricing sketch.** Per-seat research tier; API tier priced per 1,000 questions with our measured token cost per question (README table) as the floor. Comparable paid categories: media-monitoring platforms, financial-news terminals, and compliance adverse-media screening tools (category only, no figures claimed).
