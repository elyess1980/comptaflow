# ComptaFlow — Architecture et preuves

Document final (étape 11). Il sépare ce qui a été **vérifié live** de ce qui reste
**NOT verified**, donne la passe « prompt → fichier » demandée par le master prompt
(sections 1 à 6) et relie les 160 concepts de l'audit Phase 0 aux fichiers et aux tests.

Source des exigences : `master_prompt_v11_1.txt`, puis `MOULE_MASTER_PROMPT_V11_4.txt`
(corrections du 2026-12-15). Suivi ligne à ligne : `CHECKLIST.md`.
Documents de suivi V11.4 : `docs/concepts.md`, `docs/business_rules.md`,
`docs/decisions.md`, `docs/progress.md`.

---

## 1. Vérifié live (exécuté et observé)

Tout a été exécuté sur ce poste : Windows 11, PowerShell 5.1, Python 3.12, uv, Docker Desktop.

| # | Élément | Commande / procédure | Résultat observé |
|---|---|---|---|
| 1 | Suite de tests complète | `uv run pytest -q` | **159 passed** en 36,21 s (2026-12-15, après corrections V11.4) |
| 2 | Environnement | `uv run python scripts/check_env.py` | Python 3.12.13, boucle `_WindowsSelectorEventLoop`, 9 vérifications OK (2026-12-14) |
| 3 | Modèles réels Groq | `uv run python scripts/check_llm.py` | 11 modèles lus par l'API ; `openai/gpt-oss-120b` et `openai/gpt-oss-20b` = OK (2026-12-14) |
| 4 | Base de dev | `uv run python scripts/check_db.py` | 12 tables présentes, `comptaflow_ro` ne peut pas écrire, `audit_log` non modifiable (2026-12-14) |
| 5 | Graphe et routage | `uv run python scripts/check_supervisor.py` | 8 nœuds compilés ; 5/5 routages par `openai/gpt-oss-120b` (2026-12-15) |
| 6 | Historique | `uv run python scripts/check_historique.py` | 1er résultat = SARL Bois Demo / Achat planches chene / 607000 (score 1,000) ; libellé du dossier CLI-DEMO-2 invisible depuis CLI-DEMO-1 (2026-12-15) |
| 7 | API et logs | `uv run python scripts/check_api.py` | 14/14 points : 401/403/409, idempotence, export CSV + sha256, logs 0 e-mail / 0 IBAN, `correlation_id` de bout en bout, IDs hachés (2026-12-15) |
| 8 | Stabilité | `uv run python scripts/check_stabilite.py` | écriture identique 5/5 ; décision de routage (intent + next_agent) identique 5/5 ; texte libre `reason` : 3 variantes sur 5, sans effet sur la décision (2026-12-15) |
| 9 | Traçabilité prompt + modèle | `scripts/check_supervisor.py` puis `grep -c model_version logs/api.log` | 5 lignes `appel_modele` avec `prompt_version=supervisor-1.0.0` et `model_version=openai/gpt-oss-120b` (2026-12-15) |
| 10 | Évaluations | `uv run python -m evals.suites.llm_as_judge` | rapport `evals/reports/rapport_eval_20261215_003454.json` : 31 passed, 4 failed attendus (contre-exemples), 0 error ; juge `juge-eval-1.1.1`, `openai/gpt-oss-20b` (2026-12-15) |
| 11 | Checkpointer chiffré (prod) | `APP_ENV=prod uv run pytest tests/integration/test_checkpointer.py -q` | 7 passed ; clé absente ou taille ≠ 32 → `ConfigurationManquante` ; AES-256-GCM ; 0 valeur en clair (2026-12-15) |
| 12 | Docker durci | `docker run --rm --entrypoint whoami comptaflow-api:0.1.0` puis `id` | `appuser`, uid=1000 ; `.env` absent de l'image (2026-12-15) |
| 13 | Pile compose et limites de ressources | `docker compose up -d --build` puis `docker inspect` | `comptaflow-db` healthy, `comptaflow-app` healthy ; limites actives : Mem=1073741824 (1 Go), NanoCpus=1000000000 (1 CPU), Pids=256 ; `/health` → `{"status":"ok","base":"ok","env":"prod"}` (2026-12-15, recréation avec limites) |
| 14 | Santé en prod | `curl.exe -s http://127.0.0.1:8000/health` | HTTP 200 `{"status":"ok","base":"ok","env":"prod"}` (2026-12-15) |
| 15 | Upload réel via conteneur | envoi CSV via `POST /pieces/upload` | lot `LOT-BBFC141560CC`, statut `en_attente_validation` ; base : 6 checkpoints, 30 blobs, types `msgpack+aesgcm`/`null+aesgcm`, 0 fuite en clair (2026-12-15) |
| 16 | Logs réels sans PII | contrôle après lot | `logs/api.log` : `@` = 0, `iban` = 0, `lot_id` brut absent, même `correlation_id` sur 3 lignes ; logs conteneur : `@` = 0 (2026-12-15) |
| 17 | Rollback prompt | copie de `supervisor_prompt.py`, version changée en `supervisor-1.0.1`, restauration de la copie | version affichée `supervisor-1.0.0` après restauration, sha256 identique (2026-12-15) |
| 18 | Rollback modèle | `GROQ_PRIMARY_MODEL=openai/gpt-oss-20b` pour un processus, sans modifier `.env` | routage `audit_risque` par `modele:openai/gpt-oss-20b` (2026-12-15) |
| 19 | Index et EXPLAIN | `pg_indexes` + `EXPLAIN (ANALYZE, BUFFERS)` sur la requête de `search_historique` | 12 index listés (dont `hist_client_date_idx`, `hist_libelle_trgm`, `hist_fournisseur_trgm`, `piece_fournisseur_trgm`) ; plan : Bitmap Index Scan on `hist_client_date_idx` (9 lignes d'historique, 64 ms) ; index GIN trigramme présents mais non choisis sur 9 lignes (2026-12-15) |
| 20 | Hors périmètre v1 non construit | `grep` pgvector/redis/tesseract/ocr/langfuse/kubernetes dans le code | 0 occurrence dans `api agents orchestration tools governance prompts scripts evals tests db` (2026-12-15) |
| 21 | Audit 160 concepts | comptage des labels + déclencheurs | BUILD 75, LATER 43, SKIP 34, LEARN 8 = 160 ; 0 item LATER sans déclencheur (2026-12-15) |
| 22 | Sauvegarde des secrets | `git check-ignore -v .env` ; `.dockerignore` | `.gitignore:2:.env` ; `.dockerignore` lignes 2–4 : `.env`, `.env.*`, `.env.local` (2026-12-14) |
| 23 | Documents de suivi V11.4 | `ls docs` puis `wc -l docs/concepts.md` | 6 documents : architecture.md, phase0_discovery.md, concepts.md (219 lignes = audit 160 concepts), business_rules.md, decisions.md, progress.md ; 4 créés le 2026-12-15 |
| 24 | Réessais et HTTP 429 classés (V11.4 §9, §21) | `uv run pytest tests/unit/test_fallback.py -q` | 8 passed : bascule 429/500/503 après essais bornés, limite minute → pause + nouvel essai, quota journalier → `QUOTA_JOURNALIER` sans autre appel, facturation → `FACTURATION` sans autre appel, classement des messages ; 159 passed au total (2026-12-15) |
| 25 | Limites de ressources Docker (V11.4 §10.5) | `docker compose config -q` puis `docker inspect` | config OK ; `comptaflow-app` et `comptaflow-db` : Mem=1073741824 (1 Go), NanoCpus=1000000000 (1 CPU), Pids=256 ; les deux conteneurs healthy ; `/health` 200 `env=prod` (2026-12-15) |

### Défauts trouvés et corrigés (piste de la cause racine)

| ID | Classe | Cause racine | Correctif |
|---|---|---|---|
| Etape 10 | système | Le saver LangGraph standard mettait les valeurs primitives en clair dans `checkpoints.checkpoint` (JSONB) | `CheckpointerChiffre.aput` déplace toutes les valeurs dans `checkpoint_blobs` chiffrés AES-256-GCM ; contrôle 0 fuite en base |
| Etape 11 | test | `tests/unit/test_fallback.py` attachait la file de réponses à la fonction fixture, pas à la liste | Fixture remplacée par un dict mutable ; 3 tests 429/500/503 passent |
| Etape 11 | système | `BudgetTokens` ne testait le lot qu'après le plafond pièce | Test de lot réécrit avec deux pièces successives (`nouvelle_piece`) ; vérifié |
| Etape 11 | test | Le script de stabilité comparait aussi le texte libre `reason` | Comparaison sur les champs de décision (`intent`, `next_agent`) ; la variation de `reason` est affichée à part |
| V11.4 | système | Un 429 basculait tout de suite sur le modèle de secours sans lire le message ; pas de réessai borné ; pas de limites de ressources Docker ; 4 documents de suivi absents | `classer_429` (minute → pause + nouvel essai ; quota → `QUOTA_JOURNALIER` ; facturation → `FACTURATION`) ; `_pause` (backoff + jitter) avec `tentatives_modele: 2`, `pause_backoff_secondes: 1.0` ; `mem_limit: 1g`, `cpus: 1.0`, `pids_limit: 256` ; 4 documents créés |

---

## 2. NOT verified (non exécuté ou non prouvé)

Ces points ne sont pas des cases cochées. Ils sont écrits ici et dans `CHECKLIST.md`.

1. **Déploiement réel chez un cabinet** : serveur on-premise, TLS/HTTPS, reverse proxy,
   sauvegardes, rotation des clés API, supervision/alertes. Rien de cela n'est construit
   (LATER #132, #159 ; `DEPLOY_TARGET` : déploiement réel hors périmètre v1).
2. **Installation sur une machine vierge** : le README a été suivi sur ce poste Windows 11
   uniquement ; aucune installation propre ni Linux n'a été testée.
3. **Panne fournisseur réelle** : la bascule sur le modèle de secours, les réessais bornés et
   le classement des 429 (limite par minute, quota journalier, facturation) sont prouvés par
   tests unitaires avec client HTTP simulé (`tests/unit/test_fallback.py`, 8 passed) ; aucun
   vrai 429 ou 5xx Groq n'a été provoqué.
4. **Index trigramme à volume réel** : présents, mais non choisis par le planificateur sur
   9 lignes de démonstration. À revérifier avec `EXPLAIN` sur un historique réel.
5. **Authentification JWT (#86)** : non implémentée ; l'API utilise deux clés API séparées
   (`USER_KEY`, `REVIEWER_KEY`), ce qui couvre 401/403.
6. **Limite de débit multi-instances** : le limiteur est en mémoire (`api/middleware/debit.py`) ;
   non testé avec plusieurs processus ni avec Redis (CACHE = aucun en v1).
7. **Webhooks via la pile Docker** : vérifiés par `tests/integration/test_webhooks.py`
   (3 passed) ; pas d'appel webhook réel contre le conteneur en prod.
8. **Facturation** : aucun composant de facturation ; le coût LLM est une estimation sur les
   tarifs publics Groq relevés le 2026-12-14 (`rules.yaml`), à revérifier avant vente.
9. **Fournisseurs autres que Groq** : non branchés.
10. **Spécialistes avec appel au modèle** : les prompts versionnés des 4 spécialistes existent,
    mais dans le code actuel, seul le superviseur appelle le modèle en production ; les 4
    spécialistes sont des fonctions déterministes. Le comportement « prompt spécialiste suivi
    par le modèle » n'est donc pas prouvé en production ; le juge d'évaluation, lui, est testé live.
11. **PDF scannés / OCR / arabe** : non lus en v1 (marqués `non_lisible`) ; volontaire (LATER).
12. **Capacité de charge** : pas de test de montée en charge (lots simultanés, > 200 pièces).

---

## 3. Passe « prompt → fichier » (sections 1 à 6 du master prompt)

Chaque ligne des sections 1 à 6 du master prompt renvoie à un fichier et un numéro de ligne.
Les écarts assumés sont écrits dans la dernière colonne ; les points sans pointeur sont
ajoutés à `CHECKLIST.md`.

### Section 1 — ROLE & RULES

| Ligne du prompt | Exigence | Fichier:ligne |
|---|---|---|
| §1 Rôle senior architecte, construire et durcir | Périmètre, pile, architecture | `docs/phase0_discovery.md:8` (résumé 5 lignes), `:18` (contexte rempli) |
| §1 Simplicity first (hosted API, pas de RAG/agents inutiles) | Choix v1 : pas de vecteurs, pas de cache, un graphe à 5 nœuds | `docs/phase0_discovery.md:30`, `:33`, `:45` (table spécialistes) ; `orchestration/graph.py:45` |
| §1 Safe by construction : aucune PII brute vers LLM/log/trace | Pseudonymisation, masquage logs, sortie contrôlée | `governance/guardrails/safety.py:139` (`pseudonymiser`), `:212` (`verifier_sortie`), `api/journal.py:81` (`masquer_pii`) |
| §1 Safe by construction : pas d'action sans approbation humaine revérifiée dans le code | Interruption avant `approval_gate` + contrôle dans `build_export_csv` | `orchestration/graph.py:83`, `tools/definitions/build_export_csv.py:61`, `:91` |
| §1 Safe by construction : isolation stricte `user_id`/`client_id` | Identifiants injectés par le code, filtre SQL | `tools/registry.py:32` (`ContexteOutil`), `tools/definitions/search_historique.py:38` (filtre `client_id`) |
| §1 Safe by construction : documents = données, jamais instructions | Enveloppe XML `<document type="donnee">` + règles d'entrée | `governance/guardrails/safety.py:187`, `:102` (`inspecter_entree`), `:128` |
| §1 Verifiable & Honest | CHECKLIST avec résultat observé + section NOT verified | `CHECKLIST.md:3`, `:168` ; ce document sections 1 et 2 |
| §1 Root-cause discipline | Classes d'erreur : système, test, environnement, fournisseur | `evals/suites/llm_as_judge.py:180` (`_erreur_juge`) ; rapport `evals/reports/rapport_eval_20261215_003454.json` clé `analyse_erreurs` ; tableau des défauts section 1 ci-dessus |
| §1 Secrets hygiene : jamais affichés, `.env` ignoré git/Docker | `.gitignore`, `.dockerignore`, lecture sans log | `.gitignore:2`, `.dockerignore:2`, `orchestration/llm.py:82` (`_cle`) |
| §1 Step-by-step gate : bloc de statut puis STOP | Appliqué dans la conversation à chaque étape 0 à 10 (validation utilisateur avant de continuer) ; traces dans `CHECKLIST.md` et `docs/phase0_discovery.md` | `CHECKLIST.md:3` ; conversation (pas de fichier) |

### Section 1bis — VERIFICATION CONTRACT

| Ligne du prompt | Exigence | Fichier:ligne |
|---|---|---|
| Checklist à la racine, créée avant le premier code | `CHECKLIST.md` créé le 2026-12-13 | `CHECKLIST.md:1` (en-tête), `:19` (colonnes) |
| Colonnes : #, exigence, comment tester, résultat attendu, fichier, preuve, résultat observé, fait | Tableaux 8 colonnes | `CHECKLIST.md:19` (en-tête), lignes A-01 à L-04 |
| Case vide jusqu'à la preuve exécutée ; résultat noté après | Règle + résultats observés | `CHECKLIST.md:3` |
| Item non lançable = NOT verified + façon de vérifier | Section NOT verified | `CHECKLIST.md:168` ; ce document section 2 |
| Passe « prompt → fichier » (sections 1 à 6) à l'étape 11 | Tableau ci-dessus (section 3) | ce document section 3 |
| Ne jamais laisser la checklist vide | 150 tests, 21 preuves live | `CHECKLIST.md` sections A à L |

### Section 2 — PROJECT CONTEXT

| Ligne du prompt | Exigence | Fichier:ligne |
|---|---|---|
| §2 PROJECT_NAME, BUSINESS_OBJECTIVE, USERS, LANGUAGES | Contexte rempli | `docs/phase0_discovery.md:22`–`25` |
| §2 LLM_PROVIDER, PRIMARY/FALLBACK/JUDGE_MODEL | Noms vérifiés par l'API, pas inventés | `docs/phase0_discovery.md:26`–`29`, complétés par `scripts/check_llm.py` (preuve A-09) et `CLAUDE.md:33`–`36` |
| §2 VECTOR_STORE, EMBEDDING, RELATIONAL_STORE, CACHE, EXTERNAL_SERVICES | Aucun vecteur, PostgreSQL 16, aucun cache, LLM seulement | `docs/phase0_discovery.md:30`–`34` |
| §2 DEV_MACHINE, DEPLOY_TARGET, USER_LANGUAGE | Windows 11 8 Go, compose local, français | `docs/phase0_discovery.md:35`–`37` |
| §2 SPECIALISTS (formule 6 points) + Supervisor | 5 lignes du tableau | `docs/phase0_discovery.md:39`–`47` ; implémentation : `agents/specialists/collecte_tri/__init__.py:17`, `agents/specialists/imputation/__init__.py:56`, `agents/specialists/audit_risque/__init__.py:45`, `agents/specialists/validation_export/__init__.py:30`, `orchestration/supervisor.py:98` |

### Section 3 — PHASE 0

| Ligne du prompt | Exigence | Fichier:ligne |
|---|---|---|
| §3.1 Clarification Gate (≤ 5 questions, défauts sûrs) | Hypothèses et valeurs par défaut | `docs/phase0_discovery.md:18`–`37` ; `CHECKLIST.md:12`–`14` (hypothèses ouvertes) |
| §3.2 Audit de tous les concepts (BUILD/LATER/SKIP/LEARN, sécurité jamais ignorée, évals obligatoires) | 160 lignes, 8 sections | `docs/phase0_discovery.md:51`–`257` (sections 2.1 à 2.8) |
| §3.3 Catalogue 8 × 20 | Numéros 1 à 160 | `docs/phase0_discovery.md:55`–`250` |
| §3.4 Sortie Phase 0 : résumé 5 lignes + contexte + tables + arborescence | Sections 0, 1, 2, 3, 4, 5, 6 | `docs/phase0_discovery.md:8`, `:18`, `:51`, `:259` (arborescence), `:333` (plan), `:352` (comptes), `:371` (vigilance) |
| §3.4 STOP et attendre « continue » | Phase 0 validée par écrit avant le code | `CHECKLIST.md:6`–`7` (créé avant le code, source validée) ; conversation |

### Section 4 — MODULAR ARCHITECTURE & 13 LAYERS

#### Arborescence demandée → fichiers réels

| Élément du prompt | Fichier réel | Écart / note |
|---|---|---|
| `CLAUDE.md`, `README.md`, `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore` | `CLAUDE.md:1`, `README.md:1`, `pyproject.toml:1`, `uv.lock:1`, `.env.example:1`, `.gitignore:1` | — |
| `docs/architecture.md` (verified live vs NOT verified) | `docs/architecture.md:1` | ce document |
| `governance/guardrails/safety.py`, `governance/policies/rules.yaml` | `governance/guardrails/safety.py:1`, `governance/policies/rules.yaml:1` | — |
| `prompts/library/` (supervisor, specialists, aucun prompt en ligne) | `prompts/library/supervisor_prompt.py:7`, `collecte_tri_prompt.py:7`, `imputation_prompt.py:7`, `audit_risque_prompt.py:6`, `validation_export_prompt.py:7`, `juge_eval_prompt.py:8`, `__init__.py:19` | 6 prompts versionnés au lieu de 2 fichiers |
| `orchestration/` : `aio.py`, `graph.py`, `state.py`, `router.py` | `orchestration/aio.py:38`, `orchestration/graph.py:45`, `orchestration/state.py:31` | pas de `router.py` séparé : `routeur` est dans `orchestration/graph.py:33` |
| `agents/tool_loop.py`, `agents/orchestrator/agent.py`, `agents/specialists/<name>_agent/agent.py` | `agents/tool_loop.py:52` ; `orchestration/supervisor.py:98` ; `agents/specialists/*/__init__.py` | superviseur dans `orchestration/supervisor.py` ; spécialistes en packages `__init__.py` |
| `tools/registry.py`, `tools/ingestion_pipeline.py`, `tools/definitions/<tool>.py` | `tools/registry.py:96`, `tools/definitions/parse_piece.py`, `get_plan_comptable.py`, `search_historique.py:38`, `find_doublons.py`, `build_export_csv.py:61` | ingestion dans `api/pipeline.py:51` et `:165` |
| `mcp_servers/` | absent | MCP = SKIP (#48, #49) |
| `api/main.py`, `api/middleware/auth.py`, `api/routes/chat.py`, `api/routes/webhooks.py`, `api/schemas/request_models.py` | `api/main.py:50`, `api/middleware/auth.py:61`, `api/routes/pieces.py:29`, `api/routes/lots.py:44`, `api/routes/webhooks.py:50`, `api/schemas/request_models.py:15` | pas de `routes/chat.py` : pas de chat libre en v1 ; routes = pieces, lots, webhooks |
| `evals/datasets/golden_dataset.json`, `evals/suites/llm_as_judge.py`, `evals/reports/` | `evals/datasets/golden_dataset.json:1`, `evals/suites/llm_as_judge.py:189`, `evals/reports/rapport_eval_20261215_003454.json:1` | 35 cas |
| `scripts/check_env.py`, `check_llm.py`, `check_supervisor.py`, `check_rag.py` | `scripts/check_env.py`, `check_llm.py`, `check_supervisor.py`, `check_historique.py` | pas de RAG vectoriel : `check_rag.py` remplacé par `scripts/check_historique.py` |
| `tests/conftest.py`, `fakes.py`, `unit/`, `integration/` | `tests/conftest.py:12`, `tests/fakes.py:1`, `tests/unit/`, `tests/integration/` | 150 tests |
| `Dockerfile`, `docker-compose.yml`, `docker-compose.override.example.yml` | `Dockerfile:1`, `docker-compose.yml:1`, `docker-compose.override.example.yml:1` | — |

#### Les 13 couches

| Couche | Exigence | Fichier:ligne | Preuve / écart |
|---|---|---|---|
| 1 | API/Interface, `/health`, correlation IDs | `api/main.py:94`, `api/journal.py:138` | `check_api.py` 14/14 ; en-tête `X-Correlation-ID` |
| 2 | AuthN/AuthZ clés séparées, fail-closed en prod | `api/middleware/auth.py:46`, `:61`, `:77`, `:98` | tests 401/403 ; `test_auth_fail_closed_en_prod_si_cle_vide_ou_trop_courte` |
| 3 | Pydantic v2 strict `extra="forbid"` | `orchestration/schemas.py:19` ; `api/schemas/request_models.py:15` | `tests/unit/test_schemas.py` (20 verif. étape 2) |
| 4 | 5 garde-fous : entrée, récupération, outils, sortie, HITL | `governance/guardrails/safety.py:102`, `:139`, `:187`, `:212`, `:229` ; `agents/specialists/imputation/__init__.py:144` ; `tools/registry.py:96` ; `orchestration/graph.py:83` ; `tools/definitions/build_export_csv.py:61` | `test_safety.py`, `test_indirect_injection.py`, `test_tool_registry.py`, `test_export_gate.py` |
| 5 | LangGraph StateGraph + `TurnResult` | `orchestration/graph.py:45`, `orchestration/state.py:23` | `test_hitl.py` (3 passed), `check_supervisor.py` (8 nœuds) |
| 6 | Sortie structurée du superviseur | `orchestration/schemas.py:133`, `orchestration/supervisor.py:98`, `prompts/library/supervisor_prompt.py:9` | `test_supervisor.py` ; 5/5 routages live |
| 7 | Spécialistes isolés | `agents/specialists/collecte_tri/__init__.py:17`, `imputation/__init__.py:56`, `audit_risque/__init__.py:45`, `validation_export/__init__.py:30` | un seul outil par agent (`imputation` → `get_plan_comptable`, `audit_risque` → `find_doublons`) |
| 8 | Erreurs typées, SQL paramétré, liste blanche, sandbox AST refusé sous Windows | `tools/registry.py:23`, `:27`, `:32`, `:96` ; `tools/definitions/search_historique.py:38` ; `governance/guardrails/safety.py:229` | sandbox AST = LATER #130, non construit |
| 9 | Prompts XML versionnés | `prompts/library/supervisor_prompt.py:7`, `collecte_tri_prompt.py:7`, `imputation_prompt.py:7`, `audit_risque_prompt.py:6`, `validation_export_prompt.py:7`, `juge_eval_prompt.py:8` | `test_prompts_versionnes_et_enveloppes` |
| 10 | `AsyncPostgresSaver` + clé AES 32 car. en prod | `orchestration/checkpointer.py:49`, `:63`, `:90`, `:164`, `:177` ; `db/init/05_checkpoints.sql:1` | `test_checkpointer.py` 7 passed en prod |
| 11 | Cache Redis LRU | aucun fichier | N/A : `CACHE = aucun en v1` (`docs/phase0_discovery.md:33`), Redis absent du compose |
| 12 | Webhooks HMAC-SHA256 + `Idempotency-Key` | `api/routes/webhooks.py:34`, `:50` ; `db/init/02_schema.sql` (`webhook_event`) | `test_webhooks.py` 3 passed |
| 13 | Structlog IDs hachés 0 PII + juge passed/failed/error | `api/journal.py:54`, `:81`, `:87` ; `orchestration/llm.py:156` ; `evals/suites/llm_as_judge.py:189` ; `prompts/library/juge_eval_prompt.py:8` | logs live 0 `@` / 0 IBAN ; rapport 31/4/0 |

### Section 5 — HARD-EARNED ENGINEERING CONSTRAINTS

| Ligne du prompt | Exigence | Fichier:ligne |
|---|---|---|
| §5 Windows Async : `run_async` + `SelectorEventLoop`, pools fermés | `orchestration/aio.py:38` ; `api/main.py:111`–`132` ; `tests/conftest.py:12` ; pools fermés via `async with` dans `tools/definitions/db.py` et `api/depot.py:26` | preuve A-03/A-04, `test_aio.py` 4 passed |
| §5 8 Go RAM : `.wslconfig` (memory=3GB, swap=4GB, processors=2) | `README.md` section « 8 Go de RAM (WSL2) » | les réglages torch/rerank/offline sont N/A (pas de modèle local) |
| §5 PowerShell 5.1 : un bloc copiable par étape, `.env` sans BOM, `curl.exe` | `README.md` blocs PowerShell ; `scripts/check_api.py` en ASGI | preuves A-01, A-02 |
| §5 Rate limits 429 : lire le message, backoff + jitter, bascule sur un modèle différent, arrêt sur quota | `orchestration/llm.py:31` (`CODES_SECOURS` 5xx), `:121` (`classer_429`), `:147` (`_pause` backoff + jitter), `:156` (`demander_json`) ; `evals/juge.py:30` (retry juge avec jitter) ; `governance/policies/rules.yaml` (`tentatives_modele`, `pause_backoff_secondes`) | `test_fallback.py` 8 passed (429 minute / quota / facturation, 5xx, classement) ; 429 réel non provoqué |
| §5 Docker durci : non-root, `cap_drop: ALL`, `no-new-privileges`, `read_only` + `tmpfs` | `Dockerfile:24`, `:28` ; `docker-compose.yml:47`, `:48`, `:54`, `:55` | `docker run whoami` → appuser ; compose healthy ; Redis absent (pas de service Redis à durcir) |

### Section 6 — EXECUTION STEPS & MANDATORY STOP FORMAT

| Étape du prompt | Livrable | Preuve dans le projet |
|---|---|---|
| 0 Phase 0 | Audit 160 concepts, contexte, plan | `docs/phase0_discovery.md` |
| 1 Env, `.env.example`, `aio.py`, `check_env/llm` | `orchestration/aio.py`, `scripts/check_env.py`, `scripts/check_llm.py` | CHECKLIST A-01 à A-09 |
| 2 Squelette, `CLAUDE.md`, State, Schemas, `rules.yaml` | `orchestration/state.py`, `orchestration/schemas.py`, `governance/policies/rules.yaml`, `CLAUDE.md` | CHECKLIST B-01 à B-09 |
| 3 Guardrails & PII | `governance/guardrails/safety.py` | CHECKLIST C-01 à C-10 |
| 4 Data & Tools | `db/init/*.sql`, `tools/registry.py`, `tools/definitions/*` | CHECKLIST D-01 à D-13 |
| 5 Prompts, tool_loop, Supervisor & Specialists | `prompts/library/*`, `agents/tool_loop.py`, `orchestration/supervisor.py`, `agents/specialists/*` | CHECKLIST E-01 à E-09 |
| 6 LangGraph, checkpointer, HITL | `orchestration/graph.py`, `orchestration/checkpointer.py` | CHECKLIST F-01 à F-06 |
| 7 API, Auth, logs PII | `api/*`, `scripts/check_api.py` | CHECKLIST G-01 à G-09 |
| 8 Evals | `evals/*`, `prompts/library/juge_eval_prompt.py` | CHECKLIST H-01 à H-10 |
| 9 Webhooks HMAC | `api/routes/webhooks.py`, `db/migrations/002_webhooks.sql` | CHECKLIST I-01, I-02 |
| 10 Docker durci | `Dockerfile`, `docker-compose.yml`, `docker-compose.override.example.yml` | CHECKLIST J-01 à J-04 |
| 11 Docs finales | `docs/architecture.md`, `README.md`, `CHECKLIST.md` | ce document ; CHECKLIST K-01 à K-05, L-01 à L-04 |
| Bloc de statut obligatoire après chaque étape | `STEP N COMPLETE … NEXT STEP` | appliqué dans la conversation à chaque étape (validée par l'utilisateur avant de continuer) ; pas de fichier de trace |

---

## 4. Couverture des 160 concepts (BUILD → fichier → test/preuve)

Les 75 concepts BUILD sont reliés ci-dessous. LATER (43), SKIP (34) et LEARN (8) sont
récapitulés ensuite ; le détail et les déclencheurs sont dans `docs/phase0_discovery.md:51`–`257`.

### 4.1 BUILD (75)

| # | Concept | Fichier | Test / preuve |
|---|---|---|---|
| 4 | Context Windows | `governance/guardrails/safety.py:102` (troncature `max_input_chars`) ; `governance/policies/rules.yaml:55` | `test_safety.py::test_entree_trop_longue_tronquee` |
| 6 | Temperature and Top-p | `orchestration/llm.py:181` (`temperature: 0`) | `scripts/check_stabilite.py` (5/5 identiques) |
| 7 | System Prompts | `prompts/library/*.py` | `test_supervisor.py::test_prompts_versionnes_et_enveloppes` ; grep 0 prompt en ligne |
| 8 | Few-shot Prompting | `prompts/library/imputation_prompt.py:9` | `test_evals.py::test_evaluation_complete_avec_faux_juge` ; run live 31/4/0 |
| 11 | Structured Outputs | `orchestration/schemas.py:19` ; `orchestration/llm.py:89` | `test_schemas.py`, `test_supervisor.py::test_B09_champ_inconnu_refuse` |
| 13 | Token Pricing | `governance/policies/rules.yaml:96` ; `evals/metrics.py:18` | `test_evals.py::test_H06_cout_et_H07_percentile` |
| 14 | Hallucinations | `agents/specialists/imputation/__init__.py:144` | `test_imputation.py::test_D10_compte_hors_plan_refuse`, `::test_C06_ecriture_sans_source_refusee` |
| 27 | Metadata Filtering | `tools/definitions/search_historique.py:38` | `test_isolation.py` 3 passed ; `scripts/check_historique.py` |
| 28 | BM25 Keyword Search | `tools/definitions/search_historique.py:18` (`pg_trgm`, `similarity`) ; `db/init/02_schema.sql:1` | `test_isolation.py`, `scripts/check_historique.py` |
| 35 | Document Parsing | `tools/definitions/parse_piece.py:1` | `test_parse_piece.py` (CSV/TXT/PDF, `.exe` refusé, PDF scanné) |
| 36 | Citations | `orchestration/schemas.py:86` (`source_refs` min_length=1) | `test_imputation.py::test_C06_ecriture_sans_source_refusee` |
| 41 | Tool Calling | `tools/registry.py:96` | `test_tool_registry.py` 5 passed |
| 42 | The Agent Loop | `agents/tool_loop.py:52` | `test_tool_loop.py::test_boucle_s_arrete_quand_le_planificateur_conclut` |
| 43 | ReAct Pattern | `agents/tool_loop.py:52` (trajectoire `appels`) | `test_tool_loop.py` (trajectoire tracée) |
| 46 | Short-term Memory | `orchestration/state.py:31` (`LotState`) | `test_schemas.py::test_lot_state_ids_obligatoires` |
| 51 | Multi-agent Handoffs | `orchestration/graph.py:64` | `test_supervisor.py::test_repli_route_les_5_intentions` ; `check_supervisor.py` 5/5 |
| 52 | Orchestrator-Worker Pattern | `orchestration/graph.py:45` | `check_supervisor.py` (8 nœuds) ; `test_hitl.py` |
| 53 | LangGraph | `orchestration/graph.py:45` | `test_hitl.py::test_F02_le_graphe_s_arrete_avant_l_approbation` |
| 55 | State and Checkpoints | `orchestration/checkpointer.py:90`, `:164` | `test_checkpointer.py` 7 passed (prod) ; `test_hitl.py::test_F04` |
| 56 | Human in the Loop | `orchestration/graph.py:83` ; `tools/definitions/build_export_csv.py:61` | `test_export_gate.py` 409/403 ; `test_hitl.py` |
| 57 | Context Engineering | `orchestration/supervisor.py:115` (demande tronquée à 1500 car.) ; `governance/guardrails/safety.py:102` | `test_schemas.py`, `test_safety.py` |
| 59 | Stop Conditions | `agents/tool_loop.py:52` ; `orchestration/budget.py:25` | `test_tool_loop.py` 5 passed (étapes, budget, timeout) ; `test_budget.py` 4 passed |
| 62 | Model Fallbacks | `orchestration/llm.py:31`, `:156` | `test_fallback.py` 8 passed (bascule après essais bornés, 429/500/503 simulés) |
| 65 | Token Budgets | `orchestration/budget.py:25` ; `agents/tool_loop.py:52` | `test_budget.py` 4 passed |
| 74 | Batch Inference | `api/pipeline.py:51` ; `evals/suites/llm_as_judge.py:189` | `test_lot.py` ; rapport `evals/reports/rapport_eval_20261215_003454.json` |
| 75 | Async Job Pipelines | `api/pipeline.py:165` | `test_lot.py::test_lot_avec_une_piece_cassee_termine_quand_meme` |
| 76 | Provider Rate Limits | `orchestration/llm.py:121`, `:156` ; `evals/juge.py:30` | `test_fallback.py` 8 passed (minute / quota / facturation) ; `test_evals.py::test_H02_juge_separe_passed_failed_error` |
| 77 | Multi-tenant Design | `api/middleware/auth.py:61` ; `tools/registry.py:32` ; `api/depot.py` (`client_autorise`) | `test_isolation.py`, `test_lot.py::test_lire_lot_et_isolation_des_dossiers`, `test_injection_ids.py` |
| 79 | Context Window Management | `governance/policies/rules.yaml:21` (`max_historique_extraits`) ; `tools/definitions/search_historique.py:38` | `test_safety.py::test_entree_trop_longue_tronquee` ; `check_historique.py` |
| 80 | Cost Optimization | `evals/metrics.py:18` ; `governance/policies/rules.yaml:96` | rapport d'éval clé `cout` ; `test_evals.py::test_H06_cout_et_H07_percentile` |
| 81 | REST APIs | `api/main.py:50` ; `api/routes/pieces.py:29` ; `api/routes/lots.py:44` | `test_status_codes.py` (8 tests) |
| 82 | HTTP and Status Codes | `api/main.py:36` ; `api/middleware/auth.py:77` | `test_status_codes.py` 400/401/403/404/409/422/429/500 |
| 83 | Async and Await | `orchestration/aio.py:38` | `test_aio.py` 4 passed ; `check_env.py` |
| 86 | Authentication with JWT | `api/middleware/auth.py:61` (clés API, pas JWT) | `test_api_journal.py::test_auth_roles_separes`, `::test_auth_fail_closed_en_prod` ; écart nommé section 2 §5 |
| 88 | SQL vs NoSQL | `db/init/02_schema.sql:1` ; `api/depot.py:40` | `check_db.py` (12 tables) ; `test_lot.py` |
| 89 | Database Indexing | `db/init/02_schema.sql:59`, `:60`, `:75`–`78` | `pg_indexes` + `EXPLAIN` (voir section 1 #19) |
| 90 | Transactions and ACID | `api/depot.py:40` (`transaction()`) ; `api/routes/lots.py:157` | `test_export_gate.py` (rejeu 409) ; `test_webhooks.py` |
| 93 | Background Jobs | `api/pipeline.py:51` ; `db/init/02_schema.sql:33` (statuts `lot`) | `test_lot.py` ; `check_api.py` |
| 94 | Rate Limiting | `api/middleware/debit.py:14` | `test_rate_limit.py` 3 passed ; `test_status_codes.py::test_429_limite_de_debit` |
| 95 | Idempotency Keys | `api/routes/pieces.py:29` ; `api/routes/lots.py:157` | `test_idempotency.py` ; `test_export_gate.py` |
| 96 | Retries with Backoff | `evals/juge.py:30` (retry + pause + jitter) ; `orchestration/llm.py:147`, `:156` (réessais bornés avant bascule) | `test_evals.py::test_H02_juge_separe_passed_failed_error` ; `test_fallback.py` 8 passed |
| 99 | Input Validation with Pydantic | `orchestration/schemas.py:19` ; `api/schemas/request_models.py:15` | `test_schemas.py`, `test_upload_validation.py` 5 passed |
| 100 | Logging and Monitoring | `api/journal.py:54`, `:81`, `:87`, `:138` | `test_api_journal.py` ; `check_api.py` ; logs live 0 PII |
| 101 | Golden Datasets | `evals/datasets/golden_dataset.json:1` | `test_evals.py::test_H01_jeu_dore_au_moins_24_cas` (35 cas) |
| 102 | Error Analysis | `evals/suites/llm_as_judge.py:180` ; rapport clé `analyse_erreurs` | `test_evals.py::test_H02_juge_separe_passed_failed_error` |
| 103 | LLM as a Judge | `evals/suites/llm_as_judge.py:189` ; `prompts/library/juge_eval_prompt.py:8` | run live 31 passed / 4 failed attendus / 0 error |
| 105 | Rubric Scoring | `evals/grille.py:1` ; `prompts/library/juge_eval_prompt.py:10` | `test_evals.py::test_H03_grille_5_criteres_et_faux_source` |
| 106 | Faithfulness | `evals/fidelite.py:1` | `test_evals.py::test_H04_fidelite_detecte_montant_invente_et_autres` |
| 107 | Answer Relevance | `evals/fidelite.py:1` ; `evals/suites/llm_as_judge.py:189` | rapport clé `fidelite` ; `test_evals.py` |
| 109 | Tool Call Accuracy | `evals/suites/llm_as_judge.py:189` (clé `exactitude_outils`) | rapport : 35/35 = 1.0 ; `test_evals.py::test_evaluation_complete_avec_faux_juge` |
| 113 | Human Labeling | `api/routes/lots.py:96` (correction comptable) ; `db/migrations/001_correction.sql:1` | `test_correction.py` 3 passed |
| 114 | Synthetic Test Data | `evals/datasets/golden_dataset.json:1` ; `scripts/gen_golden_dataset.py:1` | `test_evals.py::test_H09_donnees_synthetiques_sans_pii` |
| 115 | Tracing | `api/journal.py:138` (`correlation_id`) | `check_api.py` (même `correlation_id` sur 3 lignes) ; `test_F06` |
| 118 | P95 Latency | `evals/metrics.py:1` | rapport clé `latence` (P95 1,3347 s) ; `test_evals.py::test_H06_cout_et_H07_percentile` |
| 119 | Cost per Request | `evals/metrics.py:18` | rapport clé `cout` ; `test_evals.py` |
| 120 | User Feedback Loops | `api/routes/lots.py:96` ; `api/depot.py` (`corriger_proposition`) | `test_correction.py::test_correction_enregistree_en_base` |
| 121 | Prompt Injection | `governance/guardrails/safety.py:102` ; `governance/policies/rules.yaml:57` | `test_safety.py::test_cinq_injections_bloquees` |
| 122 | Indirect Prompt Injection | `governance/guardrails/safety.py:187` ; `:102` | `test_indirect_injection.py` (4 tests) |
| 125 | Input Guardrails | `governance/guardrails/safety.py:102`, `:128` | `test_safety.py` (NFKC, injection, longueur) |
| 126 | Output Validation | `governance/guardrails/safety.py:202`, `:212`, `:221` | `test_safety.py::test_sortie_avec_pii_refusee`, `::test_tidy_answer` |
| 127 | PII Redaction | `governance/guardrails/safety.py:139` | `test_safety.py::test_pii_remplacee_par_placeholders`, `::test_placeholders_stables_sur_deux_appels` |
| 128 | Data Leakage | `api/journal.py:81` ; `scripts/check_api.py` | logs live : `@` = 0, IBAN = 0, IDs hachés |
| 129 | Least-privilege Tools | `tools/registry.py:96` ; `db/init/03_grants.sql:1` ; `governance/policies/rules.yaml:23` | `test_tool_registry.py` ; `check_db.py` (permission denied) |
| 131 | Secrets Management | `.gitignore:2` ; `.dockerignore:2` ; `orchestration/envfile.py:29` | `git check-ignore .env` ; image sans `.env` ; `test_api_journal.py` (aucune clé dans les logs) |
| 133 | Authorization for Agents | `tools/registry.py:32`, `:96` ; `api/middleware/auth.py:61` | `test_injection_ids.py` ; `test_tool_registry.py::test_schemas_exposes_au_modele_sans_identifiants` |
| 134 | Human Approval for Actions | `orchestration/graph.py:83` ; `tools/definitions/build_export_csv.py:61` ; `api/routes/lots.py:157` | `test_export_gate.py` ; `test_hitl.py` ; `check_api.py` (403/409) |
| 137 | Access Control in RAG | `tools/definitions/search_historique.py:38` ; `api/middleware/auth.py:77` | `test_isolation.py` 3 passed ; `test_webhooks.py` (403 dossier interdit) |
| 139 | Audit Logging | `db/init/02_schema.sql:138`, `:154` ; `db/init/03_grants.sql:1` ; `api/depot.py` (`audit`) | `check_db.py` (audit immuable) ; `test_webhooks.py` ; `test_export_gate.py` |
| 141 | Docker | `Dockerfile:24` | `whoami` → appuser ; `id` → uid 1000 ; `.env` absent |
| 142 | Docker Compose | `docker-compose.yml:1` ; `docker-compose.override.example.yml:1` | `docker compose up -d` : db + app healthy |
| 147 | Environment Configs | `.env.example:1` ; `orchestration/envfile.py:29` ; `docker-compose.yml:31` | preuve A-07 (`.env.example` sans secret) ; `test_checkpointer.py` (clé 32 car.) |
| 156 | Prompt Versioning | `prompts/library/*.py` (`PROMPT_VERSION`) ; `orchestration/supervisor.py:117` ; `orchestration/llm.py:250` | logs `prompt_version` ; `test_supervisor.py::test_prompts_versionnes_et_enveloppes` |
| 157 | Model Versioning | `orchestration/llm.py:250` (`model_version`) | logs live : `model_version=openai/gpt-oss-120b` ; rapport d'éval `modele_juge` |
| 158 | Health Checks | `api/main.py:94` ; `Dockerfile:28` ; `docker-compose.yml:57` | `/health` 200 en dev et prod ; conteneurs healthy |
| 160 | Rollbacks | `README.md` section « Retour arrière (rollback) » | procédure testée le 2026-12-15 (prompt + modèle) |

### 4.2 LATER (43), SKIP (34), LEARN (8)

- **LATER (43)** : aucun n'est construit. Chacun porte un déclencheur mesurable dans
  `docs/phase0_discovery.md` (vérifié : 0 item LATER sans « Déclencheur »).
  Déclencheurs principaux : embeddings/pgvector seulement si plus de 15 % des propositions sont
  corrigées (#21–#26, #39, #40, #108) ; Redis seulement si la latence P95 due à la base dépasse
  la cible (#91) ; file de messages au-delà de 200 pièces et plusieurs lots simultanés (#92) ;
  CI/GitHub Actions quand dépôt distant et deuxième développeur (#111, #144–#146, #155) ;
  rotation de clés et alertes avant mise en production réelle (#132, #159) ; Ollama si le cabinet
  refuse toute API externe (#151) ; sandbox AST au premier outil exécutant du code (#130).
- **SKIP (34)** : non applicables en v1 (ex. Tokenization, KV Cache, MCP, OAuth 2.0, SSE,
  WebSockets, Kubernetes, GPU, streaming) — justification ligne par ligne dans l'audit.
- **LEARN (8)** : culture technique seulement (Transformer, Self-Attention, Open vs Closed
  Models, Throughput vs Latency, GPU vs API Cost, RAG vs Fine-tuning, OWASP Top 10 for LLMs,
  Data Poisoning).

### 4.3 Items hors périmètre v1 (assumés)

Embeddings/pgvector, Redis, OCR/vision, OCR arabe, fine-tuning, MCP, Langfuse, Kubernetes,
CI, SSE/WebSocket, mémoire longue durée, JWT. Chacun revient seulement si son déclencheur
mesuré se produit.
