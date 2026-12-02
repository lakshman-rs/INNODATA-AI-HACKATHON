
FROM python:3.12-slim

WORKDIR /app

# Install Git and essential build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install test dependencies
RUN python -m pip install --no-cache-dir \
    pytest==8.4.1 \
    pytest-json-ctrf==0.3.5

# Copy the task-local, baseline-pinned Click source repository.
COPY click/ /app/

# Install Click in editable mode
RUN python -m pip install --no-cache-dir -e .

ENV PYTHONPATH=/app
