# The agent: intake, planner, policy, journal, dashboard. Runs as a non-root user, with no Docker socket
# and no shell into the box (PRD 4.1). Base pinned by digest (python:3.12-slim).
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b

ARG UV_VERSION=0.12.5
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never PATH="/opt/venv/bin:${PATH}"
WORKDIR /opt/app
COPY pyproject.toml uv.lock .python-version ./
# uv is installed only for this step and removed in the same layer.
RUN pip install --no-cache-dir "uv==${UV_VERSION}" \
 && uv sync --frozen --no-dev --no-install-project --no-cache \
 && pip uninstall -y uv

COPY config/ /opt/app/config/
COPY nightshift_agent/ /opt/app/nightshift_agent/
COPY prompts/ /opt/app/prompts/
COPY web/ /opt/app/web/

# Journal, traces and the spend ledger live in this state dir: a named compose volume, not a host folder (ADR 0010).
# /run/nightshift holds the kill switch STOP file (PRD 4.8).
RUN useradd --system --uid 10001 --home-dir /opt/app nightshift \
 && mkdir -p /var/lib/nightshift /run/nightshift && chown nightshift /var/lib/nightshift /run/nightshift
USER nightshift
EXPOSE 8080
CMD ["uvicorn", "nightshift_agent.server:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
