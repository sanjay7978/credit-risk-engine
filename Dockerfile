# The decision engine API (FastAPI) for deployment, e.g. on Render (see render.yaml).
# Python 3.12, as in CI. Only runtime packages are installed: the notebook and test tools
# in requirements.txt (jupyter, seaborn, pytest) are left out.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

# XGBoost needs the OpenMP runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
COPY backend/requirements.txt backend/requirements.txt
RUN grep -viE '^(jupyter|seaborn|pytest)\b' requirements.txt > /tmp/runtime-requirements.txt \
    && pip install -r /tmp/runtime-requirements.txt -r backend/requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY backend ./backend
COPY src ./src
COPY models ./models
# Documents the AI project guide answers from (only the Markdown passes .dockerignore).
COPY README.md ./
COPY docs ./docs
COPY reports ./reports
COPY data/evaluation/README.md data/evaluation/README.md
COPY frontend/README.md frontend/README.md

RUN useradd --create-home --uid 10001 engine
USER engine

EXPOSE 8000

# Apply database migrations, then serve on the port the platform assigns (PORT).
# --no-proxy-headers: uvicorn must not rewrite the client address from X-Forwarded-For (a client can
# forge it); backend/ratelimit.py client_ip() picks the trustworthy address itself.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
