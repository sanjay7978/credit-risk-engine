# AI guide evaluation

A small, versioned evaluation for the project guide (`/guide`, `backend/ai.py`). It measures
whether retrieval finds the document sections that answer a question and, opt-in, whether the
model's answers state the right facts, cite the right documents and avoid inventing figures.

| File | What it is |
|---|---|
| `guide_eval_v1.json` | 44 questions, each with the sections that answer it (`expected_sources`) and the facts a correct answer states (`key_facts`) |
| `guide_eval.py` | Scores retrieval (free, deterministic) and, behind `--answer`, the answers |
| `thresholds.json` | The CI floors for production retrieval |
| `../tests/test_guide_eval.py` | Unit tests: eval-set integrity, the floors, answer scoring on canned responses |

## Run it

```bash
PYTHONPATH=. python evals/guide_eval.py --check                    # production retrieval, fails below the floors
PYTHONPATH=. python evals/guide_eval.py --retriever bm25 tfidf lsa # compare retrievers (needs scikit-learn)
PYTHONPATH=. python evals/guide_eval.py --out results.json         # per-question detail
```

The answer step calls the configured provider once per question. On Claude that costs money
(every question sends all ~52k tokens of documents; prompt caching helps after the first) and
it is still subject to the daily budget, which needs the database. On Gemini it uses free-tier
quota. So it only runs when asked:

```bash
ANTHROPIC_API_KEY=... PYTHONPATH=. python evals/guide_eval.py --answer --limit 10 --out answers.json
GEMINI_API_KEY=...    PYTHONPATH=. python evals/guide_eval.py --answer --out answers.json
```

## The eval set

Questions are written the way a visitor would ask them, not copied from headings: "How do you
deal with defaults being so rare?" rather than "imbalance handling". They cover overview,
data and leakage, calibration, policy, explainability, fairness, robustness, MLOps, the API,
pricing and the workbench. Six of them are the guide's suggested opening questions.

An expected source is a file plus a heading: a section matches when its path is the same and
its heading contains the given text (after the guide's own markdown and whitespace
normalisation). Key facts are verbatim substrings of at least one expected source. Both are
checked on every run: if a doc edit renames a heading or changes a figure, the run (and CI)
fails with the question that went stale, instead of silently scoring against text that is
gone. Change the questions only with a new version (`guide_eval_v2.json`), so scores stay
comparable within a version.

## Metrics

Retrieval (what CI runs):

| Metric | Meaning |
|---|---|
| `hit@k` | Share of questions where at least one expected section is in the top k (plus the README opening, which is always sent) |
| `recall@k` | Share of each question's expected sources found in the top k, averaged |
| `mrr` | Mean reciprocal rank of the first expected section |
| `context_fact_recall` | Share of key facts present in the excerpts the Gemini path actually sends (`relevant_sections`, ~14k characters). The closest retrieval-only proxy for "could the model answer from what it was given" |
| `context_has_source` | Share of questions where any expected section is in those excerpts |

Answers (`--answer`):

| Metric | Meaning |
|---|---|
| `answer_fact_recall` | Share of key facts the answer states (strict substring, so "0.731" for "0.7311" counts as a miss: a lower bound) |
| `citation_precision` | Claude only: share of citations whose document is an expected source |
| `citation_grounded` | Claude only: share of cited quotes found verbatim in the cited document |
| `cited_expected_source` | Claude only: share of answers citing at least one expected source |
| `numeric_faithfulness` | Share of figures in the answers that appear in what the model was given (the excerpts on Gemini, the whole corpus on Claude). The guide's prompt says never to invent figures; this checks it without a judge model. It does not catch unsupported claims made in words |

Gemini answers carry no citations (that path asks for plain text), so the citation scores are
empty there.

## Results (2026-12-15, corpus `89c01cf6f0708e37`)

| Retriever | hit@1 | hit@3 | hit@5 | recall@5 | recall@10 | MRR | context fact recall | context has source |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BM25, before the opening fix | 0.545 | 0.614 | 0.682 | 0.602 | 0.716 | 0.615 | 0.830 | 0.864 |
| **BM25 (production)** | **0.568** | **0.636** | **0.705** | **0.625** | **0.739** | **0.638** | **0.875** | **0.886** |
| TF-IDF cosine | 0.409 | 0.614 | 0.659 | 0.583 | 0.739 | 0.529 | 0.898 | 0.886 |
| LSA (TF-IDF + SVD, 128 dims) | 0.455 | 0.614 | 0.727 | 0.610 | 0.769 | 0.575 | 0.864 | 0.909 |

What the numbers say:

- **The eval found a bug on its first run.** The guide always sends "the README opening" with
  every question, but the README starts with a centred-logo `<div>`, so what was sent was that
  20-character fragment. "What does this project do?" got none of its facts. `opening_section()`
  now sends the README's title section; context fact recall rose from 0.830 to 0.875.
- **BM25 is the best ranker at the top.** It leads on hit@1, hit@3 and MRR, and matches or beats
  TF-IDF cosine everywhere. The corpus is technical and full of exact terms (`PSI`, `Brier`, `X-Admin-Token`),
  which suits lexical matching.
- **The misses are vocabulary gaps.** "Defaults being so rare" never says *imbalance*; "young men
  and young women" never says *gender* or *intersectional*; "matter most to the model overall"
  never says *SHAP* or *global*. LSA's better hit@5 (0.727) and recall@10 (0.769) show a dense representation
  starts to bridge these. This is the case for real embeddings.
- **Packing hides ranking differences.** At ~14k characters per question all three retrievers
  reach similar context coverage (0.86 to 0.91), because the budget fits 5 to 26 sections (16.6 on average). Ranking quality
  matters more if the budget shrinks (to fit a smaller model or cut latency).

### Embeddings and pgvector

`--retriever gemini-embed` ranks by Gemini embeddings (`--embed-model`, default
`gemini-embedding-001`). It calls the embeddings API (free tier), caches the section vectors in
`evals/.cache/` per corpus version, and has not been run for these results. Cosine similarity
over normalised vectors, as computed here in NumPy, is exactly what pgvector's `<=>` operator
orders by, so the eval measures the retrieval quality pgvector would serve. Storing the vectors in
Postgres is then a deployment step (the `vector` extension, one table keyed by corpus version, an
HNSW index), not a quality question; at 256 sections an in-memory matrix is also enough. Worth
doing if the embedding run beats BM25 on hit@5 and context fact recall, ideally as a hybrid
(BM25 + embedding, reciprocal rank fusion), which usually beats either alone on corpora like this.

## CI thresholds

`thresholds.json` holds floors for production retrieval: `hit@5 ≥ 0.65`, `recall@5 ≥ 0.58`,
`mrr ≥ 0.58`, `context_fact_recall ≥ 0.82`, `context_has_source ≥ 0.84`. Each sits about two
questions (2 × 1/44) below the measured value, so editing one doc section doesn't fail CI but a
real retrieval regression does. When retrieval improves, raise the floors in the same PR.

The `AI Guide Retrieval Eval` CI job runs `guide_eval.py --check` with only the three pinned
packages retrieval imports (no database, no provider keys) and writes the table to the job summary.
