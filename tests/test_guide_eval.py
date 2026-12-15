"""The AI guide's evaluation harness (evals/): eval-set integrity, retrieval floors, answer scoring.

No provider calls: the answer step is scored here on canned responses.
"""

import json

import pytest

from backend import ai
from evals import guide_eval as ge


@pytest.fixture(scope="module")
def eval_set():
    return ge.load_eval_set()


def test_eval_set_is_versioned_and_sized(eval_set):
    assert eval_set["version"] == "guide_eval_v1"
    assert 30 <= len(eval_set["items"]) <= 50
    for item in eval_set["items"]:
        assert item["question"].strip() and item["expected_sources"] and item["key_facts"]


def test_eval_set_still_matches_the_documents(eval_set):
    """A renamed heading or an edited figure in the docs must update the eval set, not silently drop a question."""
    assert ge.integrity_problems(eval_set) == []


def test_production_retrieval_meets_the_ci_floors(eval_set):
    summary = ge.score_retrieval(eval_set, ge.bm25(), production=True)["summary"]
    floors = json.loads(ge.THRESHOLDS.read_text())["bm25"]
    assert ge.check(summary, floors) == []


def test_the_readme_title_section_is_always_sent():
    opening = ai.opening_section()
    assert opening["path"] == "README.md" and opening["text"].startswith("# Explainable Credit Risk Decision Engine")
    for question in ["What does this project do?", "xyzzy", ""]:
        assert ai.relevant_sections(question)[0] is opening
    assert all(sec is not opening for _, sec in ai.rank_sections("credit risk decision engine"))


def test_an_unmatched_heading_is_reported():
    broken = {"items": [{"id": "x1", "question": "q", "expected_sources": [{"path": "README.md", "heading": "No such heading"}],
                         "key_facts": ["anything"]}]}
    problems = ge.integrity_problems(broken)
    assert any("no section matches" in p for p in problems) and any("key fact" in p for p in problems)


def test_answer_scoring_counts_facts_citations_and_invented_figures():
    item = {"id": "t1", "key_facts": ["0.7311", "15 credit-history summaries"],
            "expected_sources": [{"path": "reports/challenger/REPORT.md"}]}
    report = next(text for rel, _, text in ai.guide_documents() if rel == "reports/challenger/REPORT.md")
    quote = "46,127 untouched held-out applications"
    assert quote in report
    result = {
        "answer": "The challenger reaches a ROC-AUC of 0.7311 on 46,127 applications, and 0.9999 nowhere.",
        "parts": [{"text": "...", "citations": [
            {"document": "Challenger model report", "path": "reports/challenger/REPORT.md", "quote": quote},
            {"document": "Model card", "path": "docs/model_card.md", "quote": "words that are not in the model card"},
        ]}],
    }
    row = ge.score_answer(item, result, context_text=report)
    assert row["answer_fact_recall"] == 0.5
    assert row["citation_precision"] == 0.5, "one of two citations is from an expected source"
    assert row["citation_grounded"] == 0.5, "one quote is verbatim in its document"
    assert row["unsupported_numbers"] == ["0.9999"]
    assert row["numeric_faithfulness"] == pytest.approx(2 / 3)


def test_answers_without_citations_leave_citation_scores_empty():
    item = {"id": "t2", "key_facts": ["GET /health"], "expected_sources": [{"path": "docs/api.md"}]}
    row = ge.score_answer(item, {"answer": "Call GET /health; it returns ok."}, context_text="")
    assert row["citation_precision"] is None and row["numeric_faithfulness"] == 1.0 and row["answer_fact_recall"] == 1.0


def test_the_answer_step_needs_a_key(monkeypatch, eval_set):
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        ge.run_answers(eval_set, limit=1)


def test_the_cli_check_passes(capsys):
    assert ge.main(["--check"]) == 0
    assert "Retrieval thresholds met." in capsys.readouterr().out
