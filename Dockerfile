# RunSense upload UI. Build: docker build -t runsense .   Run: docker run -p 8765:8765 runsense
FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY runsense ./runsense
RUN pip install --no-cache-dir . && useradd -m runsense
USER runsense
EXPOSE 8765
ENV PORT=8765
CMD ["runsense", "serve", "--host", "0.0.0.0"]
