FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 MCP_TRANSPORT=http PORT=8080

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .
COPY data ./data

# run as a non-root user; the ticket store needs a writable ./data
RUN useradd -m -u 10001 mcp && chown -R mcp:mcp /app
USER mcp

EXPOSE 8080
CMD ["python", "server.py"]
