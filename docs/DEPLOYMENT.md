# Deployment, backup and restore

This guide covers running CommuteCircle with Docker Compose, backing up data, and restoring it. Always test these steps on a staging copy first.

## 1. Build and start

1. Copy `.env.example` to `.env`.
2. Set real values for `POSTGRES_PASSWORD`, `JWT_SECRET` (32+ random characters), `LICENSE_HASH_KEY` (32+ different random characters), and `CORS_ORIGINS` (the exact HTTPS URL of your frontend).
3. Set `APP_ENV=production`, `ADMIN_BOOTSTRAP_EMAIL`, and a strong `ADMIN_BOOTSTRAP_PASSWORD` (16+ characters, mixed case, number, symbol). Remove the bootstrap password from `.env` after the first administrator exists.
4. Start the stack:

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f api
```

Services:

- `db`: PostgreSQL 16. It is not published to the host.
- `api`: FastAPI with Uvicorn on port `API_PORT` (default 8000). Runs as a non-root user.
- `web`: Nginx serving the built React app on `WEB_PORT` (default 8080) and forwarding `/api/` to `api`.

Open `http://<server>:${WEB_PORT}`. For production, put an HTTPS reverse proxy or load balancer in front of `web`. Forward `X-Forwarded-For` and `X-Forwarded-Proto`, and redirect HTTP to HTTPS.

## 2. Database migrations

The app applies additive schema updates at startup. Alembic migrations live in `backend/migrations`.

```bash
# Run migrations against the Compose database
docker compose run --rm api python -m alembic upgrade head

# Mark an existing app-created database as current
docker compose run --rm api python -m alembic stamp head
```

Back up the database before every upgrade. Do not run `downgrade` on production data without a tested restore path.

## 3. Backups

### PostgreSQL

```bash
# Dump to the current directory
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-commutecircle}" -d "${POSTGRES_DB:-commutecircle}" -Fc > backup-$(date +%Y%m%d-%H%M%S).dump

# Check the dump is readable
pg_restore --list backup-YYYYMMDD-HHMMSS.dump > /dev/null
```

Store dumps encrypted, off the server, and keep at least one copy in a separate location. Schedule daily dumps and test a restore every month.

### Private uploads (driving licences)

The `commutecircle-private-uploads` volume holds private licence files. Back it up with the database so files and rows stay in sync.

```bash
docker run --rm -v commutecircle_commutecircle-private-uploads:/data:ro -v "$PWD":/backup alpine \
  tar czf /backup/uploads-$(date +%Y%m%d-%H%M%S).tar.gz -C /data .
```

The exact volume name starts with the Compose project name. Check it with `docker volume ls`.

### SQLite (development only)

Stop the API, then copy `commutecircle.db`. Never use SQLite in production.

## 4. Restore

1. Stop the app services: `docker compose stop api web`.
2. Restore PostgreSQL into a clean database:

```bash
docker compose exec -T db dropdb -U "${POSTGRES_USER:-commutecircle}" --if-exists "${POSTGRES_DB:-commutecircle}"
docker compose exec -T db createdb -U "${POSTGRES_USER:-commutecircle}" "${POSTGRES_DB:-commutecircle}"
docker compose exec -T db pg_restore -U "${POSTGRES_USER:-commutecircle}" -d "${POSTGRES_DB:-commutecircle}" --clean --if-exists < backup-YYYYMMDD-HHMMSS.dump
```

3. Restore uploads to the volume:

```bash
docker run --rm -v commutecircle_commutecircle-private-uploads:/data -v "$PWD":/backup alpine \
  sh -c "rm -rf /data/* && tar xzf /backup/uploads-YYYYMMDD-HHMMSS.tar.gz -C /data"
```

4. Start the services again: `docker compose start api web`.
5. Check `GET /api/health` returns `{"status":"ok","database":"ok"}`, then test sign-in and licence access.

## 5. Logs and monitoring

- Each request writes one JSON log line on the `commutecircle` logger: `event`, `request_id`, `method`, `path`, `status`, `duration_ms`, `client`. Query strings and bodies are not logged.
- Error responses include an `X-Request-ID` header. Use it to find the matching log line.
- Set `LOG_LEVEL` (`INFO` by default, `WARNING` for quieter logs).
- `GET /api/health` checks the database and returns `503` when it is down. Use it for container and load balancer health checks.
- Send `docker compose logs` to a log service or central store. Add alerting for repeated `5xx` responses, `429` login lockouts, and health check failures.
- Important security events are stored in the `audit_logs` table and visible to administrators in the Admin page.

## 6. Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

- Backend: installs Python dependencies and runs `pytest`.
- Frontend: runs `npm ci`, ESLint, Vitest, and the production build.
