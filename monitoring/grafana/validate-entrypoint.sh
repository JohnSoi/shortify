#!/bin/sh
set -eu

password="${GF_SECURITY_ADMIN_PASSWORD:-}"

case "$password" in
    ""|"shortify"|"admin"|"password"|"secret"|*change-me*|*change_me*|*changeme*|*replace-me*|*replace_me*|*placeholder*|*example*)
        echo "GRAFANA_ADMIN_PASSWORD must be set to a strong non-placeholder value" >&2
        exit 1
        ;;
esac

if [ "${#password}" -lt 16 ]; then
    echo "GRAFANA_ADMIN_PASSWORD must contain at least 16 characters" >&2
    exit 1
fi

exec /run.sh "$@"
