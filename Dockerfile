FROM python:3.11-slim

WORKDIR /app
ENV MODE=demo
ENV PYTHONUNBUFFERED=1
ENV SAFECODE_USE_KEYRING=0
ENV RENDER=true
ENV SAFECODE_DATA_DIR=/tmp/safecode-data

COPY pyproject.toml README.md Makefile safecode.default.yaml .gitlab-ci.yml ./
COPY src ./src
COPY web ./web
COPY examples ./examples
COPY tests ./tests

RUN pip install --no-cache-dir -e ".[dev]"

EXPOSE 8000
CMD ["python", "-m", "safecode_harness.cli", "serve", "--host", "0.0.0.0", "--port", "8000"]
