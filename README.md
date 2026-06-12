# Day 12 Production AI Agent

This repository contains the final Day 12 lab submission: a production-oriented FastAPI AI agent that uses a deterministic mock LLM, Redis-backed runtime state, API key authentication, rate limiting, budget protection, health checks, readiness checks, Docker, and Render deployment configuration.

## Architecture

Client traffic goes to Nginx on host port `8000`, Nginx proxies to one or more stateless `agent` containers, and every agent instance stores conversation history, rate limit windows, and monthly budget counters in Redis.

```text
Client -> Nginx -> FastAPI agent replicas -> Redis
```

## Local Setup

Create a local `.env` from the template and set a non-production API key:

```powershell
Copy-Item .env.example .env
```

Install dependencies into the existing virtual environment:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run with a local Redis available at `REDIS_URL`:

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Docker Compose

Start the full local stack:

```bash
docker compose up --build
```

Scale the stateless agent service behind Nginx:

```bash
docker compose up --build --scale agent=3
```

The public local entrypoint is `http://localhost:8000`.

## API Examples

Health:

```bash
curl http://localhost:8000/health
```

Readiness:

```bash
curl http://localhost:8000/ready
```

Ask:

```bash
curl -X POST http://localhost:8000/ask \
  -H "X-API-Key: dev-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alice","question":"My name is Alice"}'
```

History check:

```bash
curl -X POST http://localhost:8000/ask \
  -H "X-API-Key: dev-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alice","question":"What did I just say?"}'
```

Rate limit test:

```bash
for i in {1..15}; do
  curl -i -X POST http://localhost:8000/ask \
    -H "X-API-Key: dev-secret-key" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\":\"rate-test\",\"question\":\"request $i\"}"
  echo
done
```

Self-test:

```bash
.venv\Scripts\python.exe scripts\self_test.py --base-url http://localhost:8000 --api-key dev-secret-key
```

## Configuration

All application configuration comes from environment variables via Pydantic settings:

- `PORT`
- `REDIS_URL`
- `AGENT_API_KEY`
- `LOG_LEVEL`
- `RATE_LIMIT_PER_MINUTE`
- `MONTHLY_BUDGET_USD`
- `ESTIMATED_COST_PER_REQUEST_USD`
- `HISTORY_MAX_MESSAGES`
- `HISTORY_TTL_SECONDS`
- `LLM_MODEL`

Do not commit `.env`. Commit only `.env.example`.

## Deployment

`render.yaml` defines a Render Blueprint with a Docker web service and Redis service. After pushing the repository to GitHub, create a new Render Blueprint from the repo and let Render generate `AGENT_API_KEY`.

Use `DEPLOYMENT.md` to record the final public URL and screenshots after deployment.
