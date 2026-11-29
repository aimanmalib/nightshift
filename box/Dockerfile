# The box: a small "server" the agent looks after. Services run under supervisord.
# Base pinned by digest (python:3.12-slim). No VOLUME instruction (PRD 4.2).
FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b

RUN apt-get update \
 && apt-get install -y --no-install-recommends supervisor cpulimit procps psmisc curl gzip \
 && rm -rf /var/lib/apt/lists/*

# Dependencies come from the same uv.lock as the agent (no unpinned installs); the box needs no LLM SDK.
ARG UV_VERSION=0.12.5
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never PATH="/opt/venv/bin:${PATH}"
WORKDIR /opt/lock
COPY pyproject.toml uv.lock .python-version ./
# uv is installed only for this step and removed in the same layer.
RUN pip install --no-cache-dir "uv==${UV_VERSION}" \
 && uv sync --frozen --no-dev --no-install-project --no-install-package anthropic --no-install-package openai --no-cache \
 && pip uninstall -y uv

COPY config/ /opt/config/
COPY box/ /opt/box/
COPY box/supervisord.conf /etc/supervisor/conf.d/nightshift.conf
COPY box/etc/shop/versions/ /etc/shop/versions/
COPY box/runbooks/ /srv/runbooks/

WORKDIR /opt/box
# tmpfs mounts start empty: build the world (orders DB, folders, web.toml symlink), then hand over to supervisord.
CMD ["sh", "-c", "python -m world.setup && exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf"]
