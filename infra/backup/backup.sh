#!/bin/sh
# Daily database backup: one compressed file per day in /backups, kept 14 days.
# Runs inside the "backup" service (see docker-compose.prod.yml).
set -eu
# A failed pg_dump must count as a failure even though gzip succeeds.
set -o pipefail
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
while true; do
  STAMP="$(date +%Y-%m-%d_%H%M)"
  FILE="/backups/ffm_${STAMP}.sql.gz"
  if pg_dump -h db -U postgres -d "${FFM_DB_NAME:-ffm}" | gzip > "${FILE}.part"; then
    mv "${FILE}.part" "${FILE}"
    echo "backup saved: ${FILE}"
  else
    echo "backup FAILED at ${STAMP}" >&2
    rm -f "${FILE}.part"
  fi
  find /backups -name 'ffm_*.sql.gz' -mtime +"${KEEP_DAYS}" -delete
  sleep 86400
done
