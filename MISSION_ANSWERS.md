# Day 12 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

1. `01-localhost-vs-production/develop/app.py` hardcodes a fake OpenAI API key and database URL.
2. It logs the API key in debug output.
3. It binds to `localhost`, so it is not reachable from outside a container.
4. It hardcodes port `8000` instead of reading `PORT`.
5. It runs with `reload=True`, which is development behavior.
6. It has no `/health` or `/ready` endpoint.
7. It has no graceful startup/shutdown lifecycle.
8. It uses `print()` logging instead of structured logs.

### Exercise 1.3: Comparison table

| Feature | Develop | Production | Why Important? |
|---|---|---|---|
| Config | Hardcoded constants | Environment variables | Same image can run in dev, staging, and production without code changes. |
| Secrets | In source code and logs | Read from env and never logged | Prevents leaked credentials in GitHub or log systems. |
| Network binding | `localhost` | `0.0.0.0` | Containers and cloud platforms need external binding. |
| Port | Fixed `8000` | `PORT` env var | Render/Railway inject the runtime port. |
| Logging | `print()` | JSON logs | Structured logs are searchable and machine-readable. |
| Health | Missing | `/health` | Platform can detect a live process. |
| Readiness | Missing | `/ready` | Load balancer can stop routing if Redis is unavailable. |
| Shutdown | Abrupt | Lifespan cleanup | Connections close cleanly during deploys and restarts. |

## Part 2: Docker

### Exercise 2.1: Dockerfile questions

1. Base image: `python:3.11` in the basic Dockerfile, and `python:3.11-slim` in the production Dockerfiles.
2. Working directory: `/app` for app execution, `/build` or `/app` during dependency installation.
3. Copying `requirements.txt` first lets Docker cache dependency installation when only source code changes.
4. `CMD` provides the default command and can be overridden. `ENTRYPOINT` defines the executable that stays fixed unless explicitly overridden.

### Exercise 2.3: Image size comparison

- Develop image: Run this command to fill exact size: IMAGE              ID             DISK USAGE   CONTENT SIZE   EXTRA
my-agent:develop   f29849deed8d       1.66GB          424MB       

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker images my-agent:develop
```

- Production image: Run this command to fill exact size: IMAGE               ID             DISK USAGE   CONTENT SIZE   EXTRA
my-agent:advanced   950caa230d16        236MB         56.6MB 

```bash
docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .
docker images my-agent:advanced
```

The production image should be smaller because it uses `python:3.11-slim`, installs dependencies in a builder layer, copies only runtime files, excludes `.venv` and `.git`, and runs as a non-root user.

### Exercise 2.4: Compose architecture

```text
Client -> Nginx port 8000 -> agent:8000 replicas -> Redis:6379
```

`docker compose up --scale agent=3` starts multiple stateless FastAPI processes behind Nginx. Redis is the shared backing service for conversation history, rate limiting, and monthly spend.

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment

- URL: TODO: replace after deployment.
- Screenshot: TODO: add real screenshot after deployment.

Railway commands if using Railway instead of Render:

```bash
railway login
railway init
railway variables set PORT=8000
railway variables set REDIS_URL=<redis-url>
railway variables set AGENT_API_KEY=<set-a-long-random-value>
railway variables set RATE_LIMIT_PER_MINUTE=10
railway variables set MONTHLY_BUDGET_USD=10.00
railway up
railway domain
```

### Exercise 3.2: Render deployment notes

This submission includes `render.yaml`. Render can provision the Docker web service and Redis service from a Blueprint. The web service reads `REDIS_URL` from the Redis service and uses `/health` for platform health checks.

`render.yaml` is declarative infrastructure for Render. `railway.toml` is usually a smaller service config for Railway and relies more on CLI/dashboard variables.

## Part 4: API Security

### Exercise 4.1: API key authentication

The final app checks `X-API-Key` in `app/auth.py` against `AGENT_API_KEY` from environment variables. Missing or invalid keys return `401`.

Test commands:

```bash
curl -i -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"user_id":"test","question":"Hello"}'

curl -i -X POST http://localhost:8000/ask \
  -H "X-API-Key: dev-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"user_id":"test","question":"Hello"}'
```

### Exercise 4.3: Rate limiting

The final app uses a Redis sorted-set sliding window in `app/rate_limiter.py`. Each request removes old timestamps, counts active requests in the last 60 seconds, and returns `429` once the per-user limit is exceeded.

Test command:

```bash
for i in {1..15}; do
  curl -i -X POST http://localhost:8000/ask \
    -H "X-API-Key: dev-secret-key" \
    -H "Content-Type: application/json" \
    -d "{\"user_id\":\"rate-test\",\"question\":\"request $i\"}"
done
```

### Exercise 4.4: Cost guard implementation

The final app uses Redis keys in the form `budget:{user_id}:{YYYY-MM}`. Before a request runs, it checks whether `current_spend + ESTIMATED_COST_PER_REQUEST_USD` would exceed `MONTHLY_BUDGET_USD`. If yes, it returns `402 Payment Required`; otherwise it increments the monthly counter and sets a 32-day TTL.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health and readiness

- `/health` returns `{"status":"ok"}` if the process is alive.
- `/ready` calls Redis `PING`; it returns `200` only when Redis is reachable and `503` with JSON details otherwise.

### Exercise 5.2: Graceful shutdown

FastAPI lifespan creates the Redis client on startup and closes it on shutdown. Uvicorn handles SIGTERM and gives in-flight requests time to complete before the lifespan shutdown block closes Redis.

### Exercise 5.3: Stateless design

The app does not store conversation history, rate windows, or budget counters in Python memory. Redis stores:

- `history:{user_id}` lists for conversation messages
- `rate:{user_id}` sorted sets for sliding windows
- `budget:{user_id}:{YYYY-MM}` values for monthly spend

This allows any agent replica to serve any request.

### Exercise 5.4: Load balancing

`docker-compose.yml` includes Nginx and supports:

```bash
docker compose up --build --scale agent=3
```

Nginx proxies requests to the `agent` service name, and Docker DNS resolves scaled replicas.

### Exercise 5.5: Stateless test

Use this flow:

```bash
docker compose up --build --scale agent=3
curl -X POST http://localhost:8000/ask -H "X-API-Key: dev-secret-key" -H "Content-Type: application/json" -d '{"user_id":"stateless","question":"My name is Alice"}'
docker compose restart agent
curl -X POST http://localhost:8000/ask -H "X-API-Key: dev-secret-key" -H "Content-Type: application/json" -d '{"user_id":"stateless","question":"What did I just say?"}'
```

The second response should still reference the first message because history is in Redis, not process memory.
