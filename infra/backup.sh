#!/usr/bin/env bash
# Consistent backup of the operational database and the runtime area (object store, snapshots, reports).
#   infra/backup.sh <backup-dir>
# Restore and verification steps: docs/operations/DEPLOYMENT.md#backup-and-recovery
set -euo pipefail
dest="${1:?usage: infra/backup.sh <backup-dir>}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="$dest/xray-$stamp"
mkdir -p "$out"
compose=(docker compose -f "$(dirname "$0")/docker-compose.yml" --env-file "$(dirname "$0")/.env.prod")
# Custom-format dump: compressed, restorable table by table, consistent snapshot of one transaction.
"${compose[@]}" exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$out/postgres.dump"
# Runtime files are immutable once written (content-addressed objects, finished snapshots), so a copy is consistent.
"${compose[@]}" exec -T api sh -c 'cd /app/var && dirs=$(ls -d objects analytics reports 2>/dev/null); tar -cf - $dirs' > "$out/var.tar"
( cd "$out" && shasum -a 256 postgres.dump var.tar > SHA256SUMS )
echo "backup written to $out"
