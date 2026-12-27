-- Schema ComptaFlow. Donnees FICTIVES uniquement en developpement.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE client (
    client_id  text PRIMARY KEY,
    nom        text NOT NULL,
    referentiel text NOT NULL DEFAULT 'A_CONFIRMER',
    devise     char(3) NOT NULL DEFAULT 'EUR',
    cree_le    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE utilisateur (
    user_id text PRIMARY KEY,
    code    text NOT NULL UNIQUE,
    role    text NOT NULL CHECK (role IN ('comptable', 'chef_mission')),
    cree_le timestamptz NOT NULL DEFAULT now()
);

-- Un utilisateur voit seulement les dossiers listes ici.
CREATE TABLE acces_client (
    user_id   text NOT NULL REFERENCES utilisateur(user_id) ON DELETE CASCADE,
    client_id text NOT NULL REFERENCES client(client_id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, client_id)
);

CREATE TABLE plan_comptable (
    compte       text PRIMARY KEY CHECK (compte ~ '^[0-9]{3,8}$'),
    libelle      text NOT NULL,
    type_compte  text NOT NULL CHECK (type_compte IN ('actif', 'passif', 'charge', 'produit')),
    code_tva     text
);

CREATE TABLE lot (
    lot_id   text PRIMARY KEY,
    client_id text NOT NULL REFERENCES client(client_id),
    user_id  text NOT NULL REFERENCES utilisateur(user_id),
    statut   text NOT NULL DEFAULT 'pending'
             CHECK (statut IN ('pending', 'running', 'done', 'failed', 'en_attente_validation')),
    cree_le  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX lot_client_idx ON lot (client_id);

CREATE TABLE piece (
    piece_id    text PRIMARY KEY,
    lot_id      text NOT NULL REFERENCES lot(lot_id) ON DELETE CASCADE,
    client_id   text NOT NULL REFERENCES client(client_id),
    nom_fichier text NOT NULL,
    type        text NOT NULL,
    fournisseur text,
    date_piece  date,
    devise      char(3) NOT NULL DEFAULT 'EUR',
    montant_ht  numeric(12,2),
    montant_tva numeric(12,2),
    montant_ttc numeric(12,2),
    confidence  numeric(3,2) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    non_lisible boolean NOT NULL DEFAULT false,
    statut      text NOT NULL DEFAULT 'extraite'
);
CREATE INDEX piece_client_idx ON piece (client_id, date_piece);
CREATE INDEX piece_fournisseur_trgm ON piece USING gin (fournisseur gin_trgm_ops);

-- Historique d'imputation, en lignes plates pour la recherche texte.
CREATE TABLE ecriture_historique (
    ecriture_id  bigserial PRIMARY KEY,
    client_id    text NOT NULL REFERENCES client(client_id),
    date_ecriture date NOT NULL,
    journal      text NOT NULL,
    fournisseur  text,
    libelle      text NOT NULL,
    compte       text NOT NULL,
    debit        numeric(12,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
    credit       numeric(12,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
    code_tva     text
);
CREATE INDEX hist_client_fournisseur_idx ON ecriture_historique (client_id, fournisseur);
CREATE INDEX hist_client_date_idx ON ecriture_historique (client_id, date_ecriture);
CREATE INDEX hist_libelle_trgm ON ecriture_historique USING gin (libelle gin_trgm_ops);
CREATE INDEX hist_fournisseur_trgm ON ecriture_historique USING gin (fournisseur gin_trgm_ops);

CREATE TABLE proposition (
    proposition_id bigserial PRIMARY KEY,
    lot_id         text NOT NULL REFERENCES lot(lot_id) ON DELETE CASCADE,
    client_id      text NOT NULL REFERENCES client(client_id),
    piece_id       text NOT NULL REFERENCES piece(piece_id) ON DELETE CASCADE,
    journal        text NOT NULL,
    date_ecriture  date NOT NULL,
    code_tva       text,
    confidence     numeric(3,2) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    justification  text NOT NULL,
    source_refs    jsonb NOT NULL,
    statut_validation text NOT NULL DEFAULT 'auto'
                  CHECK (statut_validation IN ('auto', 'a_valider', 'approuve', 'refuse')),
    corrige_par    text REFERENCES utilisateur(user_id),
    statut_correction text NOT NULL DEFAULT 'non_corrigee'
                  CHECK (statut_correction IN ('non_corrigee', 'corrigee')),
    cree_le        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX proposition_lot_idx ON proposition (lot_id);

CREATE TABLE proposition_ligne (
    ligne_id       bigserial PRIMARY KEY,
    proposition_id bigint NOT NULL REFERENCES proposition(proposition_id) ON DELETE CASCADE,
    compte         text NOT NULL REFERENCES plan_comptable(compte),
    libelle        text NOT NULL,
    debit          numeric(12,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
    credit         numeric(12,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
    CONSTRAINT une_seule_colonne CHECK ((debit > 0) <> (credit > 0))
);

CREATE TABLE constat (
    constat_id bigserial PRIMARY KEY,
    piece_id   text NOT NULL REFERENCES piece(piece_id) ON DELETE CASCADE,
    code       text NOT NULL,
    severite   text NOT NULL CHECK (severite IN ('info', 'avertissement', 'bloquant')),
    preuve     text NOT NULL
);

CREATE TABLE export (
    export_id      bigserial PRIMARY KEY,
    lot_id         text NOT NULL UNIQUE REFERENCES lot(lot_id),
    idempotency_key text NOT NULL UNIQUE,
    empreinte_sha256 char(64) NOT NULL,
    approuve_par   text NOT NULL REFERENCES utilisateur(user_id),
    exporte_le     timestamptz NOT NULL DEFAULT now()
);


CREATE TABLE webhook_event (
    idempotency_key text PRIMARY KEY,
    recu_le         timestamptz NOT NULL DEFAULT now(),
    evenement       text NOT NULL,
    client_id       text NOT NULL,
    lot_id          text,
    correlation_id  text
);

-- Journal d'audit : ajout seulement.
CREATE TABLE audit_log (
    audit_id  bigserial PRIMARY KEY,
    cree_le   timestamptz NOT NULL DEFAULT now(),
    user_id   text NOT NULL,
    client_id text NOT NULL,
    action    text NOT NULL,
    objet     text NOT NULL,
    detail    jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE FUNCTION audit_log_immuable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log est en ajout seul : modification interdite';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_log_no_change
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_immuable();
