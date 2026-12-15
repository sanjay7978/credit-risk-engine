"""Evaluate the project guide's retrieval and, opt-in, its answers.

Retrieval only (free, deterministic, what CI runs):

    PYTHONPATH=. python evals/guide_eval.py --check

Compare retrievers (BM25 is what production uses; the others need scikit-learn):

    PYTHONPATH=. python evals/guide_eval.py --retriever bm25 tfidf lsa

Answer step (calls the configured AI provider for every question: costs money on Claude and
uses free-tier quota on Gemini, so it needs an explicit flag):

    PYTHONPATH=. python evals/guide_eval.py --answer --limit 10

See evals/README.md for what each metric means and the CI thresholds.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import ai  # noqa: E402

EVAL_SET = Path(__file__).with_name("guide_eval_v1.json")
THRESHOLDS = Path(__file__).with_name("thresholds.json")
KS = (1, 3, 5, 10)

Ranking = list[dict[str, Any]]  # sections, best first


# ------------------------------------------------------------------------------------------
# Eval set
# ------------------------------------------------------------------------------------------

def load_eval_set(path: Path = EVAL_SET) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def norm(text: str) -> str:
    """The guide's own normalisation: markdown marks and whitespace removed, lower case."""
    return ai._normalise(text)


def matches(section: dict[str, Any], source: dict[str, str]) -> bool:
    """A section answers an expected source when the file is the same and its heading contains the given heading."""
    if section["path"] != source["path"]:
        return False
    heading = source.get("heading")
    return heading is None or norm(heading) in norm(section["heading"])


def integrity_problems(eval_set: dict[str, Any]) -> list[str]:
    """Expected sources that match no section and key facts found in none of them (docs drifted)."""
    sections = ai.guide_sections()
    problems, ids = [], set()
    for item in eval_set["items"]:
        if item["id"] in ids:
            problems.append(f"{item['id']}: duplicate id")
        ids.add(item["id"])
        matched = []
        for source in item["expected_sources"]:
            hits = [s for s in sections if matches(s, source)]
            if not hits:
                problems.append(f"{item['id']}: no section matches {source}")
            matched += hits
        for fact in item["key_facts"]:
            if not any(norm(fact) in norm(s["text"]) for s in matched):
                problems.append(f"{item['id']}: key fact {fact!r} is in none of its expected sources")
    return problems


# ------------------------------------------------------------------------------------------
# Retrievers: each returns the corpus sections (except the always-sent README opening), best first
# ------------------------------------------------------------------------------------------

def bm25() -> Callable[[str], Ranking]:
    """Production retrieval (backend/ai.py rank_sections)."""
    return lambda q: [sec for score, sec in ai.rank_sections(q) if score > 0]


def _dense(vectors, embed_query) -> Callable[[str], Ranking]:
    import numpy as np

    sections = _ranked_sections()
    matrix = np.asarray(vectors, dtype=float)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-12

    def rank(q: str) -> Ranking:
        v = np.asarray(embed_query(q), dtype=float).ravel()
        v /= np.linalg.norm(v) + 1e-12
        sims = matrix @ v  # cosine similarity: what pgvector's <=> operator orders by
        return [sections[i] for i in np.argsort(-sims, kind="stable") if sims[i] > 0]

    return rank


def _ranked_sections() -> list[dict[str, Any]]:
    """Every section a retriever ranks: all but the README opening, which is always sent."""
    opening = ai.opening_section()
    return [s for s in ai.guide_sections() if s is not opening]


def _section_texts() -> list[str]:
    return [f"{s['title']} {s['heading']} {s['text']}" for s in _ranked_sections()]


