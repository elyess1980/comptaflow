-- Donnees de DEMONSTRATION uniquement. Aucune donnee reelle de cabinet.
INSERT INTO client (client_id, nom, referentiel, devise) VALUES
    ('CLI-DEMO-1', 'Dossier Demo Un (fictif)', 'A_CONFIRMER', 'EUR'),
    ('CLI-DEMO-2', 'Dossier Demo Deux (fictif)', 'A_CONFIRMER', 'EUR');

INSERT INTO utilisateur (user_id, code, role) VALUES
    ('USR-DEMO-COMPTA', 'comptable.demo', 'comptable'),
    ('USR-DEMO-CHEF', 'chef.demo', 'chef_mission');

-- Le comptable voit le dossier 1. Le chef de mission voit les deux.
INSERT INTO acces_client (user_id, client_id) VALUES
    ('USR-DEMO-COMPTA', 'CLI-DEMO-1'),
    ('USR-DEMO-CHEF', 'CLI-DEMO-1'),
    ('USR-DEMO-CHEF', 'CLI-DEMO-2');

-- Plan comptable de demonstration. A remplacer par le plan du cabinet.
INSERT INTO plan_comptable (compte, libelle, type_compte, code_tva) VALUES
    ('401000', 'Fournisseurs', 'passif', NULL),
    ('411000', 'Clients', 'actif', NULL),
    ('512000', 'Banque', 'actif', NULL),
    ('606000', 'Achats non stockes de matieres', 'charge', NULL),
    ('606100', 'Fournitures d''entretien', 'charge', NULL),
    ('607000', 'Achats de marchandises', 'charge', NULL),
    ('613000', 'Locations', 'charge', NULL),
    ('626000', 'Frais postaux et telecommunications', 'charge', NULL),
    ('707000', 'Ventes de marchandises', 'produit', NULL),
    ('445660', 'TVA deductible sur achats', 'actif', NULL),
    ('445710', 'TVA collectee', 'passif', NULL);

-- Historique fictif du dossier 1, utilise pour l'imputation.
INSERT INTO ecriture_historique (client_id, date_ecriture, journal, fournisseur, libelle, compte, debit, credit, code_tva) VALUES
    ('CLI-DEMO-1', '2025-11-04', 'AC', 'SARL Bois Demo', 'Achat planches chene', '607000', 1200.00, 0, 'TVA20'),
    ('CLI-DEMO-1', '2025-11-04', 'AC', 'SARL Bois Demo', 'TVA achat planches chene', '445660', 240.00, 0, 'TVA20'),
    ('CLI-DEMO-1', '2025-11-04', 'AC', 'SARL Bois Demo', 'Facture F-2025-0912', '401000', 0, 1440.00, 'TVA20'),
    ('CLI-DEMO-1', '2025-12-02', 'AC', 'Transport Demo SA', 'Fret conteneur', '613000', 800.00, 0, 'TVA20'),
    ('CLI-DEMO-1', '2025-12-02', 'AC', 'Transport Demo SA', 'Facture T-8871', '401000', 0, 960.00, 'TVA20'),
    ('CLI-DEMO-1', '2025-12-15', 'VE', 'Client Demo SARL', 'Vente palette chene', '411000', 3000.00, 0, 'TVA20'),
    ('CLI-DEMO-1', '2025-12-15', 'VE', 'Client Demo SARL', 'Vente palette chene', '707000', 0, 3000.00, 'TVA20');

INSERT INTO ecriture_historique (client_id, date_ecriture, journal, fournisseur, libelle, compte, debit, credit, code_tva) VALUES
    ('CLI-DEMO-2', '2025-12-20', 'AC', 'Autre Fournisseur Fictif', 'Achat divers', '606000', 150.00, 0, 'TVA20'),
    ('CLI-DEMO-2', '2025-12-20', 'AC', 'Autre Fournisseur Fictif', 'Facture A-1', '401000', 0, 180.00, 'TVA20');

INSERT INTO audit_log (user_id, client_id, action, objet, detail) VALUES
    ('USR-DEMO-CHEF', 'CLI-DEMO-1', 'seed', 'base_dev', '{"note": "donnees fictives"}');
