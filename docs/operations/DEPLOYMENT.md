# Deployment and operations

Single-host deployment with Docker Compose (`infra/docker-compose.yml`): PostgreSQL 17, a one-shot migration, the API
(`xray serve`), the background worker (`xray worker`) and Caddy serving the web build and proxying `/api` on the same
origin. Nothing here is a managed cloud service; scale-out notes are at the end.

## First deployment

1. Copy `infra/prod.env.example` to `infra/.env.prod` and fill it in. The file is gitignored. Generate secrets with
   `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - Required: `POSTGRES_PASSWORD`, `XRAY_PSEUDONYM_KEY`.
   - The API refuses to start in production without the pseudonym key or with insecure cookies.
2. Point `REGISTRY_HOST_DIR` at the folder with the organizer registry CSVs. It is mounted read-only.
3. Start: `docker compose -f infra/docker-compose.yml --env-file infra/.env.prod up -d --build`.
   The `migrate` service applies the Alembic migrations before the API and worker start.
4. Create the first administrator. The password comes from an environment variable and never from the command line:
   ```sh
   docker compose -f infra/docker-compose.yml --env-file infra/.env.prod exec -e NEWPW api \
     xray create-user admin --roles admin --password-env NEWPW
   ```
   Set `NEWPW` in the shell for that one command. The user must change the password at first login.
5. Load data and build the first analytical snapshot (data operator role):
   - `xray sources seed`, `xray snapshot build --wait`, then a screening run from the workspace or through `POST /api/v1/screening/runs`.
   - Check `GET /readyz`. It reports the database and the current snapshot.
6. TLS: put the stack behind HTTPS before real users connect. Use Caddy with a real domain (replace `:8080` with the
   host name in `infra/Caddyfile`) or the organisation's reverse proxy. Keep `XRAY_COOKIE_SECURE=true`.

## Configuration

| Variable | Meaning |
|---|---|
| `XRAY_DATABASE_URL` | PostgreSQL URL (psycopg 3). Set by compose from `POSTGRES_*`. |
| `XRAY_PSEUDONYM_KEY` | HMAC key for pseudonymous identifiers (fiscal claimants, merchant TINs). Rotating it re-keys future pseudonyms only; keep it with the backups. |
| `XRAY_REGISTRY_DIR` | Read-only path of the organizer registry inside the containers. |
| `XRAY_ALLOW_NETWORK_SOURCES` | Allows adapters to fetch public sources (SIAT, CBU, uzex.uz monitoring). Off by default. |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_*_MODEL` | AI Market Analyst. Without a key the analyst reports "not configured" and everything else works. |
| `XRAY_SESSION_TTL_HOURS`, `XRAY_SESSION_IDLE_MINUTES`, `XRAY_LOGIN_MAX_FAILURES`, `XRAY_LOGIN_LOCKOUT_MINUTES` | Session and lockout policy. |
| `XRAY_MAX_UPLOAD_MB` | Request body ceiling (default 200). |

## Health, logs and metrics

- `GET /healthz`: liveness. `GET /readyz`: database and current snapshot, 503 when not ready.
- `GET /metrics` serves Prometheus request counters and latency histograms. It is served by the API container on the
  internal network only: the web proxy does not forward it.
- Logs are JSON lines on stdout with `request_id`, `job_id` and `user_id`. Read them with `docker compose logs api worker`.
  Every API response carries `X-Request-ID`, and error bodies include it, so a user can quote it.
- Jobs: `GET /api/v1/ops/jobs` (admin, data operator). Failed jobs keep their error, and stuck jobs are re-queued after
  5 minutes without a heartbeat.
- Audit: `GET /api/v1/admin/audit`. Verify the hash chain with `xray audit-verify` or `GET /api/v1/admin/audit/verify`.

## Backup and recovery

- Backup: `infra/backup.sh /path/to/backups` writes:
  - a `pg_dump` custom-format dump;
  - a tar of `var/` (content-addressed objects, analytical snapshots, reports);
  - SHA256SUMS.
- Run it daily from cron and keep copies off the host. Objects and finished snapshots are immutable, so the tar is
  consistent while the system runs.
- Restore into a fresh stack:
  1. Start only `postgres`.
  2. `docker compose exec -T postgres pg_restore -U xray -d xray --clean --if-exists < postgres.dump`
  3. Restore `var.tar` into the `appvar` volume: `docker compose run --rm -T api tar -C /app/var -xf - < var.tar`.
  4. Start the stack. `migrate` is a no-op on a current dump.
- Verify every restore (quarterly at least, and after every restore):
  - `xray audit-verify` prints `{"ok": true}`;
  - `/readyz` reports the snapshot;
  - the latest snapshot's file sha256 matches `ana.snapshots`;
  - a known signal and case open in the workspace.

## Upgrades

Back up, then `docker compose up -d --build`. `migrate` applies new migrations before the API starts. Migrations are
forward-only in production; `downgrade` exists for development. History tables (audit events, evidence, case events,
reliability history) are append-only in the database itself.

## Security notes

- Sessions are HttpOnly cookies (Secure in production, SameSite=Lax). Unsafe requests require the per-session CSRF
  header. Permissions are enforced on the server for every route and every analyst tool.
- Uploads are size-limited, type-sniffed and checked for zip bombs. Files are stored content-addressed and read-only.
- No secret is logged. Structured logs redact known sensitive keys.
- The organizer registry is fictional sample data. Fiscal (Soliq) and FAIR PRICE data are not connected: their sources
  show `awaiting_authorization` until an authorization and a data contract exist.
- The State Emblem may be displayed only as national context. Confirm permission before public deployment
  (`web/assets-src/emblem/SOURCE.md`).

## Scaling beyond one host

The API is stateless; sessions live in PostgreSQL. Run more API replicas behind the proxy, and more workers, since jobs
are claimed with `SKIP LOCKED`. Analytical snapshots are read-only files, so put `var/analytics` on shared storage or
build them per host. At national fiscal volumes, move receipt storage to partitioned PostgreSQL tables and the
analytical layer to a columnar server (e.g. ClickHouse). Measure first; this stack is sized for the registry and the
public sources loaded today.
