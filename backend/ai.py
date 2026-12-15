"""AI features: the project guide and plain-language decision letters (Claude or Gemini).

Neither feature sees or changes a PD or a decision. The guide answers from the project's own
documents, with citations. The letter writer only words a letter around facts the server
already recorded (the stated principal reasons and any issued counteroffer); the server
inserts the official reason statements and every number itself, and falls back to a
template letter whenever the AI is unavailable or its draft fails validation.

Configuration (environment):
    AI_PROVIDER              "anthropic" (Claude) or "gemini"; when unset, whichever key is set,
                             Claude first
    ANTHROPIC_API_KEY        enables the features on Claude (default model claude-opus-5-5)
    GEMINI_API_KEY           enables them on Gemini (default model gemini-3.8-flash; the free
                             tier costs nothing, and Google may use free-tier inputs to improve
                             its products)
                             Without a key for the chosen provider the guide is off and letters
                             use the template.
    ENABLE_AI=0              turns them off even with a key
    AI_MODEL                 overrides the provider's default model; for Gemini a comma-separated
                             list is a fallback chain (default: several free-tier models, because
                             each has a small daily request quota of its own)
    AI_DAILY_BUDGET_USD      estimated spend cap per UTC day, default 2.00 (Gemini free tier: 0)
    AI_GUIDE_RATE / AI_LETTER_RATE   per-client limits as "<count>/<seconds>",
                             defaults 12/600 and 6/3600

The per-client limits are kept in process memory and reset when the API restarts. The daily
budget is stored in Postgres (ai_daily_spend); if the database cannot be read, AI calls are
refused (fail closed).
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
from backend import formfill

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_MODELS = {"anthropic": DEFAULT_MODEL, "gemini": "gemini-3.8-flash"}
# Free-tier Gemini models, fastest good one first (about 3 s per guide answer). Each has its own daily
# request quota (gemini-3.8-flash allows only 20 a day), so a request moves down the chain when a
# model is out of quota or overloaded.
GEMINI_CHAIN = ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-2.5-flash", "gemini-3.1-flash-lite"]
KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
GUIDE_PROMPT_VERSION = "guide_v2"
LETTER_PROMPT_VERSION = "letter_v1"

# Estimated USD per million tokens, for the daily budget only (input, output, cache write, cache read).
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
}
FREE = (0.0, 0.0, 0.0, 0.0)  # Gemini models are assumed to run on the free tier


def _prices(model: str) -> tuple[float, float, float, float]:
    if model in PRICES:
        return PRICES[model]
    return FREE if model.startswith("gemini") else PRICES[DEFAULT_MODEL]


class AIUnavailable(Exception):
    """The AI features are off (no key, or ENABLE_AI=0)."""


class AILimitReached(Exception):
    """A per-client rate limit or the daily budget was reached."""


class AIRefused(Exception):
    """The model declined the request."""


def ai_provider() -> str:
    explicit = os.getenv("AI_PROVIDER", "").strip().lower()
    if explicit in KEY_ENV:
        return explicit
    for provider in ("anthropic", "gemini"):
        if os.getenv(KEY_ENV[provider], "").strip():
            return provider
    return "anthropic"


def ai_model() -> str:
    if ai_provider() == "gemini":
        return gemini_models()[0]
    default = DEFAULT_MODELS[ai_provider()]
    return os.getenv("AI_MODEL", default).strip() or default


def gemini_models() -> list[str]:
    configured = [m.strip() for m in os.getenv("AI_MODEL", "").split(",") if m.strip()]
    return configured or list(GEMINI_CHAIN)


def ai_enabled() -> bool:
    if os.getenv("ENABLE_AI", "1").strip().lower() in {"0", "false", "no", "off"}:
        return False
    return bool(os.getenv(KEY_ENV[ai_provider()], "").strip())


@lru_cache(maxsize=1)
def _client():
    import anthropic

    return anthropic.Anthropic(max_retries=2, timeout=90.0)


@lru_cache(maxsize=1)
def _gemini_client():
    from google import genai
    from google.genai import types

    # No SDK retries: every retry spends a request of the small free quota. An overloaded or
    # exhausted model is skipped for the next one in the chain instead (_gemini_json).
    return genai.Client(
        api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1), timeout=45_000),
    )


def ai_status() -> dict[str, Any]:
    return {
        "enabled": ai_enabled(),
        "provider": ai_provider(),
        "model": ai_model(),
        "models": gemini_models() if ai_provider() == "gemini" else [ai_model()],
        "resting_models": COOLDOWN.snapshot() if ai_provider() == "gemini" else {},
        "budget": BUDGET.snapshot(),
        "guide_prompt_version": GUIDE_PROMPT_VERSION,
        "letter_prompt_version": LETTER_PROMPT_VERSION,
        "fill_prompt_version": formfill.FILL_PROMPT_VERSION,
    }


# ---------------------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------------------


def _rate(env: str, default: str) -> tuple[int, float]:
    raw = os.getenv(env, default)
    try:
        count, seconds = raw.split("/")
        return max(1, int(count)), max(1.0, float(seconds))
    except ValueError:
        count, seconds = default.split("/")
        return int(count), float(seconds)


class RateLimiter:
    """Sliding-window limit per client key."""

    def __init__(self, env: str, default: str):
        self.env, self.default = env, default
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        limit, window = _rate(self.env, self.default)
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                wait = int(window - (now - hits[0])) + 1
                raise AILimitReached(f"Too many requests. Try again in about {wait} seconds.")
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class DailyBudget:
    """Estimated spend per UTC day, kept in Postgres (ai_daily_spend) so it survives restarts.

    Requests are refused once the cap is reached, and also when the database cannot be read
    (fail closed: no spending without a record).
    """

    @staticmethod
    def cap() -> float:
        try:
            return max(0.0, float(os.getenv("AI_DAILY_BUDGET_USD", "2.00")))
        except ValueError:
            return 2.00

    @staticmethod
    def _today():
        return datetime.now(timezone.utc).date()

    def _spent(self) -> float:
        from sqlalchemy import select

        from backend.database import SessionLocal
        from backend.models import AIDailySpend

        with SessionLocal() as db:
            return float(db.scalar(select(AIDailySpend.spent_usd).where(AIDailySpend.day == self._today())) or 0.0)

    def check(self) -> None:
        try:
            spent = self._spent()
        except Exception:
            logger.exception("AI budget could not be read; refusing the AI call")
            raise AILimitReached("The AI budget could not be checked right now, so the AI is paused. Try again shortly.") from None
        if spent >= self.cap():
            raise AILimitReached("Today's AI budget for this demo is used up. It resets at midnight UTC.")

    def add(self, model: str, usage: dict[str, int]) -> float:
        p_in, p_out, p_write, p_read = _prices(model)
        cost = (
            usage.get("input_tokens", 0) * p_in
            + usage.get("output_tokens", 0) * p_out
            + usage.get("cache_creation_input_tokens", 0) * p_write
            + usage.get("cache_read_input_tokens", 0) * p_read
        ) / 1_000_000
        if cost <= 0:
            return cost
        from sqlalchemy.dialects.postgresql import insert

        from backend.database import SessionLocal
        from backend.models import AIDailySpend

        now = datetime.now(timezone.utc)
        stmt = insert(AIDailySpend).values(day=self._today(), spent_usd=cost, updated_at=now)
        stmt = stmt.on_conflict_do_update(
            index_elements=[AIDailySpend.day],
            set_={"spent_usd": AIDailySpend.spent_usd + stmt.excluded.spent_usd, "updated_at": now},
        )
        try:
            with SessionLocal() as db:
                db.execute(stmt)
                db.commit()
        except Exception:  # the call already happened; the next check() fails closed while the database is down
            logger.exception("AI spend of $%.4f could not be recorded", cost)
        return cost

    def snapshot(self) -> dict[str, Any]:
        try:
            spent: float | None = round(self._spent(), 4)
        except Exception:
            spent = None  # unknown; AI calls are refused until the database answers
        return {"day": self._today().isoformat(), "spent_usd": spent, "cap_usd": self.cap()}

    def reset(self) -> None:
        """Forget all recorded spend (tests)."""
        from sqlalchemy import delete

        from backend.database import SessionLocal
        from backend.models import AIDailySpend

        with SessionLocal() as db:
            db.execute(delete(AIDailySpend))
            db.commit()


class ModelCooldown:
    """Gemini models skipped until a time: out of daily quota, or briefly overloaded."""

    def __init__(self) -> None:
        self._until: dict[str, float] = {}
        self._lock = threading.Lock()

    def rest(self, model: str, seconds: float) -> None:
        with self._lock:
            self._until[model] = time.monotonic() + max(1.0, seconds)

    def available(self, models: list[str]) -> list[str]:
        now = time.monotonic()
        with self._lock:
            return [m for m in models if self._until.get(m, 0) <= now]

    def snapshot(self) -> dict[str, int]:
        now = time.monotonic()
        with self._lock:
            return {m: int(t - now) for m, t in self._until.items() if t > now}

    def reset(self) -> None:
        with self._lock:
            self._until.clear()


COOLDOWN = ModelCooldown()
GUIDE_LIMIT = RateLimiter("AI_GUIDE_RATE", "12/600")
LETTER_LIMIT = RateLimiter("AI_LETTER_RATE", "6/3600")
FILL_LIMIT = RateLimiter("AI_FILL_RATE", "10/600")
BUDGET = DailyBudget()


def _call(**params: Any):
    """One Messages API call with refusal fallbacks; records the spend against the budget."""
    BUDGET.check()
    model = ai_model()
    response = _client().beta.messages.create(
        model=model,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        max_tokens=16000,
        **params,
    )
    BUDGET.add(getattr(response, "model", model) or model, _usage(response))
    if response.stop_reason == "refusal":
        raise AIRefused("The model declined this request.")
    return response


def _usage(response) -> dict[str, int]:
    u = response.usage
    return {k: int(getattr(u, k, 0) or 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}


def _gemini_usage(response) -> dict[str, int]:
    u = getattr(response, "usage_metadata", None)
    get = lambda k: int(getattr(u, k, 0) or 0) if u is not None else 0  # noqa: E731
    cached = get("cached_content_token_count")
    return {
        "input_tokens": max(0, get("prompt_token_count") - cached),
        "output_tokens": get("candidates_token_count") + get("thoughts_token_count"),
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": cached,
    }


def _retry_seconds(exc) -> float:
    """The retryDelay Google attaches to a quota error ("23265s"), else an hour."""
    body = getattr(exc, "details", None) or {}
    for item in (body.get("error") or {}).get("details") or []:
        delay = str(item.get("retryDelay") or "")
        if delay.endswith("s"):
            try:
                return float(delay[:-1])
            except ValueError:
                pass
    return 3600.0


def _thinking(types, model: str, level: str):
    # Gemini 2.5 models take a thinking budget in tokens; later models take a thinking level.
    if model.startswith("gemini-2.5"):
        return types.ThinkingConfig(thinking_budget={"LOW": 512, "MEDIUM": 2048}.get(level, 1024))
    return types.ThinkingConfig(thinking_level=getattr(types.ThinkingLevel, level))


def _gemini_generate(system: str, contents: list[dict[str, Any]], *, schema: dict[str, Any] | None = None, thinking: str = "LOW") -> tuple[str, str, dict[str, int]]:
    """A Gemini call; returns (text, model, usage). With `schema`, the text is JSON matching it.

    Tries the models in the chain in order, skipping any that are resting. A model that is out
    of quota (429) rests until its quota resets; one that is overloaded (5xx) rests a minute.
    `thinking` is LOW for guide answers and MEDIUM for letters.
    """
    from google.genai import errors, types

    BUDGET.check()
    candidates = COOLDOWN.available(gemini_models())
    if not candidates:
        raise AILimitReached("The free AI quota for this demo is used up for now. Try again later.")
    busy = False
    for model in candidates:
        try:
            response = _gemini_client().models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    **({"response_mime_type": "application/json", "response_json_schema": schema} if schema else {}),
                    thinking_config=_thinking(types, model, thinking),
                    max_output_tokens=16000,
                ),
            )
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code == 429:
                COOLDOWN.rest(model, _retry_seconds(exc))
                logger.info("Gemini %s is out of free quota; trying the next model", model)
                continue
            if code in (500, 502, 503, 504):
                COOLDOWN.rest(model, 60)
                busy = True
                logger.info("Gemini %s is overloaded (%s); trying the next model", model, code)
                continue
            raise
        usage = _gemini_usage(response)
        BUDGET.add(model, usage)
        feedback = getattr(response, "prompt_feedback", None)
        if feedback is not None and getattr(feedback, "block_reason", None):
            raise AIRefused("The model declined this request.")
        text = response.text
        if not text:
            raise AIRefused("The model returned no answer.")
        return text, getattr(response, "model_version", None) or model, usage
    if busy:
        raise AILimitReached("The AI models are busy right now. Try again in a minute.")
    raise AILimitReached("The free AI quota for this demo is used up for now. Try again later.")


# ---------------------------------------------------------------------------------------
# 1. Project guide
# ---------------------------------------------------------------------------------------

# The documents the guide answers from, in a fixed order so the cached prefix stays stable.
# docs/PROJECT_STATE.md is a historical build log and is left out on purpose.
GUIDE_SOURCES: list[tuple[str, str]] = [
    ("README.md", "README: overview, features, results and architecture"),
    ("docs/problem_definition.md", "Problem definition"),
    ("docs/data_dictionary.md", "Data dictionary"),
    ("docs/leakage_analysis.md", "Leakage analysis"),
    ("docs/modeling_strategy.md", "Modeling strategy"),
    ("docs/calibration.md", "Calibration"),
    ("docs/explainability.md", "Explainability"),
    ("docs/decision_policy.md", "Decision policy"),
    ("docs/decision_engine.md", "Decision engine"),
    ("docs/error_analysis.md", "Error analysis"),
    ("docs/robustness.md", "Robustness"),
    ("docs/model_card.md", "Model card"),
    ("docs/mlops_lifecycle.md", "MLOps lifecycle"),
    ("docs/api.md", "API reference"),
    ("reports/challenger/REPORT.md", "Challenger model report"),
    ("reports/fairness_screen/fairness_analysis.md", "Fairness analysis"),
    ("reports/robustness/ROBUSTNESS_REPORT.md", "Robustness report"),
    ("reports/fairness/FAIRNESS_REPORT.md", "Fairness report"),
    ("data/evaluation/README.md", "Held-out benchmark"),
    ("frontend/README.md", "Workbench (frontend) guide"),
]

GUIDE_SYSTEM = """You are the guide for the Credit Risk Decision Engine, a portfolio project: an explainable credit-risk model with calibrated probabilities of default, a versioned decision policy, an audit ledger, monitoring, a shadow challenger model and an underwriter workbench. Visitors to its website, often recruiters, engineers or people in lending, ask you how it works.

