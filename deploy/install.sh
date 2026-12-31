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
# Automations wake the Sprite on a schedule and call the local service, which does the work
# synchronously, then the Sprite goes back to sleep.
KEYF="${ELFRED_DATA:-$HOME/elfred-data}/internal.key"
for a in elf-report elf-rounds; do sprite-env automation delete $a >/dev/null 2>&1 || true; done
# Morning Elf Report: sweep, then post the Scroll, Elf Radio and the Ugly Sweater of the Day to Box.
sprite-env automation create elf-report --cron "${REPORT_CRON:-30 4 * * *}" --exec --after sleep_if_woken \
  --timeout 600 -- /bin/sh -lc "sleep 3; curl -fsS -m 590 -H \"X-Elfred-Key: \$(cat $KEYF)\" -X POST http://127.0.0.1:8080/internal/report"
# Rounds: check the North Pole Inbox every 10 minutes for letters dropped straight into Box.
sprite-env automation create elf-rounds --cron "${ROUNDS_CRON:-*/10 * * * *}" --exec --after sleep_if_woken \
  --timeout 300 -- /bin/sh -lc "sleep 3; curl -fsS -m 290 -H \"X-Elfred-Key: \$(cat $KEYF)\" -X POST http://127.0.0.1:8080/internal/sweep"
sprite-env services list
