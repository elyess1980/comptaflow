-- Droits minimaux : le role de lecture ne peut rien ecrire.
GRANT USAGE ON SCHEMA public TO comptaflow_ro, comptaflow_app;

-- Role lecture seule : SELECT seulement, aucune ecriture.
GRANT SELECT ON ALL TABLES IN SCHEMA public TO comptaflow_ro;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM comptaflow_ro;
REVOKE CREATE ON SCHEMA public FROM comptaflow_ro;

-- Role applicatif : ecritures limitees a ce qui est necessaire.
GRANT SELECT, INSERT ON lot, piece, proposition, proposition_ligne, constat, export TO comptaflow_app;
GRANT UPDATE (statut) ON lot TO comptaflow_app;
GRANT UPDATE (journal, date_ecriture, code_tva, confidence, justification,
              source_refs, statut_validation, corrige_par, statut_correction)
    ON proposition TO comptaflow_app;
GRANT DELETE ON proposition_ligne TO comptaflow_app;
GRANT INSERT ON audit_log TO comptaflow_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO comptaflow_app;
REVOKE CREATE ON SCHEMA public FROM comptaflow_app;
GRANT SELECT, INSERT ON webhook_event TO comptaflow_app;
GRANT SELECT ON webhook_event TO comptaflow_ro;