Answer from the project documents in the conversation and cite them. If they don't cover a question, say so plainly and point to the part of the workbench or the document most likely to help. Never invent figures; quote numbers only as the documents state them.

Write for a smart reader who may not know credit risk: short answers (usually under 180 words), plain language, jargon explained the first time. Use short paragraphs or a few bullets, no headings.

You can't run assessments, see live cases or change anything. The engine is an illustrative demo, not a lender: don't give personal credit or financial advice. For requests unrelated to this project, say briefly that you only answer questions about it."""

SUGGESTED_QUESTIONS = [
    "What does this project do, in two sentences?",
    "How is the probability of default calibrated, and why does it matter?",
    "How do you prevent data leakage?",
    "What is the challenger model, and why isn't it serving yet?",
    "How are decline reasons chosen, and which factors are never stated?",
    "What are the main limitations?",
]

MAX_GUIDE_TURNS = 12
MAX_QUESTION_CHARS = 1000
MAX_ANSWER_CHARS = 8000


@lru_cache(maxsize=1)
def guide_documents() -> tuple[tuple[str, str, str], ...]:
    """(path, title, text) for every guide source present on disk."""
    out = []
    for rel, title in GUIDE_SOURCES:
        path = ROOT / rel
        if path.is_file():
            out.append((rel, title, path.read_text(encoding="utf-8")))
    return tuple(out)


def _document_blocks() -> list[dict[str, Any]]:
    blocks = [
        {
            "type": "document",
            "source": {"type": "text", "media_type": "text/plain", "data": text},
            "title": title,
            "context": f"Project file {rel}",
            "citations": {"enabled": True},
        }
        for rel, title, text in guide_documents()
    ]
    if blocks:
        blocks[-1]["cache_control"] = {"type": "ephemeral"}  # the documents are the cached prefix
    return blocks


def validate_guide_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    if not messages or len(messages) > MAX_GUIDE_TURNS:
        raise ValueError(f"Send between 1 and {MAX_GUIDE_TURNS} messages.")
    cleaned = []
    for i, m in enumerate(messages):
        role, content = m.get("role"), (m.get("content") or "").strip()
        expected = "user" if i % 2 == 0 else "assistant"
        if role != expected:
            raise ValueError("Messages must alternate user and assistant, starting and ending with the user.")
        if not content:
            raise ValueError("Messages cannot be empty.")
        limit = MAX_QUESTION_CHARS if role == "user" else MAX_ANSWER_CHARS
        if len(content) > limit:
            raise ValueError(f"A {role} message is longer than {limit} characters.")
        cleaned.append({"role": role, "content": content})
    if cleaned[-1]["role"] != "user":
        raise ValueError("The last message must be the visitor's question.")
    return cleaned


def ask_guide(messages: list[dict[str, str]], client_key: str) -> dict[str, Any]:
    """Answer the visitor's latest question from the project documents, with citations."""
    if not ai_enabled():
        raise AIUnavailable("The AI guide isn't configured on this server.")
    history = validate_guide_messages(messages)
    GUIDE_LIMIT.check(client_key)
    return _gemini_guide(history) if ai_provider() == "gemini" else _claude_guide(history)


