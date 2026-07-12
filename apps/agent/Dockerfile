# Dockerfile for the Python LangGraph agent.
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
RUN pip install --no-cache-dir -e .
COPY src ./src
ENV JULIET_SANDBOX=/sandbox
EXPOSE 8000
CMD ["uvicorn", "apps.agent.src.server:app", "--host", "0.0.0.0", "--port", "8000"]
