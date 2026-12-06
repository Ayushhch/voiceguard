FROM python:3.12.7-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app
COPY . /app

# Fail the image build if any test fails.
RUN python -m unittest discover -s tests

CMD ["python", "-m", "voiceguard.cli", \
     "--input", "sample_data/calls.json", \
     "--output", "reports/audit.json", \
     "--policy", "config/policies.json"]
