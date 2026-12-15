"""The project guide, the describe-the-applicant form fill and AI status."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend import ai
from backend.database import get_db
from backend.deps import client_key
from backend.models import GuideAnswer
from backend.schemas import FillFormRequest, FillFormResponse, GuideRequest, GuideResponse

router = APIRouter()


@router.get("/ai/status", status_code=status.HTTP_200_OK, summary="Whether the AI features are on, the model, and today's estimated spend")
def get_ai_status() -> dict[str, Any]:
    return {**ai.ai_status(), "suggested_questions": ai.SUGGESTED_QUESTIONS, "documents": [title for _, title, _ in ai.guide_documents()]}


def _stored_answer(db: Session, key: str) -> dict[str, Any] | None:
    """A stored answer to the same opening question, if the documents haven't changed since."""
    try:
        row = db.scalar(select(GuideAnswer).where(GuideAnswer.question_key == key, GuideAnswer.corpus_version == ai.corpus_version()))
        if row is None:
            return None
        row.hits = (row.hits or 0) + 1
        row.last_hit_at = datetime.now(timezone.utc)
        db.commit()
        return {**row.answer, "saved": True}
    except SQLAlchemyError:
        db.rollback()
        return None


def _store_answer(db: Session, key: str, question: str, answer: dict[str, Any]) -> None:
    try:
        db.add(GuideAnswer(question_key=key, corpus_version=ai.corpus_version(), question=question[:1000], answer=answer, model=answer.get("model")))
        db.commit()
    except (IntegrityError, SQLAlchemyError):  # another request stored it first, or the database is down
        db.rollback()


@router.post("/ai/guide", response_model=GuideResponse, status_code=status.HTTP_200_OK, summary="Ask the project guide (answers from the project documents)")
def ask_project_guide(payload: GuideRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Answer a visitor's question about the project from its own documents.

    Answers to opening questions are stored and reused when the same question is asked again
    (matched regardless of case and punctuation), until the documents change.
    """
    messages = [m.model_dump() for m in payload.messages]
    key = ai.question_key(messages[0]["content"]) if len(messages) == 1 else None
    if key:
        stored = _stored_answer(db, key)
        if stored is not None:
            return stored
    try:
        answer = ai.ask_guide(messages, client_key(request))
        if key:
            _store_answer(db, key, messages[0]["content"], answer)
        return answer
    except ai.AIUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ai.AILimitReached as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except ai.AIRefused as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The guide can't answer that. Try asking about how the project works.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:  # the AI service failing must not look like an engine failure
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The AI service could not be reached. Try again shortly.") from exc


@router.post("/ai/fill-form", response_model=FillFormResponse, status_code=status.HTTP_200_OK, summary="Read a plain-text description of an applicant into form fields")
def fill_form_from_text(payload: FillFormRequest, request: Request) -> dict[str, Any]:
    """Extract application fields from a description. Nothing is recorded or stored.

    The AI only reads the text; the server keeps a value only if the quoted words are in the
    text, the number can be read from them, the category is one the model knows and the value
    passes the same limits as /assess. The person still reviews the form and submits it.
    """
    try:
        return ai.fill_form(payload.text, client_key(request))
    except ai.AIUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ai.AILimitReached as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except ai.AIRefused as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The AI can't read that description. Try describing the applicant and the loan they want.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except Exception as exc:  # the AI service failing must not look like an engine failure
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The AI service could not be reached. Try again shortly.") from exc
