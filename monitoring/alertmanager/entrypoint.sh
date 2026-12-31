#!/bin/sh
set -eu

CONFIG_DIR="/etc/alertmanager"
OUTPUT="/tmp/alertmanager.yml"

if [ -n "${ALERT_WEBHOOK_URL:-}" ]; then
    sed "s|__ALERT_WEBHOOK_URL__|${ALERT_WEBHOOK_URL}|g" "${CONFIG_DIR}/alertmanager.webhook.yml.tmpl" > "${OUTPUT}"
else
    cp "${CONFIG_DIR}/alertmanager.yml" "${OUTPUT}"
fi

exec /bin/alertmanager --config.file="${OUTPUT}" --storage.path=/alertmanager
