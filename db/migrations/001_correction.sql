-- Migration 001 (etape 8, H-10) : boucle de retour du comptable.
-- Ajoute statut_correction sur proposition et les droits cibles du role applicatif.
ALTER TABLE proposition
    ADD COLUMN IF NOT EXISTS statut_correction text NOT NULL DEFAULT 'non_corrigee';

ALTER TABLE proposition
    DROP CONSTRAINT IF EXISTS proposition_statut_correction_check;

ALTER TABLE proposition
    ADD CONSTRAINT proposition_statut_correction_check
    CHECK (statut_correction IN ('non_corrigee', 'corrigee'));

GRANT UPDATE (journal, date_ecriture, code_tva, confidence, justification,
              source_refs, statut_validation, corrige_par, statut_correction)
    ON proposition TO comptaflow_app;

GRANT DELETE ON proposition_ligne TO comptaflow_app;
