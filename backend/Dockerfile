FROM python:3.12-slim

WORKDIR /workspace

# Copy shared A2UI catalog schema so /backend/app/a2ui_validator.py resolves it cleanly
COPY shared/ /workspace/shared/
COPY backend/ /workspace/backend/

WORKDIR /workspace/backend

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

RUN useradd --create-home appuser && chown -R appuser:appuser /workspace
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
