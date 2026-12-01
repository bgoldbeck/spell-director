# SpellDirector MCP server over HTTP, for a NAS or any always-on box (TrueNAS
# SCALE "Custom App", Docker, Podman). Serves the vocabulary, docs, schema and
# spell templates read-only at http://<host>:47812/mcp. See docs/mcp.md.
#
#   docker build -t spelldirector-mcp .
#   docker run -d -p 47812:47812 -e SPELLDIRECTOR_MCP_TOKEN=change-me spelldirector-mcp
FROM python:3.12-slim

WORKDIR /app
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .

ENV PYTHONUNBUFFERED=1
EXPOSE 47812
# Pass extra flags after the image name, e.g. --allow-writes. Mount your own
# templates over /app/templates to serve them.
ENTRYPOINT ["python", "-m", "director.mcp_server", "--http", "--host", "0.0.0.0", "--port", "47812"]