def question_key(question: str) -> str:
    """Repeated questions match regardless of case, spacing and punctuation."""
    return " ".join(re.findall(r"[a-z0-9]+", question.lower()))[:500]


@lru_cache(maxsize=1)
def corpus_version() -> str:
    """Changes whenever the documents or the guide prompt change, so stored answers go stale with them."""
    import hashlib

    digest = hashlib.sha256(GUIDE_PROMPT_VERSION.encode())
    for rel, _, text in guide_documents():
        digest.update(rel.encode() + b"\0" + text.encode())
    return digest.hexdigest()[:16]


def _claude_guide(history: list[dict[str, str]]) -> dict[str, Any]:
    first = history[0]
    api_messages: list[dict[str, Any]] = [
        {"role": "user", "content": [*_document_blocks(), {"type": "text", "text": first["content"]}]},
        *({"role": m["role"], "content": m["content"]} for m in history[1:]),
    ]
    response = _call(system=GUIDE_SYSTEM, output_config={"effort": "low"}, messages=api_messages)

    titles = {title: rel for rel, title, _ in guide_documents()}
    parts, sources = [], {}
    for block in response.content:
        if getattr(block, "type", None) != "text":
            continue
        cites = []
        for c in getattr(block, "citations", None) or []:
            title = getattr(c, "document_title", None) or ""
            cites.append({"document": title, "path": titles.get(title), "quote": (getattr(c, "cited_text", "") or "").strip()[:400]})
            if title:
                sources[title] = titles.get(title)
        parts.append({"text": block.text, "citations": cites})
    answer = "".join(p["text"] for p in parts).strip()
    if not answer:
        raise AIRefused("The guide returned no answer.")
    return {
        "answer": answer,
        "parts": parts,
        "sources": [{"document": t, "path": p} for t, p in sources.items()],
        "model": getattr(response, "model", ai_model()),
        "prompt_version": GUIDE_PROMPT_VERSION,
        "usage": _usage(response),
    }


