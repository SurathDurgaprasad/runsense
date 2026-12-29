# RunSense upload UI. Build: docker build -t runsense .   Run: docker run -p 8765:8765 runsense
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 runsense
USER runsense
EXPOSE 8765
ENV PORT=8765
# Listens on $PORT (platforms such as Render set it). GET /healthz answers "ok".
CMD ["runsense", "serve", "--host", "0.0.0.0"]
