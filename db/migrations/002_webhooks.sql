-- Migration 002 (etape 9) : evenements webhook traites une seule fois.
CREATE TABLE IF NOT EXISTS webhook_event (
    idempotency_key text PRIMARY KEY,
    recu_le         timestamptz NOT NULL DEFAULT now(),
    evenement       text NOT NULL,
    client_id       text NOT NULL,
    lot_id          text,
    correlation_id  text
);

GRANT SELECT, INSERT ON webhook_event TO comptaflow_app;
GRANT SELECT ON webhook_event TO comptaflow_ro;