# Retrieval for Gemini: the free models are much faster on a few relevant sections than on all
# ~52k tokens of documents, and use less of the free token quota.
STOPWORDS = set("""a an and are as at be by can do does for from has have how i in is it its of on or that the
their this to was what when where which who why will with you your about into than then there these those not
we our us it's isn't""".split())
EXCERPT_BUDGET = 14_000  # characters of documents sent per question (~3.5k tokens)


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 1]


@lru_cache(maxsize=1)
def guide_sections() -> tuple[dict[str, Any], ...]:
    """The documents split at their headings (long sections into ~2,500-character chunks)."""
    from collections import Counter

    sections = []
    for rel, title, text in guide_documents():
        heading = ""
        for part in re.split(r"(?m)^(?=#{1,4} )", text):
            part = part.strip()
            if not part:
                continue
            if part.startswith("#"):
                heading = part.split("\n", 1)[0].lstrip("#").strip()
            chunk = ""
            for para in part.split("\n\n"):
                if chunk and len(chunk) + len(para) > 2500:
                    sections.append((rel, title, heading, chunk))
                    chunk = ""
                chunk = f"{chunk}\n\n{para}" if chunk else para
            if chunk:
                sections.append((rel, title, heading, chunk))
    out = []
    for i, (rel, title, heading, chunk) in enumerate(sections):
        terms = Counter(_tokens(f"{title} {chunk}"))
        out.append({"order": i, "path": rel, "title": title, "heading": heading, "text": chunk, "terms": terms,
                    "length": sum(terms.values())})
    return tuple(out)


