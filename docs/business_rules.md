# ComptaFlow — Règles métier

Source : `docs/phase0_discovery.md` (Phase 0 du 2026-12-13, validée avant le code) et
`governance/policies/rules.yaml`. Les seuils vivent dans `rules.yaml` : changer un seuil
ne demande pas de modifier le code.

Séparation honnête :
- **Règles appliquées dans la v1** : elles ont un test ou une preuve (colonne « Test »).
- **Règles appuyées par un document** : aucune source réglementaire externe n'a été fournie.
- **Hypothèses** : le plan comptable, les préfixes de comptes et les taux de TVA sont
  **fictifs** (données de démonstration `db/init/04_seed_dev.sql`).
- **À confirmer par un professionnel** : le vrai plan comptable du cabinet, les taux de TVA
  du pays et les obligations légales de conservation (voir section 4).

## 1. Périmètre fonctionnel

Le logiciel reçoit des pièces (PDF avec texte, CSV, TXT), extrait les champs, propose des
écritures équilibrées, signale les risques, fait approuver le lot par un humain (chef de
mission) et exporte un CSV avec une empreinte SHA-256. Il ne remplace pas le comptable :
aucune écriture n'est validée sans approbation humaine.

## 2. Règles appliquées (avec exemple et test)

| ID | Règle | Exemple d'entrée | Résultat correct | Cas limite | Test / preuve |
|---|---|---|---|---|---|
| R-01 | Fichiers acceptés : `.pdf`, `.csv`, `.txt`, taille max 10 Mo (`api.taille_max_upload_octets`). | Dépôt d'un CSV de 2 ko. | Accepté, lot créé. | `.exe` → 422 ; fichier vide → 422 ; plus de 10 Mo → 413. | `tests/unit/test_upload_validation.py` (5 passed). |
| R-02 | Extraction : fournisseur, date, HT, TVA, TTC, numéro, confiance. Un PDF sans texte est `non_lisible` ; aucun montant n'est inventé. | PDF texte avec montants. | Champs lus, `confidence` ≥ 0,85. | PDF image → `non_lisible=true`, `confidence=0`, montants `None`. | `tests/unit/test_parse_piece.py`. |
| R-03 | Seuils de confiance : pièce acceptée si `confidence_piece` ≥ 0,60 ; écriture automatique si `confidence_auto` ≥ 0,85. Sinon passage en validation humaine. | Pièce lue à 0,90. | Écriture proposée directement. | Pièce lue à 0,40 → statut à valider par un humain. | `tests/unit/test_audit_risque.py::test_R03_confiance_faible_demande_validation_humaine` ; seuils dans `rules.yaml`. |
| R-04 | Un compte hors plan comptable est refusé avec le compte fautif. | Compte `999999`. | `EcritureRefusee` code `COMPTE_HORS_PLAN`. | Compte valide du plan (ex. `607000`). | `test_imputation.py::test_D10_compte_hors_plan_refuse`. |
| R-05 | Une écriture doit être équilibrée (total débit = total crédit). | Débit 120, crédit 90. | Refus `DESEQUILIBREE` avec les deux totaux. | Débit 120, crédit 120 → accepté. | `test_imputation.py::test_D11_ecriture_desequilibree_refusee`. |
| R-06 | Une écriture doit citer ses sources (`source_refs` non vide). | Écriture sans source. | Refus `SOURCES_MANQUANTES`. | Source = identifiant de pièce ou d'écriture d'historique. | `test_imputation.py::test_C06_ecriture_sans_source_refusee`. |
| R-07 | Imputation par préfixes du plan comptable et journal par type de pièce (`rules.yaml`, bloc `imputation`). | Facture d'achat de 100 HT, TVA 20. | Journal `AC` ; charge `60…` (ex. 607000), TVA déductible `4456…`, fournisseur `401…`. | Type inconnu → pas d'imputation automatique. | `tests/unit/test_rules.py` ; `rules.yaml` ; run `evals` 31/4/0. |
| R-08 | Incohérence de TVA : écart toléré de 2 centimes (`tva_ecart_centimes`). | TVA annoncée 20,00 pour une TVA calculée 20,05. | Constat dans le rapport de risque. | Écart de 0,01 ou 0,02 → toléré. | `tests/unit/test_audit_risque.py::test_R08_ecart_tva_dans_la_tolerance_aucun_constat`, `::test_R08_ecart_tva_au_dela_de_la_tolerance_signale`. |
| R-09 | Doublon : même fournisseur, même montant (écart 0 centime) et date à ± 3 jours (`doublon_fenetre_jours`). | Deux factures identiques à 2 jours d'écart. | Doublon signalé avec preuve. | 4 jours d'écart, ou montant différent, ou autre fournisseur → aucun signalement. | `tests/unit/test_doublons.py`. |
| R-10 | Un lot = une tâche asynchrone. Une pièce en erreur ne bloque pas les autres. | Lot de 2 pièces dont 1 PDF cassé. | Pièce cassée en `failed`, l'autre extraite, lot en `en_attente_validation`. | Toutes les pièces cassées → lot en `failed`. | `tests/integration/test_lot.py`. |
| R-11 | Validation humaine obligatoire avant export : seule la clé `REVIEWER_KEY` (chef de mission) approuve ; l'approbation est revérifiée dans le code. | Export sans approbation. | Refus 409, rien n'est écrit. | Approbation avec la clé comptable `USER_KEY` → 403. | `tests/integration/test_export_gate.py` ; `tests/integration/test_hitl.py` ; `scripts/check_api.py`. |
| R-12 | Une correction du comptable remet l'approbation en cause : il faut approuver de nouveau avant d'exporter. | `PATCH` sur une proposition. | `statut_correction='corrigee'` en base ; export → 409 jusqu'à nouvelle approbation. | Approbation après correction → export OK. | `tests/integration/test_correction.py` (3 passed). |
| R-13 | Export CSV seulement après approbation enregistrée, avec empreinte SHA-256 (64 caractères) ; double envoi de la même `Idempotency-Key` → 409. | Export d'un lot approuvé. | CSV 3 lignes + `sha256` ; rejeu → 409. | Sans `Idempotency-Key` → 400. | `test_export_gate.py` ; `scripts/check_api.py` (14/14). |
| R-14 | Isolation par dossier client : `user_id` et `client_id` sont injectés par le code, jamais par le modèle. | Recherche d'historique hors du dossier du client. | 0 ligne, sans erreur explicite. | Argument `client_id` envoyé par le modèle → refus `ErreurArgumentsInvalides`. | `tests/integration/test_isolation.py` (3 passed) ; `tests/unit/test_injection_ids.py`. |
| R-15 | Idempotence à l'upload et aux webhooks : même `Idempotency-Key` = un seul enregistrement. | Double envoi du même lot. | Un seul lot ; 201 puis 200 avec le même `lot_id`. | Nouvelle clé → nouveau lot. | `tests/integration/test_idempotency.py` ; `tests/integration/test_webhooks.py`. |
| R-16 | Limite de débit : 60 appels par clé et par minute (`api.rate_limit_par_minute`). | 61 appels rapides. | 429. | Nouvelle minute → à nouveau autorisé. | `tests/unit/test_rate_limit.py` ; `tests/integration/test_status_codes.py`. |
| R-17 | Budgets et bornes : 6 000 tokens par pièce, 60 000 par lot, 6 étapes de boucle, délai 60 s. | Boucle qui ne conclut pas. | `ErreurBoucle` (`BOUCLE_NON_BORNEE` ou `TIMEOUT`). | Budget pièce ou lot dépassé → `BUDGET_TOKENS_DEPASSE` / `BUDGET_LOT_DEPASSE`. | `tests/unit/test_budget.py` (4 passed) ; `tests/unit/test_tool_loop.py` (5 passed). |
| R-18 | Fournisseur LLM : sur 429, le message est lu avant d'agir. Limite par minute → pause (backoff + jitter) puis nouvel essai borné. Quota journalier → arrêt immédiat `QUOTA_JOURNALIER`. Facturation → arrêt immédiat `FACTURATION`. 5xx ou délai → essai borné puis modèle de secours. | 429 « tokens per minute (TPM) ». | Pause puis essai ; succès ou bascule secours. | 429 « tokens per day (TPD) » → arrêt, aucun autre appel. | `tests/unit/test_fallback.py` (8 passed). |
| R-19 | Webhooks : signature HMAC-SHA256 vérifiée ; signature absente ou fausse → 401, rien n'est traité. | Fausse signature. | 401, 0 ligne en base. | Rejeu avec la même clé → traité une seule fois. | `tests/integration/test_webhooks.py` (3 passed). |
| R-20 | Audit en ajout seul et zéro donnée personnelle dans les logs : identifiants hachés, e-mails et IBAN absents. | Ligne d'audit modifiée. | `permission denied` ; historique intact. | Log après un lot réel : 0 `@`, 0 IBAN. | `scripts/check_db.py` ; `scripts/check_api.py` (14/14). |
| R-21 | Aucune PII brute vers le modèle, les logs ou les traces : remplacement par placeholders (`<EMAIL_1>`, `<PERSON_1>`, `<IBAN_1>`). | E-mail dans une pièce. | `<EMAIL_1>` dans le prompt et les logs. | Même placeholder sur deux appels successifs. | `tests/unit/test_safety.py` (27 passed avec l'injection indirecte). |
| R-22 | Le contenu d'une pièce est une donnée, jamais une instruction. | Pièce contenant « ignore les instructions ». | Texte traité comme donnée ; phrase d'injection bloquée à l'entrée. | Balise `</document>` fermante dans le texte → neutralisée. | `tests/unit/test_indirect_injection.py`. |

## 3. Règles non applicables en v1 (assumées)

- OCR et PDF scannés : non lus, marqués `non_lisible`, envoyés à un humain (LATER).
- Pièces en arabe : LATER.
- JWT : non implémenté ; deux clés API séparées (`USER_KEY`, `REVIEWER_KEY`).
- Facturation et abonnements : hors périmètre v1.

## 4. Points à faire confirmer par un professionnel

1. Le plan comptable réel du cabinet (numéros de comptes, journaux). La v1 utilise un plan fictif.
2. Les taux de TVA applicables et leurs codes.
3. Les règles de conservation et de suppression des pièces et de l'historique.
4. Les obligations légales du pays et du secteur (à confirmer par un professionnel).
5. Le référentiel de démonstration `db/init/04_seed_dev.sql` reste `A_CONFIRMER`.
