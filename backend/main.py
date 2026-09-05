"""FastAPI application for the Explainable Credit Risk Decision Engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from backend.schemas import ApplicantRequest, AssessmentResponse
from src.predict import assess_applicant
from src.validation import DataValidationError

app = FastAPI(
    title="Explainable Credit Risk & Loan Default Decision Engine",
    description="Productized Phase 3 API serving calibrated default probability, local TreeSHAP reason codes, and policy decisions.",
    version="1.0.0",
)

# Enable CORS for local web development
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PRESETS_PATH = Path(__file__).parent / "presets.json"


@app.get("/health", status_code=status.HTTP_200_OK)
def health_check() -> dict[str, str]:
    """Liveness health check endpoint."""
    return {"status": "ok"}


@app.get("/presets", status_code=status.HTTP_200_OK)
def get_presets() -> dict[str, Any]:
    """Return authentic applicant presets from the Home Credit dataset for demonstration."""
    if PRESETS_PATH.exists():
        return json.loads(PRESETS_PATH.read_text())
    return {}


@app.post(
    "/assess",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    summary="Assess loan applicant risk",
)
def assess(applicant: ApplicantRequest) -> dict[str, Any]:
    """Execute end-to-end credit risk assessment for a single applicant.

    Flow:
    1. Validates input schema via Pydantic.
    2. Converts applicant data to dictionary.
    3. Calls Python ML engine assess_applicant().
    4. Returns calibrated PD, risk category, decision, and SHAP reason codes.
    """
    try:
        applicant_dict = applicant.to_applicant_dict()
        result = assess_applicant(applicant_dict)
        return result
    except (DataValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Validation failed for applicant data: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred during risk assessment: {exc}",
        ) from exc


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