def opening_section() -> dict[str, Any] | None:
    """The README's title section (what the project is), sent with every question.

    The README starts with a centred-logo <div> before its first heading, so the first section is
    not the opening; the evals caught the guide sending that 20-character fragment instead.
    """
    sections = guide_sections()
    return next((s for s in sections if s["path"] == "README.md" and s["text"].startswith("# ")), sections[0] if sections else None)


def rank_sections(question: str) -> list[tuple[float, dict[str, Any]]]:
    """BM25 score of every section except the README opening, best first (ties keep document order).

    relevant_sections() packs from this ranking; evals/ scores it directly (recall@k).
    """
    import math

    sections = guide_sections()
    opening = opening_section()
    if len(sections) < 2:
        return []
    query = set(_tokens(question))
    n = len(sections)
    avg = sum(s["length"] for s in sections) / n or 1
    df = {t: sum(1 for s in sections if t in s["terms"]) for t in query}

    def score(sec):
        total = 0.0
        for t in query:
            f = sec["terms"].get(t, 0)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                total += idf * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * sec["length"] / avg))
        return total

    return sorted(((score(sec), sec) for sec in sections if sec is not opening), key=lambda pair: pair[0], reverse=True)


def relevant_sections(question: str, budget: int = EXCERPT_BUDGET) -> list[dict[str, Any]]:
    """BM25 over the sections, plus the README's opening for context, in document order."""
    opening = opening_section()
    if opening is None:
        return []
    chosen = [opening]  # what the project is
    used = len(opening["text"])
    for score, sec in rank_sections(question):
        if score <= 0 or used + len(sec["text"]) > budget:
            continue
        chosen.append(sec)
        used += len(sec["text"])
    return sorted(chosen, key=lambda sec: sec["order"])


