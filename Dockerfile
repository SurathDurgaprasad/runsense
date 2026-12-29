# RunSense upload UI and API. Runs on Hugging Face Spaces (Docker SDK, free CPU basic) or any
# container host. Build: docker build -t runsense .   Run: docker run -p 7860:7860 runsense
# No secrets in the image: visitors send their own Claude key with each AI request.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
# the [llm] extra adds the anthropic SDK for bring-your-own-key summaries
RUN pip install --no-cache-dir ".[llm]" && useradd --create-home --uid 1000 user
USER user
ENV HOME=/home/user
EXPOSE 7860
# Listens on $PORT when the platform sets it, else 7860 (the Spaces default). GET /healthz answers "ok".
CMD ["sh", "-c", "exec runsense serve --host 0.0.0.0 --port \"${PORT:-7860}\""]