def tfidf() -> Callable[[str], Ranking]:
    """Sparse TF-IDF cosine (scikit-learn): a second lexical baseline."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    vec = TfidfVectorizer(sublinear_tf=True, stop_words=sorted(w for w in ai.STOPWORDS if "'" not in w), token_pattern=r"[a-z0-9]{2,}")
    docs = vec.fit_transform(_section_texts())
    return _dense(docs.toarray(), lambda q: vec.transform([q]).toarray())


def lsa(dims: int = 128) -> Callable[[str], Ranking]:
    """Dense vectors from TF-IDF + truncated SVD: a local, dependency-free stand-in for embeddings."""
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import make_pipeline

    pipe = make_pipeline(
        TfidfVectorizer(sublinear_tf=True, stop_words=sorted(w for w in ai.STOPWORDS if "'" not in w), token_pattern=r"[a-z0-9]{2,}"),
        TruncatedSVD(n_components=dims, random_state=42),
    )
    vectors = pipe.fit_transform(_section_texts())
    return _dense(vectors, lambda q: pipe.transform([q]))


def gemini_embed(model: str) -> Callable[[str], Ranking]:
    """Gemini embeddings (provider calls; cached per corpus version under evals/.cache/)."""
    from google.genai import types

    client = ai._gemini_client()
    cache = ROOT / "evals" / ".cache" / f"embed-{model}-{ai.corpus_version()}.json"
    if cache.is_file():
        vectors = json.loads(cache.read_text())
    else:
        vectors, texts = [], _section_texts()
        for i in range(0, len(texts), 50):
            resp = client.models.embed_content(
                model=model, contents=texts[i:i + 50], config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT")
            )
            vectors += [e.values for e in resp.embeddings]
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(vectors))

    def embed_query(q: str):
        resp = client.models.embed_content(model=model, contents=[q], config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"))
        return resp.embeddings[0].values

    return _dense(vectors, embed_query)


def pack(ranking: Ranking, budget: int = ai.EXCERPT_BUDGET) -> Ranking:
    """What would be sent to the model: the README opening, then ranked sections that fit the budget."""
    first = ai.opening_section()
    chosen, used = [first], len(first["text"])
    for sec in ranking:
        if used + len(sec["text"]) <= budget:
            chosen.append(sec)
            used += len(sec["text"])
    return sorted(chosen, key=lambda s: s["order"])


# ------------------------------------------------------------------------------------------
# Retrieval metrics
# ------------------------------------------------------------------------------------------

def score_retrieval(eval_set: dict[str, Any], rank: Callable[[str], Ranking], *, production: bool = False) -> dict[str, Any]:
    """recall@k / hit@k / MRR on the ranking (plus the README opening), and key-fact recall on the packed context."""
    opening = ai.opening_section()  # always sent, so it counts as retrieved at every k
    rows = []
    for item in eval_set["items"]:
        sources = item["expected_sources"]
        ranking = rank(item["question"])
        if any(matches(opening, s) for s in sources):
            first = 1
        else:
            first = next((i + 1 for i, sec in enumerate(ranking) if any(matches(sec, s) for s in sources)), None)
        row: dict[str, Any] = {"id": item["id"], "first_relevant_rank": first}
        for k in KS:
            top = [opening, *ranking[:k]]
            found = [s for s in sources if any(matches(sec, s) for sec in top)]
            row[f"recall@{k}"] = len(found) / len(sources)
            row[f"hit@{k}"] = float(bool(found))
        context = ai.relevant_sections(item["question"]) if production else pack(ranking)
        text = norm(" ".join(sec["text"] for sec in context))
        facts = item["key_facts"]
        row["context_fact_recall"] = sum(norm(f) in text for f in facts) / len(facts)
        row["context_has_source"] = float(any(matches(sec, s) for sec in context for s in sources))
        row["context_chars"] = sum(len(sec["text"]) for sec in context)
        rows.append(row)
    n = len(rows)
    summary = {
        **{f"recall@{k}": sum(r[f"recall@{k}"] for r in rows) / n for k in KS},
        **{f"hit@{k}": sum(r[f"hit@{k}"] for r in rows) / n for k in KS},
        "mrr": sum(1 / r["first_relevant_rank"] for r in rows if r["first_relevant_rank"]) / n,
        "context_fact_recall": sum(r["context_fact_recall"] for r in rows) / n,
        "context_has_source": sum(r["context_has_source"] for r in rows) / n,
        "mean_context_chars": round(sum(r["context_chars"] for r in rows) / n),
    }
    return {"summary": summary, "per_question": rows}


# ------------------------------------------------------------------------------------------
# Answer step (opt-in: provider calls)
# ------------------------------------------------------------------------------------------

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?%?")


def _numbers(text: str) -> set[str]:
    """Figures stated in a text, without thousands separators, trailing % or a trailing full stop."""
    return {n.replace(",", "").rstrip("%").rstrip(".") for n in NUMBER.findall(text) if len(n.strip(".,%")) > 1 or "." in n}


def score_answer(item: dict[str, Any], result: dict[str, Any], context_text: str) -> dict[str, Any]:
    """Key-fact recall, citation accuracy (Claude) and a numeric faithfulness check.

    Faithfulness here is narrow on purpose: every figure in the answer must appear in what the model
    was given (the guide's system prompt says never to invent figures). It is deterministic and needs
    no judge model; it doesn't catch unsupported claims made in words.
    """
    answer = norm(result["answer"])
    facts = item["key_facts"]
    expected_paths = {s["path"] for s in item["expected_sources"]}
    docs = {rel: norm(text) for rel, _, text in ai.guide_documents()}

    cites = [c for p in result.get("parts", []) for c in p.get("citations", [])]
    on_target = [c for c in cites if c.get("path") in expected_paths]
    grounded = [c for c in cites if c.get("path") in docs and norm(c.get("quote", "")) in docs[c["path"]]]

    stated = _numbers(result["answer"])
    supported_pool = _numbers(context_text)
    unsupported = sorted(stated - supported_pool)
    return {
        "id": item["id"],
        "answer_fact_recall": sum(norm(f) in answer for f in facts) / len(facts),
        "citations": len(cites),
        "citation_precision": len(on_target) / len(cites) if cites else None,
        "citation_grounded": len(grounded) / len(cites) if cites else None,
        "cited_expected_source": float(bool(on_target)) if cites else None,
        "numbers_stated": len(stated),
        "unsupported_numbers": unsupported,
        "numeric_faithfulness": 1 - len(unsupported) / len(stated) if stated else 1.0,
        "answer": result["answer"],
        "model": result.get("model"),
    }


def run_answers(eval_set: dict[str, Any], limit: int | None) -> dict[str, Any]:
    if not ai.ai_enabled():
        raise SystemExit(f"--answer needs {ai.KEY_ENV[ai.ai_provider()]} set (provider: {ai.ai_provider()}).")
    provider = ai.ai_provider()
    items = eval_set["items"][:limit] if limit else eval_set["items"]
    corpus = " ".join(text for _, _, text in ai.guide_documents())
    rows = []
    for item in items:
        history = [{"role": "user", "content": item["question"]}]
        if provider == "gemini":
            result = ai._gemini_guide(history)
            context = " ".join(sec["text"] for sec in ai.relevant_sections(item["question"]))
        else:
            result = ai._claude_guide(history)  # every document is sent, so the whole corpus is the context
            context = corpus
        rows.append(score_answer(item, result, context))
        print(f"  {item['id']} facts={rows[-1]['answer_fact_recall']:.2f} unsupported={rows[-1]['unsupported_numbers']}", file=sys.stderr)
        if provider == "gemini":
            time.sleep(1)  # stay under the free tier's per-minute limit

    def mean(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return sum(vals) / len(vals) if vals else None

    stated = sum(r["numbers_stated"] for r in rows)
    unsupported = sum(len(r["unsupported_numbers"]) for r in rows)
    summary = {
        "provider": provider,
        "questions": len(rows),
        "answer_fact_recall": mean("answer_fact_recall"),
        "citation_precision": mean("citation_precision"),
        "citation_grounded": mean("citation_grounded"),
        "cited_expected_source": mean("cited_expected_source"),
        "numeric_faithfulness": 1 - unsupported / stated if stated else 1.0,
    }
    return {"summary": summary, "per_question": rows}


# ------------------------------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------------------------------

def check(summary: dict[str, Any], thresholds: dict[str, float]) -> list[str]:
    return [f"{k} = {summary[k]:.3f} < {v:.3f}" for k, v in thresholds.items() if summary[k] < v]


def _table(results: dict[str, dict[str, Any]]) -> str:
    keys = ["hit@1", "hit@3", "hit@5", "recall@5", "recall@10", "mrr", "context_fact_recall", "context_has_source"]
    lines = ["| Retriever | " + " | ".join(keys) + " |", "|---|" + "---:|" * len(keys)]
    for name, res in results.items():
        lines.append(f"| {name} | " + " | ".join(f"{res['summary'][k]:.3f}" for k in keys) + " |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--retriever", nargs="+", default=["bm25"], choices=["bm25", "tfidf", "lsa", "gemini-embed"])
    p.add_argument("--embed-model", default="gemini-embedding-001")
    p.add_argument("--check", action="store_true", help="exit 1 if BM25 retrieval is below evals/thresholds.json")
    p.add_argument("--answer", action="store_true", help="also run the answer step (provider calls; costs money on Claude)")
    p.add_argument("--limit", type=int, help="answer only the first N questions")
    p.add_argument("--out", type=Path, help="write the full results (per question) as JSON")
    args = p.parse_args(argv)

    eval_set = load_eval_set()
    problems = integrity_problems(eval_set)
    if problems:
        print("Eval set no longer matches the documents:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    if "gemini-embed" in args.retriever and not os.getenv("GEMINI_API_KEY"):
        raise SystemExit("gemini-embed needs GEMINI_API_KEY (it calls the embeddings API).")

    builders = {"bm25": bm25, "tfidf": tfidf, "lsa": lsa, "gemini-embed": lambda: gemini_embed(args.embed_model)}
    results = {name: score_retrieval(eval_set, builders[name](), production=name == "bm25") for name in args.retriever}
    print(f"{eval_set['version']}: {len(eval_set['items'])} questions, corpus {ai.corpus_version()}, "
          f"{len(ai.guide_sections())} sections\n")
    print(_table(results))

    out: dict[str, Any] = {"eval_set": eval_set["version"], "corpus_version": ai.corpus_version(), "retrieval": results}
    if args.answer:
        out["answers"] = run_answers(eval_set, args.limit)
        print("\nAnswer step:\n" + json.dumps(out["answers"]["summary"], indent=2))
    if args.out:
        args.out.write_text(json.dumps(out, indent=1, default=str))

    if args.check:
        if "bm25" not in results:
            results["bm25"] = score_retrieval(eval_set, bm25(), production=True)
        failures = check(results["bm25"]["summary"], json.loads(THRESHOLDS.read_text())["bm25"])
        if failures:
            print("\nRetrieval below threshold (evals/thresholds.json):\n  " + "\n  ".join(failures), file=sys.stderr)
            return 1
        print("\nRetrieval thresholds met.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
