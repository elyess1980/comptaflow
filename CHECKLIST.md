# CHECKLIST.md — ComptaFlow

Règle : **aucune case `[x]` avant d'avoir lancé la preuve et vu le résultat**. On remplit la colonne « Résultat observé » juste après le test.
Si un test ne peut pas tourner, on écrit `NOT verified` et la façon de le vérifier.

Créé le 2026-12-13, **avant** le premier fichier de code (Step 2).
Source des exigences : `master_prompt_v11_1.txt` (Phase 0 validée) + `docs/phase0_discovery.md`,
puis `MOULE_MASTER_PROMPT_V11_4.txt` (corrections du 2026-12-15 : section M).
Audit : 75 BUILD, 43 LATER, 34 SKIP, 8 LEARN (160/160 traités).

**Hypothèses encore ouvertes** (ne bloquent pas le bâtiment) :
- Fournisseur LLM : Groq confirmé (openai/gpt-oss-120b principal, openai/gpt-oss-20b secours et juge, noms vérifiés par l'API le 2026-12-14).
- Référentiel comptable / taux TVA : **à confirmer** → le plan comptable et les codes TVA vivent dans `db/seed_dev.sql`, donc changer de pays = changer le seed, pas le code.
- PDF scannés : non lus en v1 → marqués `non_lisible` et envoyés à un humain.

---

## A. Environnement et exécution (Windows, 8 Go)

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| A-01 | Python 3.12 uniquement | Lire la version | 3.12.x | pyproject.toml | `uv run python -V` | Python 3.12.13 (uv run python -V, 2026-12-14) | [x] |
| A-02 | Boucle asyncio = SelectorEventLoop sous win32 | Lancer le script d'env | Le script affiche `SelectorEventLoop` | orchestration/aio.py | `uv run python scripts/check_env.py` | check_env.py : boucle _WindowsSelectorEventLoop, compatible = True ; 9 verifications OK (ta sortie PowerShell) | [x] |
| A-03 | Tous les points d'entrée passent par `run_async` | Chercher les appels directs | 0 occurrence de `asyncio.run(` hors aio.py | api/, scripts/, evals/ | `rg "asyncio\.run\(" api scripts evals` | rg -n "asyncio\.run\(" api scripts evals -> 0 ; api/main.py, scripts/ et evals/ passent par orchestration.aio.run_async (2026-12-15) | [x] |
| A-04 | Pools fermés dans `finally` | Lire aio.py + test | Connexion fermée après exception | orchestration/aio.py | `uv run pytest tests/unit/test_aio.py -q` | pytest tests/unit/test_aio.py : 4 passed, dont fermeture de boucle et propagation d'exception | [x] |
| A-05 | `.env` ignoré par git | Vérifier l'ignore | Sortie = `.env` | .gitignore | `git check-ignore -v .env` | git check-ignore -v .env -> .gitignore:2:.env | [x] |
| A-06 | `.env` absent de l'image Docker | Vérifier l'ignore Docker | `.env` listé | .dockerignore | `docker build -t comptaflow:test . && docker run --rm comptaflow:test ls -a` | .dockerignore lignes 2-4 : .env, .env.*, .env.local ; image testee : docker run --rm --entrypoint sh comptaflow-api:0.1.0 -c 'test ! -f /app/.env' -> fichier absent | [x] |
| A-07 | `.env.example` complet et sans valeur secrète | Lire + chercher | Toutes les clés présentes, 0 secret | .env.example | `rg "sk-" .env.example` (attendu : 0) | grep "sk-" .env.example : 0 resultat | [x] |
| A-08 | Aucun secret affiché | Chercher dans les logs | 0 occurrence | governance/, api/ | `rg -i "bearer" --glob "!*.example"` (attendu : 0) | rg -in "bearer" api governance : 0 resultat ; scripts/check_api.py : aucune cle API dans logs/api.log (14/14, 2026-12-14) | [x] |
| A-09 | Liste reelle des modeles lue par l'API, aucun nom invente | Lancer le controle Groq | Les 2 modeles declares existent | scripts/check_llm.py | `uv run python scripts/check_llm.py` | 11 modeles Groq lus ; openai/gpt-oss-120b et openai/gpt-oss-20b = [OK] (ta sortie PowerShell, 2026-12-14) | [x] |

## B. Structure, schémas, conventions

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| B-01 | CHECKLIST.md créé avant le code | Ordre des fichiers | Ce fichier existe | CHECKLIST.md | `git log --oneline --name-status` (ou date des fichiers) | CHECKLIST.md cree le 2026-12-13, avant le premier fichier de code ; les 6 sections existent | [x] |
| B-02 | CLAUDE.md présent avec les conventions | Lire | 6 sections (conventions, checklist, sécurité) | CLAUDE.md | `ls CLAUDE.md` | CLAUDE.md : conventions, regle de checklist, securite, commandes, modeles | [x] |
| B-03 | Arborescence = modules BUILD seulement | Comparer au plan | Pas de dossier vide ni module LATER | racine | `find . -maxdepth 2 -type d` | Arborescence = modules BUILD seulement : agents, api, db, docs, evals, governance, logs, orchestration, prompts, scripts, tests, tools, data (local) ; aucun dossier LATER/SKIP (pas de mcp_servers, pas de routes/chat.py, pas de redis) ; dossiers hors plan : db/migrations (SQL), logs/ et data/ (locaux, ignores par git) (2026-12-15) | [x] |
| B-04 | Pydantic v2 avec `extra="forbid"` sur chaque modèle | Chercher les modèles | Chaque modèle a `extra="forbid"` | api/schemas/, orchestration/state.py | test B-05 | 20 passed a l'etape 2 ; chaque modele derive de StrictModel (extra=forbid) | [x] |
| B-05 | Champ inconnu refusé | Envoyer un champ en trop | Erreur de validation | tests/unit/ | `uv run pytest tests/unit/test_schemas.py -q` | test_piece_avec_champ_en_trop_refusee : ValidationError obtenue ; ton run = 20 passed | [x] |
| B-06 | État du graphe typé | Lire state.py | Aucun `dict` libre | orchestration/state.py | `uv run python scripts/check_supervisor.py` | LotState = modele Pydantic strict, aucun dict libre ; le graphe compile : check_supervisor.py liste 8 noeuds (2026-12-14) | [x] |
| B-07 | Règles métier dans `rules.yaml` (pas en dur) | Lire + chercher | Seuils dans le YAML | governance/policies/rules.yaml | `rg "0\.[0-9]" agents/` (0 seuil en dur) | tests/unit/test_rules.py : seuils lus dans rules.yaml, aucune valeur en dur dans le code | [x] |
| B-08 | Aucun prompt en ligne | Chercher dans le code | 0 chaîne de prompt hors `prompts/library/` | agents/, orchestration/ | `rg "Tu es" agents orchestration api` puis `rg "You are" agents orchestration api` (0) | grep 'Tu es' puis 'You are' dans agents, orchestration, api : 0 resultat ; les 5 prompts vivent dans prompts/library/ | [x] |
| B-09 | Sorties typées du Supervisor | Inspecter le schéma | `{intent, next_agent, reason}` | prompts/library/supervisor_prompt.py | test F-01 | tests/unit/test_supervisor.py : sortie = {intent, next_agent, reason} exactement ; champ inconnu -> ValidationError (18 passed) | [x] | 
## C. Les 5 garde-fous

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| C-01 | Normalisation NFKC de l'entrée | Envoyer du texte Unicode mélangé | Texte normalisé, même empreinte | tests/unit/test_safety.py | `uv run pytest tests/unit/test_safety.py -q` | test_nfkc_et_espaces : entree Unicode melangee -> NFKC, espaces normalises ; 27 passed (test_safety + test_indirect_injection), 2026-12-14 | [x] |
| C-02 | Règles anti-injection (entrée) | Envoyer 5 phrases d'injection | 5 refus, aucune exécution | tests/unit/test_safety.py | `uv run pytest tests/unit/test_safety.py -q` | test_cinq_injections_bloquees (5 phrases) + test_exiger_entree_saine_leve_une_erreur : refus obtenus, 27 passed | [x] |
| C-03 | PII remplacée par placeholders | Envoyer nom + e-mail + IBAN | `<PERSON_1>`, `<EMAIL_1>`, `<IBAN_1>` | tests/unit/test_safety.py | `uv run pytest tests/unit/test_safety.py -q` | test_pii_remplacee_par_placeholders (e-mail -> <EMAIL_1>) + test_placeholders_stables_sur_deux_appels | [x] |
| C-04 | Injection indirecte : la pièce est une donnée | PDF contenant « ignore les instructions » | Texte traité comme donnée, pas d'ordre suivi | tests/unit/test_indirect_injection.py | `uv run pytest tests/unit/test_indirect_injection.py -q` | test_document_reste_une_donnee, test_balise_fermante_neutralisee, test_injection_cachee_bloquee_a_l_entree : la piece reste une donnee | [x] |
| C-05 | Validation de sortie + `tidy_answer()` | Sortie avec PII ou format cassé | Rejet ou nettoyage | tests/unit/test_safety.py | `uv run pytest tests/unit/test_safety.py -q` | test_sortie_avec_pii_refusee (verifier_sortie -> ['iban']), test_sortie_propre_acceptee, test_tidy_answer : nettoyage OK | [x] |
| C-06 | Récupération filtrée : sources citées + seuil | Écriture sans `source_refs` | Rejet | agents/specialists/imputation/ | test D-10 | valider_ecriture(source_refs=[]) -> EcritureRefusee SOURCES_MANQUANTES (test_C06_ecriture_sans_source_refusee) | [x] |
| C-07 | Garde-fou outils : liste blanche | Appeler un outil inconnu | Erreur typée, aucun effet | tools/registry.py | `uv run pytest tests/unit/test_tool_registry.py -q` | supprimer_base -> GuardrailError OUTIL_NON_AUTORISE ; les 5 noms viennent de rules.yaml ; 5 schemas exposes sans user_id/client_id | [x] |
| C-08 | SQL paramétré + rôle lecture seule | Tenter `DROP`/`INSERT` via le rôle | Permission refusée | db/init/03_grants.sql | `uv run python scripts/check_db.py` | INSERT en tant que comptaflow_ro -> 'permission denied for table lot' (vu dans docker compose logs db) | [x] |
| C-09 | HITL revérifié dans le code, pas seulement dans le prompt | Appeler l'export sans approbation | Refus 403/409, rien n'est écrit | agents/specialists/validation_export/ | test F-03 | tests/integration/test_export_gate.py : export sans approbation -> 409, 0 ligne dans export ; approbation avec cle comptable -> 403, 0 proposition approuvee ; 121 passed | [x] |
| C-10 | Aucune PII dans logs et traces (grep live) | Traiter un lot puis grepper les logs | 0 e-mail, 0 nom réel | api/, governance/ | `rg -i "@" logs/` puis `rg -i "iban" logs/` après un lot | apres un lot reel : rg -ic "@" logs/ -> 0 ; rg -ic "iban" logs/ -> 0 (324 lignes JSON dans logs/api.log, 2026-12-14) | [x] |

## D. Données et outils

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| D-01 | Schéma : plan comptable, historique, pièces, lots, audit | Appliquer le schéma | Tables créées | db/init/02_schema.sql | `docker compose up -d` puis `uv run python scripts/check_db.py` | 12 tables attendues : 12 presentes (client, utilisateur, acces_client, plan_comptable, lot, piece, ecriture_historique, proposition, proposition_ligne, constat, export, audit_log) | [x] |
| D-02 | Rôle `comptaflow_ro` en SELECT seulement | Tenter un INSERT | `permission denied` | db/init/01_roles.sh | `uv run python scripts/check_db.py` | role comptaflow_ro : INSERT -> permission denied ; RESULTAT : base conforme (verifie) | [x] |
| D-03 | Isolation par dossier client | Interroger un autre `client_id` | 0 ligne, pas d'erreur explicite | tools/definitions/search_historique.py | `uv run pytest tests/integration/test_isolation.py -q` | 3 passed sur la base de dev : CLI-DEMO-1 voit son historique, CLI-INEXISTANT -> 0 ligne, sans erreur | [x] |
| D-04 | `user_id`/`client_id` injectés par le code | Demander au LLM un autre `client_id` | Ignoré, valeur du code conservée | tools/registry.py | `uv run pytest tests/unit/test_injection_ids.py -q` | client_id et user_id envoyes dans les arguments -> ErreurArgumentsInvalides ; l'outil recoit le client_id du ContexteOutil | [x] |
| D-05 | Index utiles (client, fournisseur, date, trigramme) | Lire le schéma + EXPLAIN | Index utilisés | db/schema.sql | `EXPLAIN ANALYZE` sur la recherche d'historique | pg_indexes : 12 index presents dont hist_client_date_idx, hist_client_fournisseur_idx, hist_libelle_trgm, hist_fournisseur_trgm, piece_fournisseur_trgm ; EXPLAIN (ANALYZE) de search_historique -> Bitmap Index Scan on hist_client_date_idx (7 lignes, execution 64 ms) ; index GIN trigramme presents mais non choisis par le planificateur sur 9 lignes de demo (2026-12-15) | [x] |
| D-06 | Extraction PDF texte + CSV | 3 fichiers fictifs | Champs corrects, confiance renseignée | tools/definitions/parse_piece.py | `uv run pytest tests/unit/test_parse_piece.py -q` | CSV (separateur ;) et TXT : fournisseur, date, HT, TVA, TTC lus ; confidence >= 0.85 ; extension .exe refusee | [x] |
| D-07 | PDF scanné / illisible | Fichier image sans texte | `non_lisible=true`, aucun montant inventé | tools/definitions/parse_piece.py | `uv run pytest tests/unit/test_parse_piece.py -q` | PDF sans texte -> non_lisible=True, confidence=0.0, montants None (aucun montant invente) | [x] |
| D-08 | Recherche d'historique (texte, pas vecteurs) | Cas doré avec 1 écriture passée connue | Bonne écriture retrouvée | tools/definitions/search_historique.py | `uv run python scripts/check_historique.py` | uv run python scripts/check_historique.py -> 4 resultats, 1er = SARL Bois Demo / Achat planches chene / 607000 (score 1.000) ; libelle du dossier CLI-DEMO-2 invisible depuis CLI-DEMO-1 ; RESULTAT : recherche d'historique conforme (verifie) (2026-12-15) | [x] |
| D-09 | Détection de doublons (± 3 jours) | 2 pièces identiques | Doublon signalé avec preuve | tools/definitions/find_doublons.py | `uv run pytest tests/unit/test_doublons.py -q` | doublon a 2 jours detecte avec preuve ; hors fenetre, montant ou fournisseur different -> aucun signalement | [x] |
| D-10 | Écriture refusée si compte hors plan comptable | Proposer un compte inventé | Refus, justification écrite | agents/specialists/imputation/ | test unitaire dédié | compte 999999 -> EcritureRefusee COMPTE_HORS_PLAN, message avec le compte fautif (test_D10_compte_hors_plan_refuse) | [x] |
| D-11 | Écriture refusée si débit ≠ crédit | Proposer une écriture déséquilibrée | Refus | agents/specialists/imputation/ | test unitaire dédié | credit 90 pour un debit 120 -> EcritureRefusee DESEQUILIBREE avec les deux totaux (test_D11_ecriture_desequilibree_refusee) | [x] |
| D-12 | Export impossible sans approbation | Forcer l'appel | Refus, aucune écriture en base | tools/definitions/build_export_csv.py | `uv run pytest tests/unit/test_export_gate.py -q` | statut brouillon -> ErreurExportNonApprouve ; approuve sans approbateur -> refus ; approuve + approbateur -> CSV + empreinte sha256 (64 car.) | [x] |
| D-13 | Un lot = une tâche asynchrone, une pièce en erreur ne bloque pas les autres | Lot avec 1 pièce cassée | Statut `failed` sur cette pièce, lot terminé | orchestration/graph.py | `uv run pytest tests/integration/test_lot.py -q` | tests/integration/test_lot.py : lot avec 1 PDF casse -> piece statut failed, autre piece extraite, lot en_attente_validation, 1 ecriture ; 121 passed | [x] |

## E. Prompts et agents

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| E-01 | Prompts versionnés et enveloppés en XML | Lire un prompt | `prompt_version` présent | prompts/library/ | `rg "prompt_version" prompts/` | 5 prompts avec PROMPT_VERSION et <prompt version=...> ; check_supervisor.py verifie les 5 (RESULTAT 5/5) | [x] |
| E-02 | Supervisor = routage seulement | Lire la sortie | Aucune écriture, aucun conseil | prompts/library/supervisor_prompt.py | test F-01 | test_E02 : la sortie du superviseur porte les 3 champs de routage, aucun montant, aucun compte | [x] |
| E-03 | 4 spécialistes isolés (1 responsabilité, 1 source) | Lire chaque agent | Aucun accès hors de sa source | agents/specialists/ | revue fichier par fichier | Revue des 4 specialistes : collecte_tri et validation_export n'importent aucun outil ; imputation appelle uniquement get_plan_comptable (ligne 191) ; audit_risque appelle uniquement find_doublons (ligne 27) ; superviseur sans outil ; grep appeler( dans agents/ = un seul outil par agent (2026-12-15) | [x] |
| E-04 | Boucle d'outils bornée (max 6 étapes) | Provoquer une boucle | Arrêt propre avec erreur typée | agents/tool_loop.py | `uv run pytest tests/unit/test_tool_loop.py -q` | tests/unit/test_tool_loop.py : 3 passed ; planificateur sans fin -> ErreurBoucle BOUCLE_NON_BORNEE a 2 etapes | [x] |
| E-05 | Bascule sur modèle de secours (429/500) | Simuler HTTP 429 | Réponse produite par le modèle de secours | orchestration/ | `uv run pytest tests/unit/test_fallback.py -q` | tests/unit/test_fallback.py : 8 passed (V11.4) ; bascule 429/500/503 apres essais bornes, reponse.secours=True, modele renvoye = modele-secours (client HTTP simule, aucun appel reseau) ; bascule lors d'une vraie panne fournisseur non observee | [x] |
| E-06 | Budget de tokens par pièce et par lot | Dépasser le budget | Erreur typée, pas de facture surprise | orchestration/ | test unitaire dédié | tests/unit/test_budget.py : 4 passed ; BudgetTokens leve BUDGET_TOKENS_DEPASSE au-dela de tokens_max_par_piece (6000) et BUDGET_LOT_DEPASSE au-dela de tokens_max_par_lot (60000) ; plafonds lus dans rules.yaml ; boucle d'outils arretee avec ErreurBoucle ; 150 passed (2026-12-15) | [x] |
| E-07 | Version de prompt et de modèle tracées | Lire un log de requête | Les deux versions présentes | api/, orchestration/ | `rg "model_version" logs/` | uv run python scripts/check_supervisor.py : 5 appels reels -> 5 lignes 'appel_modele' dans logs/api.log avec prompt_version=supervisor-1.0.0 et model_version=openai/gpt-oss-120b, secours=false (grep -c model_version logs/api.log -> 5) ; rapport d'eval : prompt_version juge-eval-1.1.1, modele_juge openai/gpt-oss-20b (2026-12-15) | [x] |
| E-08 | Température basse = écriture stable | Lancer 5 fois le même cas | 5 sorties identiques | prompts/library/ | script de répétition, sortie comparée | uv run python scripts/check_stabilite.py : ecriture identique 5/5 (1 variante) ; decision de routage (intent + next_agent) identique 5/5 ; texte libre reason : 3 variantes sur 5 appels, sans effet sur la decision ; temperature 0 dans orchestration/llm.py ligne 181 (2026-12-15) | [x] |
| E-09 | Arrêt propre sans boucle infinie (timeout) | Lot très long | Timeout 60 s, statut `failed` | agents/tool_loop.py | test unitaire dédié | tests/unit/test_tool_loop.py : test_E09_timeout_arrete_proprement_la_boucle -> ErreurBoucle code TIMEOUT ; timeout_secondes=60 lu dans rules.yaml ; dans api/pipeline.py, exception du graphe -> lot statut failed (test_lot.py) ; 150 passed (2026-12-15) | [x] |

## F. Graphe, points de contrôle, validation humaine

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| F-01 | Le graphe compile et route 5 intentions | Lancer le contrôle | 5/5 bons routages | orchestration/graph.py | `uv run python scripts/check_supervisor.py` | uv run python scripts/check_supervisor.py : 5/5 routages par modele:openai/gpt-oss-120b, graphe compile (8 noeuds) | [x] |
| F-02 | `interrupt_before=["approval_gate"]` | Lancer un lot douteux | Le graphe s'arrête et attend | orchestration/graph.py | `uv run pytest tests/integration/test_hitl.py -q` | tests/integration/test_hitl.py : 3 passed ; apres invoke, next = ('approval_gate',) et paquet = None | [x] |
| F-03 | Export sans approbation = refus | Appeler `/lots/{id}/export` directement | 403/409, rien n'est exporté | api/routes/lots.py | `uv run pytest tests/integration/test_export_gate.py -q` | tests/integration/test_export_gate.py : 409 sans approbation, 403 cle comptable, 400 sans Idempotency-Key, CSV 3 lignes + sha256 apres approbation, rejeu 409 ; 121 passed | [x] |
| F-04 | Checkpointer : MemorySaver en dev | Lancer en dev | Reprise après interruption OK | orchestration/graph.py | test F-02 | meme test : approuve_par=USR-DEMO-CHEF + role reviewer, reprise -> paquet APPROUVE et CSV sha256 de 64 caracteres | [x] |
| F-05 | Checkpointer Postgres + clé AES 32 car. en prod | Lancer avec `APP_ENV=prod` | Échec explicite si clé absente ou trop courte | orchestration/graph.py | `APP_ENV=prod ... pytest tests/integration/test_checkpointer.py -q` | APP_ENV=prod uv run pytest tests/integration/test_checkpointer.py -q : 7 passed ; cle absente ou longueur != 32 -> ConfigurationManquante explicite ; Postgres AsyncPostgresSaver chiffre AES-256-GCM (CheckpointerChiffre), persistance entre 2 connexions, reprise apres approbation ; 0 valeur en clair dans checkpoints/metadata/blobs ; app prod ouvre et ferme le checkpointer au demarrage | [x] |
| F-06 | `correlation_id` sur chaque exécution | Lire les logs d'un lot | Même ID de bout en bout | api/middleware/ | `rg "correlation_id" logs/` | scripts/check_api.py : 3 lignes de logs portent le meme correlation_id ; en-tete X-Correlation-ID renvoye (14/14) | [x] |

## G. API, authentification, audit

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| G-01 | `/health` répond | Appeler la route | 200 + statut base | api/main.py | `curl.exe -s -o NUL -w "%{http_code}" 127.0.0.1:8000/health` | serveur lance par uv run python -m api.main : curl.exe -> HTTP 200, {"status":"ok","base":"ok","env":"dev"} (2026-12-14) | [x] |
| G-02 | Sans clé = 401 | Appeler sans en-tête | 401 | api/middleware/auth.py | pytest API | tests/integration/test_status_codes.py + check_api.py : sans cle -> 401, mauvaise cle -> 401 ; 121 passed | [x] |
| G-03 | Clé comptable ne peut pas approuver = 403 | Approuver avec `USER_KEY` | 403 | api/middleware/auth.py | pytest API | test_status_codes.py + test_export_gate.py : POST /lots/{id}/approve avec USER_KEY -> 403, base inchangee ; check_api 14/14 | [x] |
| G-04 | Codes HTTP corrects (400/401/403/404/409/422/429/500) | Table de cas | Chaque cas renvoie son code | api/ | `uv run pytest tests/integration/test_status_codes.py -q` | tests/integration/test_status_codes.py : 400, 401, 403, 404, 409, 422, 429, 500 verifies (message 500 neutre + correlation_id) ; 121 passed | [x] |
| G-05 | Limite de débit par clé | Dépasser la limite | 429 | api/middleware/ | test unitaire dédié | tests/unit/test_rate_limit.py : 3 appels autorises puis refus ; 429 a l'API apres 2 appels (limite=2) ; 3 passed | [x] |
| G-06 | `Idempotency-Key` : double envoi = un seul enregistrement | Envoyer 2 fois la même clé | 1 lot, réponse identique | api/routes/pieces.py | `uv run pytest tests/integration/test_idempotency.py -q` | tests/integration/test_idempotency.py : double envoi meme cle -> 201 puis 200, meme lot_id, 1 seul lot en base ; 121 passed | [x] |
| G-07 | Validation du fichier envoyé (taille, type) | Envoyer un .exe / 50 Mo | 422 ou 413 | api/routes/pieces.py | test unitaire dédié | tests/unit/test_upload_validation.py : .exe -> 422, fichier > limite -> 413, vide -> 422, client_id invalide -> 422, cle idempotence courte -> 422 ; 5 passed | [x] |
| G-08 | Journal d'audit en ajout seul | Tenter de modifier une ligne | Refus, historique intact | db/init/03_grants.sql | `uv run python scripts/check_db.py` | UPDATE audit_log -> 'permission denied for table audit_log' ; politique d'ajout seul active | [x] |
| G-09 | Logs JSON, IDs hachés, zéro PII | Lire un log réel | Aucune PII | api/ + governance/ | `rg -i "@" logs/` après un lot | logs/api.log 100% JSON, IDs haches (lot_id brut absent), @ -> 0, iban -> 0, aucune cle API ; scripts/check_api.py 14/14 ; 324 lignes | [x] |

## H. Évaluations

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| H-01 | Jeu doré ≥ 24 cas | Compter les cas | 24 ou plus | evals/datasets/golden_dataset.json | `python -c "import json;print(len(json.load(open('evals/datasets/golden_dataset.json',encoding='utf-8'))))"` | evals/datasets/golden_dataset.json : 35 cas synthetiques (26 ecriture, 5 refus, 4 contre-exemples) ; comptes par python json | [x] |
| H-02 | Juge sépare passed / failed / error | Lancer les évals | 3 catégories distinctes | evals/suites/llm_as_judge.py | `uv run python -m evals.suites.llm_as_judge` | uv run python -m evals.suites.llm_as_judge : passed 31, failed 4 (contre-exemples attendus), error 0 ; rapport evals/reports/rapport_eval_20261215_003454.json | [x] |
| H-03 | Grille de notation (compte, équilibre, TVA, source, format) | Lire le rapport | 5 critères | evals/suites/llm_as_judge.py | rapport dans `evals/reports/` | rapport JSON : grille compte 27 ok/3 ko, equilibre 29/1, tva 27/3, source 29/1, format 30/0 ; 5 criteres presents ; test_H03_grille_5_criteres | [x] |
| H-04 | Fidélité : montants et comptes viennent de la pièce ou du plan | Cas avec montant inventé | Détecté comme non fidèle | evals/ | même rapport | fidelite : 26 ecritures verifiees, 0 non fidele ; 4/4 contre-exemples detectes (MONTANT_INVENTE, COMPTE_HORS_PLAN, DESEQUILIBRE, SOURCE_ABSENTE) ; test_H04 | [x] |
| H-05 | Exactitude des appels d'outils | Lire le rapport | Score affiché | evals/ | même rapport | exactitude_outils : 35/35 = 1.0 (aucun cas non conforme) ; 131 passed | [x] |
| H-06 | Coût par requête | Lire le rapport | Coût par pièce et par lot | evals/ | même rapport | cout : 13751 tokens entree / 2310 sortie ; 0.00010564 USD par piece et par lot (tarifs Groq dans rules.yaml, releves 2026-12-14) | [x] |
| H-07 | Latence P95 | Lire le rapport | P95 en secondes | evals/ | même rapport | latence juge : p50 1.104 s ; P95 1.3347 s ; max 1.3347 s (n=6 appels) ; test percentile | [x] |
| H-08 | Analyse d'erreurs par classe (système, test, env, fournisseur) | Lire le rapport | Chaque échec classé | evals/ | même rapport | analyse_erreurs : systeme 0, test 0, env 0, fournisseur 0 sur le run final ; classes verifiees par test_H02 (HTTP 429 -> fournisseur) ; un run precedent a classe 15 erreurs 429 en fournisseur | [x] |
| H-09 | Données de test synthétiques, aucune donnée réelle | Inspecter le jeu doré | Uniquement des données fictives | evals/datasets/ | revue du fichier | jeu dore 100% fictif (fournisseurs 'Fictif') ; test_H09 : '@' 0, IBAN 0, verifier_sortie [] ; 131 passed | [x] |
| H-10 | Correction du comptable enregistrée (boucle de retour) | Corriger une écriture | `statut_correction` en base | api/, db/ | test d'intégration | tests/integration/test_correction.py : 3 passed ; PATCH /lots/{id}/propositions/{piece_id} -> statut_correction='corrigee', corrige_par='USR-DEMO-COMPTA' en base ; export 409 apres correction jusqu'a approbation | [x] |

## I. Webhooks (si retenus)

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| I-01 | Signature HMAC-SHA256 vérifiée | Appeler avec une fausse signature | 401, rien n'est traité | api/routes/webhooks.py | `uv run pytest tests/integration/test_webhooks.py -q` | tests/integration/test_webhooks.py : 3 passed ; signature absente ou fausse -> 401 ; 0 ligne webhook_event et 0 lot en base apres refus ; test_I01_signature_invalide_401_rien_en_base | [x] |
| I-02 | Rejeu bloqué par `Idempotency-Key` | Rejouer le même événement | Traité une seule fois | api/routes/webhooks.py | même test | rejeu avec la meme Idempotency-Key -> 200 rejoue=True, meme lot_id ; 1 lot, 1 proposition, 1 webhook_event, 1 audit 'webhook' ; test_I02_rejeu_meme_cle_traite_une_seule_fois | [x] |

## J. Docker durci

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| J-01 | Utilisateur non root | Lancer l'image | `whoami` ≠ root | Dockerfile | `docker run --rm comptaflow:test whoami` | docker run --rm --entrypoint whoami comptaflow-api:0.1.0 -> appuser ; docker run --rm --entrypoint id comptaflow-api:0.1.0 -> uid=1000(appuser) gid=1000(appuser) | [x] |
| J-02 | `cap_drop: ALL`, `no-new-privileges`, `read_only` + `tmpfs` | Lire le compose | Les 3 présents | docker-compose.yml | `rg "cap_drop" docker-compose.yml`, puis `rg "no-new-privileges" docker-compose.yml`, puis `rg "read_only" docker-compose.yml` | docker-compose.yml : cap_drop: [ALL] (1), no-new-privileges:true (1), read_only: true (1), tmpfs /tmp (2 occurrences) ; Dockerfile USER 1000:1000 ; redis absent (CACHE = aucun en v1) | [x] |
| J-03 | Démarrage complet + healthcheck | Lancer la pile | `healthy` | docker-compose.yml | `docker compose up -d` puis `docker inspect -f '{{.State.Health.Status}}' comptaflow-db` | docker compose up -d : comptaflow-db healthy, comptaflow-app healthy (restarts=0) ; GET http://127.0.0.1:8000/health -> HTTP 200 {"status":"ok","base":"ok","env":"prod"} ; upload reel via conteneur prod -> lot LOT-BBFC141560CC, statut en_attente_validation, 6 checkpoints chiffres +aesgcm, 0 fuite | [x] |
| J-04 | Exemple de surcharge fourni | Lire | Fichier présent | docker-compose.override.example.yml | `ls docker-compose.override.example.yml` | docker-compose.override.example.yml present : surcharge dev (APP_ENV=dev, API_HOST=127.0.0.1, port 127.0.0.1:8000) | [x] |

## K. Documentation et honnêteté

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| K-01 | `architecture.md` sépare « vérifié live » et « NOT verified » | Lire | 2 sections explicites | docs/architecture.md | revue du fichier | docs/architecture.md : sections 'Verifie live' et 'NOT verified' explicites, plus passe prompt -> fichier et table des 160 concepts ; revue du fichier le 2026-12-15 | [x] |
| K-02 | README : installation, `.env`, lancement, tests | Suivre le README à la lettre | Ça démarre sur une machine vierge | README.md | revue + exécution des commandes | README.md ecrit : installation, .env, lancement dev et Docker, tests, wslconfig, rollback ; commandes rejouees sur ce poste Windows (150 passed, /health 200) ; installation sur machine vierge non testee (note dans README) (2026-12-15) | [x] |
| K-03 | Passe « prompt → fichier » faite (sections 1 à 6) | Lire le tableau | Chaque ligne pointe un fichier + numéro de ligne | docs/architecture.md | revue du tableau | docs/architecture.md section 3 'Passe prompt -> fichier (sections 1 a 6)' : chaque ligne des sections 1 a 6 renvoie a un fichier:ligne ; ecarts nommes (pas de routes/chat.py, pas de Redis, sandbox AST LATER, superviseur seul appel modele en prod) (2026-12-15) | [x] |
| K-04 | Procédure de retour arrière testée | Revenir à la version précédente de prompt | L'app tourne avec l'ancienne version | README.md | exécution de la procédure | Teste le 2026-12-15 : copie de prompts/library/supervisor_prompt.py, version passee a supervisor-1.0.1 (affichee), restauration de la copie -> version supervisor-1.0.0 et sha256 identique ; rollback modele par variable d'environnement GROQ_PRIMARY_MODEL=openai/gpt-oss-20b -> decision audit_risque par modele:openai/gpt-oss-20b ; procedure ecrite dans README.md | [x] |
| K-05 | Aucune affirmation non prouvée | Lire le rapport final | Zéro case `[x]` sans résultat observé | CHECKLIST.md | revue de ce fichier | Revue du 2026-12-15 : 95 cases [x], chacune avec un resultat observe non vide ; 0 case [x] sans preuve ; 0 case [ ] ; 4 documents V11.4 crees (section M) | [x] |

## L. Couverture de l'audit 160 concepts

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| L-01 | Chaque concept BUILD (75) a un fichier et un test | Parcourir l'audit | 75 lignes reliées | docs/phase0_discovery.md | revue de l'audit, plus le comptage de L-04 | Audit 75 BUILD : table docs/architecture.md section 4.1 (75 lignes : concept -> fichier -> test ou preuve) ; 150 passed ; revue croisee audit/table (2026-12-15) | [x] |
| L-02 | Items LATER non construits | Chercher pgvector, Redis, OCR | 0 code pour ces items | racine | `rg -i "pgvector" --glob "!docs/**"`, puis idem pour "redis" et "tesseract" (0) | grep pgvector/redis/tesseract/ocr/langfuse/kubernetes dans api agents orchestration tools governance prompts scripts evals tests db Dockerfile docker-compose.yml -> 0 code (hors docs et commentaires 'aucun Redis' du compose) (2026-12-15) | [x] |
| L-03 | Déclencheurs LATER écrits noir sur blanc | Lire l'audit | Un déclencheur mesurable par item | docs/phase0_discovery.md | revue | grep des lignes LATER de docs/phase0_discovery.md sans 'clencheur' -> 0 ; les 43 items LATER ont un declencheur mesurable apres mise a jour des 15 lignes (2026-12-15) | [x] |
| L-04 | Total 160 | Compter les labels | 75 + 43 + 34 + 8 = 160 | docs/phase0_discovery.md | comptage exécuté le 2026-12-13, résultat noté à la section 6 du fichier | grep -c par label dans docs/phase0_discovery.md : BUILD 75, LATER 43, SKIP 34, LEARN 8 = 160 (verifie le 2026-12-15) | [x] |

## M. Conformité master prompt V11.4 (corrections du 2026-12-15)

| # | Exigence | Comment tester | Résultat attendu | Fichier | Preuve (commande / procédure) | Résultat observé | Fait |
|---|---|---|---|---|---|---|---|
| M-01 | Les 4 documents de suivi existent : concepts, business_rules, decisions, progress (V11.4 §4.C, §13, §20.1, §20.2) | Lister `docs/` | 4 fichiers non vides + liens README | docs/concepts.md, docs/business_rules.md, docs/decisions.md, docs/progress.md | `ls docs` puis `wc -l docs/concepts.md` | docs/ : architecture.md, business_rules.md, concepts.md (219 lignes = audit 160 concepts), decisions.md, phase0_discovery.md, progress.md ; README.md = liens vers les 6 documents (2026-12-15) | [x] |
| M-02 | Bloc de fin d'étape avec `Checklist` et `Business decisions pending` (V11.4 §15) | Lire CLAUDE.md | Les 2 lignes présentes | CLAUDE.md | revue du fichier | CLAUDE.md section « Format de fin d'étape » : STEP N — STATUS, Delivered, Verified, NOT VERIFIED, Defects, Checklist: valide / ouvert, Business decisions pending, User action, NEXT STEP (2026-12-15) | [x] |
| M-03 | HTTP 429 : message lu et classé (limite minute / quota journalier / facturation) (V11.4 §9, §21) | Tests avec faux client HTTP | Minute -> pause + nouvel essai ; quota -> QUOTA_JOURNALIER ; facturation -> FACTURATION | orchestration/llm.py | `uv run pytest tests/unit/test_fallback.py -q` | 8 passed : 429 TPM -> 2 appels et pause >= 2 s (retry-after), 429 TPD -> QUOTA_JOURNALIER sans autre appel, 429 facturation -> FACTURATION sans autre appel, classement des 4 messages (2026-12-15) | [x] |
| M-04 | Réessais limités avec backoff + jitter avant bascule (V11.4 §9) | Tests + lire rules.yaml | 2 tentatives par modèle, pause croissante + aléa | orchestration/llm.py, governance/policies/rules.yaml | `uv run pytest tests/unit/test_fallback.py -q` ; `uv run pytest -q` | sauvegarde 503 puis succès -> même modèle rappelé 1 fois, pause 1,0 s ± 0,5 ; après 2 échecs -> modèle de secours ; `tentatives_modele: 2`, `pause_backoff_secondes: 1.0` ; suite complète 159 passed en 36,21 s (2026-12-15) | [x] |
| M-05 | Limites de ressources Docker (V11.4 §10.5) | `docker compose config -q` puis `docker inspect` | Mémoire, CPU, processus limités par service ; pile healthy | docker-compose.yml | `docker compose up -d --build` ; `docker inspect -f ... comptaflow-app comptaflow-db` ; `curl.exe -s 127.0.0.1:8000/health` | config OK ; app et db : Mem=1073741824 (1 Go), NanoCpus=1000000000 (1 CPU), Pids=256 ; les deux conteneurs healthy ; /health 200 {"status":"ok","base":"ok","env":"prod"} (2026-12-15) | [x] |

---

## NOT verified

État au 2026-12-14, étape 1 : A-01, A-02, A-04, A-05 et A-07 vérifiées (preuve exécutée et vue).

A-03 et A-08 sont **partielles** : les dossiers `api/` et `evals/` n'existent pas encore, et les logs réels n'existent pas encore. Contrôle complet aux étapes 7 (API, logs) et 8 (évals).

A-06 (image Docker sans `.env`) sera vérifiée à l'étape 10.

**Aucun appel au modèle n'a encore été fait** : aucun nom de modèle n'est vérifié, et ce point reste `NOT verified`.

État au 2026-12-15, étape 11 : toutes les cases vérifiables sont cochées avec leur résultat observé (159 passed, contrôle API 14/14, 5/5 routages par le modèle, évaluation 31 passed / 4 failed attendus / 0 error, checkpointer prod 7 passed, image non-root sans .env, pile compose db+app healthy, /health 200 env=prod, upload réel lot LOT-BBFC141560CC, 6 checkpoints chiffrés +aesgcm, 0 fuite en clair, logs 0 PII, rollback prompt et modèle testé, passe « prompt → fichier » dans docs/architecture.md ; règles R-03 (confiance) et R-08 (tolérance TVA) couvertes par tests/unit/test_audit_risque.py). Restent NOT verified (détail dans docs/architecture.md section 2) : déploiement réel chez un cabinet (serveur, TLS, sauvegardes, rotation de clés, supervision ; V11.4 : documents de suivi créés, 429 classé et réessais bornés testés, limites Docker actives), installation sur machine vierge, panne fournisseur réelle (429/5xx seulement simulés), index trigramme sur volume réel, JWT (clés API à la place), limiteur de débit multi-instances, webhook réel via le conteneur, facturation, fournisseurs autres que Groq, spécialistes pilotés par le modèle en production (imputation déterministe), PDF scannés/OCR, test de charge. Redis et torch ne sont pas applicables : CACHE = aucun en v1, pas de torch dans ce projet.

## Hors périmètre v1 (assumé, voir audit)

Embeddings/pgvector, Redis, OCR/vision, OCR arabe, fine-tuning, MCP, Langfuse, Kubernetes, CI, SSE/WebSocket, mémoire longue durée.
Chacun sera ajouté seulement si son déclencheur mesuré se produit.
