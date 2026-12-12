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
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import os,urllib.request as u;r=u.Request('http://127.0.0.1:8080/mcp',method='POST',headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream','Authorization':'Bearer '+os.environ.get('DEMO_API_TOKEN','')},data=b'{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"2025-06-18\",\"capabilities\":{},\"clientInfo\":{\"name\":\"hc\",\"version\":\"1\"}}}');u.urlopen(r,timeout=3)"

CMD ["python", "server.py"]
