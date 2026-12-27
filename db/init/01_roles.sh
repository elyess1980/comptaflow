#!/bin/sh
# Cree les deux roles applicatifs. Les mots de passe viennent de .env,
# jamais d'un fichier SQL committe.
set -euo pipefail

: "${RO_PASSWORD:?RO_PASSWORD manquant}"
: "${APP_PASSWORD:?APP_PASSWORD manquant}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v ro_password="$RO_PASSWORD" -v app_password="$APP_PASSWORD" <<'SQL'
CREATE ROLE comptaflow_ro LOGIN PASSWORD :'ro_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE comptaflow_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
SQL