GEMINI_GUIDE_CONTEXT = """

Below are the sections of the project documents most relevant to the conversation. Answer from them; if they don't cover the question, say so plainly. Don't name the documents or add citations or references in your answer; just answer."""


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*_`#>|]", "", text)).strip().lower()


def _gemini_guide(history: list[dict[str, str]]) -> dict[str, Any]:
    """Answer from the sections relevant to the conversation's questions (plain text, no sources)."""
    questions = " ".join(m["content"] for m in history if m["role"] == "user")
    excerpts = "\n\n".join(
        f'<excerpt document="{sec["title"]}">\n{sec["text"]}\n</excerpt>' for sec in relevant_sections(questions)
    )
    system = GUIDE_SYSTEM + GEMINI_GUIDE_CONTEXT + "\n\n" + excerpts
    contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in history]
    text, model, usage = _gemini_generate(system, contents)
    answer = text.strip()
    if not answer:
        raise AIRefused("The guide returned no answer.")
    return {"answer": answer, "parts": [{"text": answer, "citations": []}], "sources": [], "model": model, "prompt_version": GUIDE_PROMPT_VERSION, "usage": usage}


# ---------------------------------------------------------------------------------------
# 3. Decision letters
# ---------------------------------------------------------------------------------------

LETTER_SYSTEM = """You draft letters to loan applicants for an illustrative lender, from facts the lender's system recorded. Write warmly and plainly, as a respectful human would, at a reading level a 14-year-old could follow.

Rules:
- Explain each stated reason in one or two plain sentences: what the factor means and why a lender looks at it. Explain only the reasons you are given, in your own words, without adding factors.
- Write no digits or numbers in words; the lender's system inserts every amount, term and rate itself.
- Never mention credit scores, probabilities, models, algorithms or AI, and never mention age, gender, family, household, region or any personal characteristic.
- Don't promise approval, give financial advice, or speculate about the applicant's circumstances.
- With a counteroffer, describe it as an alternative the applicant can accept or decline, and invite them to get in touch."""

LETTER_FIELDS = ("subject", "opening", "offer_summary", "next_steps", "closing")

# What each statable reason actually measures (src/reason_codes.py ELIGIBLE_REASON_GROUPS and the
# features behind it), so the letter explains the real factor instead of guessing from its title.
REASON_MEANINGS: dict[str, str] = {
    "PR01": "the loan amount requested compared with the applicant's income",
    "PR02": "the size of the repayments on the loan being requested, compared with the applicant's income",
    "PR03": "the applicant's income",
    "PR04": "the size of the loan requested",
    "PR05": "the size of the scheduled repayments on the loan being requested (not other debts)",
    "PR06": "the price of the goods being bought compared with the amount being borrowed",
    "PR07": "how long the applicant has been in their current job, or that no employment length was given",
    "PR08": "the type of income the applicant has, such as wages, a pension or business income",
    "PR09": "the applicant's occupation",
    "PR10": "the type of organisation the applicant works for",
    "PR11": "the type of loan requested: a cash loan or revolving credit",
    "PR12": "how many times lenders have recently checked the applicant's credit file",
    "PR14": "the applicant's housing situation and whether they own property",
    "PR15": "whether the applicant owns a car, and its age",
    "PR16": "how many credit accounts the applicant already has",
    "PR17": "how much is owed on the applicant's existing credit compared with its credit limits",
    "PR18": "overdue payments on the applicant's existing credit",
    "PR19": "how long it has been since the applicant last took out credit",
    "PR20": "how many earlier applications the applicant made with this lender, and how many were refused",
    "PR21": "whether the applicant's past loan instalments were paid on time and in full",
    "PR22": "the applicant's credit card balances compared with their limits, and late card payments",
}
NUMBER_PATTERN = re.compile(r"\d")


class LetterIneligible(Exception):
    pass


@dataclass(frozen=True)
class LetterFacts:
    assessment_id: str
    kind: str  # "decline" or "counteroffer"
    reasons: list[dict[str, str]]  # [{code, statement}]
    requested_amount: float | None
    offer: dict[str, Any] | None  # {amount, months, apr, monthly_payment}


def letter_facts(record) -> LetterFacts:
    """What a letter may say about a recorded case. Raises LetterIneligible when no letter applies."""
    principal = record.principal_reasons or {}
    reasons = [{"code": r["code"], "statement": r["statement"]} for r in principal.get("reasons") or []]
    offer = record.counteroffer
    final = record.review.final_decision if record.review else record.decision
    requested = (record.applicant_data or {}).get("AMT_CREDIT")

    if offer is not None:
        kind = "counteroffer"
    elif final == "REJECT":
        kind = "decline"
    elif final == "APPROVE":
        raise LetterIneligible("This application was approved. Letters are drafted for declines and counteroffers.")
    else:
        raise LetterIneligible("This case is waiting for an underwriter decision. Record the decision or issue a counteroffer first.")
    if not reasons:
        raise LetterIneligible("This case has no recorded principal reasons, so a letter can't state why.")
    return LetterFacts(
        assessment_id=record.assessment_id,
        kind=kind,
        reasons=reasons,
        requested_amount=float(requested) if requested is not None else None,
        offer=None if offer is None else {
            "amount": offer.offered_amount,
            "months": offer.months,
            "apr": offer.apr,
            "monthly_payment": offer.monthly_payment,
        },
    )


def _letter_schema(codes: list[str]) -> dict[str, Any]:
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "subject": text,
            "opening": text,
            "reasons": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"code": {"type": "string", "enum": codes}, "plain_explanation": text},
                    "required": ["code", "plain_explanation"],
                    "additionalProperties": False,
                },
            },
            "offer_summary": text,
            "next_steps": text,
            "closing": text,
        },
        "required": ["subject", "opening", "reasons", "offer_summary", "next_steps", "closing"],
        "additionalProperties": False,
    }


def _letter_prompt(facts: LetterFacts) -> str:
    reasons = "\n".join(
        f"- {r['code']}: {r['statement']}" + (f" (what it measures: {REASON_MEANINGS[r['code']]})" if r["code"] in REASON_MEANINGS else "")
        for r in facts.reasons
    )
    if facts.kind == "counteroffer":
        situation = (
            "The applicant asked for a loan the lender could not approve as requested. The lender is offering a smaller "
            "loan and/or a different term instead (the system inserts the terms). Write offer_summary as one or two "
            "sentences introducing that alternative without any numbers."
        )
    else:
        situation = "The lender declined the application. Leave offer_summary as an empty string."
    return (
        f"Letter type: {facts.kind}\n{situation}\n\n"
        f"Principal reasons the lender states (explain every one, keep the codes, and explain exactly what each measures as described, without reinterpreting it):\n{reasons}\n\n"
        "Write subject (short), opening (two or three sentences: thank them, give the outcome), reasons, "
        "next_steps (how to ask questions or request the full reasons, and that they may reapply later), "
        "and closing (one sentence)."
    )


def _validate_draft(draft: dict[str, Any], facts: LetterFacts) -> str | None:
    """Why an AI draft can't be used, or None when it is fine."""
    codes = [r["code"] for r in facts.reasons]
    got = [r.get("code") for r in draft.get("reasons", [])]
    if sorted(got) != sorted(codes):
        return "the draft did not explain exactly the stated reasons"
    texts = [draft.get(f, "") for f in LETTER_FIELDS] + [r.get("plain_explanation", "") for r in draft["reasons"]]
    if any(not isinstance(t, str) for t in texts):
        return "the draft has a malformed field"
    if any(NUMBER_PATTERN.search(t) for t in texts):
        return "the draft contained numbers, which only the system may insert"
    if any(not (draft.get(f) or "").strip() for f in ("subject", "opening", "next_steps", "closing")):
        return "the draft left a required section empty"
    if any(len(t) > 1200 for t in texts):
        return "a section of the draft was too long"
    return None


def _template_draft(facts: LetterFacts) -> dict[str, Any]:
    offer = facts.kind == "counteroffer"
    return {
        "subject": "An alternative offer for your loan application" if offer else "Your loan application",
        "opening": (
            "Thank you for applying. We weren't able to approve the loan as you requested it, but we can offer an alternative."
            if offer else
            "Thank you for applying. After reviewing your application, we aren't able to approve it at this time."
        ),
        "reasons": [{"code": r["code"], "plain_explanation": ""} for r in facts.reasons],
        "offer_summary": "We would be able to lend on the terms below. You are free to accept or decline them." if offer else "",
        "next_steps": "If you have questions about this decision, contact us and we'll explain it. You're welcome to apply again in the future.",
        "closing": "Thank you for considering us.",
    }


def _assemble(draft: dict[str, Any], facts: LetterFacts) -> dict[str, Any]:
    by_code = {r["code"]: r.get("plain_explanation", "") for r in draft["reasons"]}
    reasons = [{"code": r["code"], "statement": r["statement"], "explanation": by_code.get(r["code"], "").strip()} for r in facts.reasons]
    letter = {
        "kind": facts.kind,
        "subject": draft["subject"].strip(),
        "salutation": "Dear applicant,",
        "opening": draft["opening"].strip(),
        "reasons_heading": "The main reasons for this decision" if facts.kind == "decline" else "Why we couldn't approve the original request",
        "reasons": reasons,
        "requested_amount": facts.requested_amount,
        "offer": facts.offer,
        "offer_summary": (draft.get("offer_summary") or "").strip() if facts.offer else "",
        "next_steps": draft["next_steps"].strip(),
        "closing": draft["closing"].strip(),
        "sign_off": "Lending team (illustrative)",
        "notice": "Illustrative letter from a portfolio demo. It is not a real credit decision.",
    }
    letter["text"] = render_letter_text(letter)
    return letter


def _fmt_amount(value: float | None) -> str:
    return "—" if value is None else f"{value:,.0f}"


def render_letter_text(letter: dict[str, Any]) -> str:
    """Plain-text version for copying."""
    lines = [f"Subject: {letter['subject']}", "", letter["salutation"], "", letter["opening"], ""]
    if letter.get("requested_amount") is not None:
        lines += [f"Amount requested: {_fmt_amount(letter['requested_amount'])}", ""]
    lines.append(letter["reasons_heading"] + ":")
    for r in letter["reasons"]:
        lines.append(f"- {r['statement']}" + (f". {r['explanation']}" if r["explanation"] else ""))
    lines.append("")
    if letter.get("offer"):
        o = letter["offer"]
        if letter["offer_summary"]:
            lines += [letter["offer_summary"], ""]
        lines += [
            f"Loan amount: {_fmt_amount(o['amount'])}",
            f"Term: {o['months']} months",
            f"Interest rate (APR): {o['apr'] * 100:.1f}%",
            f"Monthly payment: {_fmt_amount(o['monthly_payment'])}",
            "",
        ]
    lines += [letter["next_steps"], "", letter["closing"], "", letter["sign_off"], "", letter["notice"]]
    return "\n".join(lines)


def _letter_json(prompt: str, schema: dict[str, Any]) -> tuple[dict[str, Any], str, dict[str, int]]:
    """The letter wording as JSON from the configured provider: (draft, model, usage)."""
    if ai_provider() == "gemini":
        text, model, usage = _gemini_generate(LETTER_SYSTEM, [{"role": "user", "parts": [{"text": prompt}]}], schema=schema, thinking="MEDIUM")
        return json.loads(text), model, usage
    response = _call(
        system=LETTER_SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": prompt}],
    )
    text = next(b.text for b in response.content if getattr(b, "type", None) == "text")
    return json.loads(text), getattr(response, "model", ai_model()), _usage(response)


def draft_letter(facts: LetterFacts, client_key: str, *, use_ai: bool = True) -> dict[str, Any]:
    """Draft the letter: AI wording when available and valid, otherwise the template."""
    meta: dict[str, Any] = {"generated_by": "template", "model": None, "prompt_version": LETTER_PROMPT_VERSION, "fallback_reason": None, "usage": None}
    draft = None
    if use_ai and ai_enabled():
        codes = [r["code"] for r in facts.reasons]
        try:
            LETTER_LIMIT.check(client_key)
            candidate, model, usage = _letter_json(_letter_prompt(facts), _letter_schema(codes))
            problem = _validate_draft(candidate, facts)
            meta["usage"] = usage
            if problem:
                meta["fallback_reason"] = problem
            else:
                draft = candidate
                meta.update(generated_by="ai", model=model)
        except AILimitReached as exc:  # a limit never blocks the letter, only the AI wording
            meta["fallback_reason"] = str(exc)
        except AIRefused:
            meta["fallback_reason"] = "the model declined to draft this letter"
        except Exception as exc:  # network, parsing: the template still gives the applicant a letter
            logger.warning("Letter drafting failed for %s: %s", facts.assessment_id, exc)
            meta["fallback_reason"] = "the AI service could not be reached"
    elif use_ai:
        meta["fallback_reason"] = "AI is not configured on this server"
    return {**_assemble(draft or _template_draft(facts), facts), **{"meta": meta}}


# ---------------------------------------------------------------------------------------
# 3. Describe the applicant: plain text into form fields
# ---------------------------------------------------------------------------------------


def _fill_json(text: str) -> tuple[dict[str, Any], str, dict[str, int]]:
    """The model's extraction of `text` as JSON from the configured provider: (reply, model, usage)."""
    system, prompt, schema = formfill.fill_system(), formfill.fill_prompt(text), formfill.fill_schema()
    if ai_provider() == "gemini":
        reply, model, usage = _gemini_generate(system, [{"role": "user", "parts": [{"text": prompt}]}], schema=schema, thinking="LOW")
        return json.loads(reply), model, usage
    response = _call(
        system=system,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": prompt}],
    )
    reply = next(b.text for b in response.content if getattr(b, "type", None) == "text")
    return json.loads(reply), getattr(response, "model", ai_model()), _usage(response)


def fill_form(text: str, client_key: str) -> dict[str, Any]:
    """Read a description into form fields. Every value is checked before it is returned.

    Raises AIUnavailable (no key), AILimitReached, AIRefused, or ValueError (empty or too long).
    Nothing is stored: the text is used for this one request and then dropped.
    """
    text = (text or "").strip()
    if not 10 <= len(text) <= formfill.MAX_TEXT_CHARS:
        raise ValueError(f"Describe the applicant in 10 to {formfill.MAX_TEXT_CHARS} characters.")
    if not ai_enabled():
        raise AIUnavailable("Filling the form from text isn't configured on this server.")
    FILL_LIMIT.check(client_key)
    try:
        raw, model, usage = _fill_json(text)
    except (json.JSONDecodeError, StopIteration, TypeError) as exc:
        # An unreadable reply is the service failing (a 502), not the visitor's text being wrong.
        raise RuntimeError("The AI returned a reply that could not be read.") from exc
    if not isinstance(raw, dict):
        raise RuntimeError("The AI returned a reply that could not be read.")
    result = formfill.sanitize_fill(raw, text).to_dict()
    return {**result, "model": model, "prompt_version": formfill.FILL_PROMPT_VERSION, "usage": usage}
