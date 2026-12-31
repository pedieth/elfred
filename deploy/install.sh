#!/bin/sh
# Run inside the Sprite. Installs Elfred as a supervised service + a daily automation.
set -e
APP=${APP:-$HOME/elfred}
: "${CF_ACCOUNT_ID:?set CF_ACCOUNT_ID (your Cloudflare account id, not a key)}"
python3 -m pip install --user --quiet pillow || true
sprite-env connectors find box | grep -q '"connected"' || { echo "Box connector missing"; exit 1; }
sprite-env connectors find cloudflare_workers_ai | grep -q '"connected"' || { echo "Workers AI connector missing"; exit 1; }
sprite-env services delete http >/dev/null 2>&1 || true
sprite-env services create http --dir "$APP" --http-port 8080 \
  --env "CF_ACCOUNT_ID=$CF_ACCOUNT_ID" --env "ELFRED_PUBLIC_URL=${ELFRED_PUBLIC_URL:-}" \
  --env "PYTHONUNBUFFERED=1" -- /bin/sh -lc 'exec python3 -m elfred serve'
# Morning Elf Report: wake the Sprite, sweep, post Scroll + Elf Radio + Ugly Sweater to Box.
sprite-env automation delete elf-report >/dev/null 2>&1 || true
sprite-env automation create elf-report --cron "${REPORT_CRON:-30 4 * * *}" --exec --after sleep_if_woken \
  --timeout 600 -- /bin/sh -lc "cd $APP && CF_ACCOUNT_ID=$CF_ACCOUNT_ID python3 -m elfred report"
sprite-env services list
