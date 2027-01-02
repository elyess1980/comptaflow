# ComptaFlow

[![Tests](https://github.com/elyess1980/comptaflow/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/elyess1980/comptaflow/actions/workflows/test.yml)

Pré-comptabilité multi-agents pour un cabinet comptable : dépôt de pièces (PDF texte, CSV, TXT),
extraction des champs, proposition d'écritures équilibrées, détection des risques (doublons, TVA),
validation humaine obligatoire, puis export CSV avec empreinte SHA-256.

- Architecture et preuves : [`docs/architecture.md`](docs/architecture.md)
- Audit des 160 concepts (Phase 0) : [`docs/phase0_discovery.md`](docs/phase0_discovery.md)
- Concepts (160 classés BUILD / LATER / SKIP / LEARN) : [`docs/concepts.md`](docs/concepts.md)
- Règles métier : [`docs/business_rules.md`](docs/business_rules.md)
- Décisions (ADR) : [`docs/decisions.md`](docs/decisions.md)
- Progression et continuité : [`docs/progress.md`](docs/progress.md)
- Suivi des exigences et résultats observés : [`CHECKLIST.md`](CHECKLIST.md)

## Ce qui tourne en v1

| Brique | Emplacement |
|---|---|
| API REST (FastAPI) | `api/main.py` — `/health`, `POST /pieces/upload`, `GET /lots/{id}`, `POST /lots/{id}/approve`, `PATCH /lots/{id}/propositions/{piece_id}`, `POST /lots/{id}/export`, `POST /webhooks/evenements` |
| Authentification | deux clés API séparées : `USER_KEY` (comptable) et `REVIEWER_KEY` (chef de mission) |
| Graphe LangGraph | superviseur + 4 spécialistes + porte d'approbation `approval_gate` (`interrupt_before`) |
| Base PostgreSQL 16 | `docker-compose.yml` ; rôle `comptaflow_ro` en lecture seule pour les outils |
| Points de contrôle | `MemorySaver` en dev ; `AsyncPostgresSaver` + chiffrement AES-256-GCM en prod |
| Évaluations | 35 cas fictifs, juge `openai/gpt-oss-20b`, rapport dans `evals/reports/` |
| Image Docker durcie | non-root `appuser` (uid 1000), racine en lecture seule, `cap_drop: ALL`, `no-new-privileges` |

Le CORS est désactivé par défaut. Pour un frontend hébergé séparément, renseigner
`CORS_ORIGINS` dans `.env` avec ses origines exactes, séparées par des virgules
(par exemple `https://app.example.com`). Les jokers (`*`) sont refusés.

Le seul appel au modèle en production est le routage du superviseur (`openai/gpt-oss-120b`,
secours `openai/gpt-oss-20b`). Les 4 spécialistes appliquent les règles en code déterministe
(`governance/policies/rules.yaml`) ; leurs prompts versionnés existent dans `prompts/library/`.
Le juge d'évaluation n'est utilisé que par `evals/`. Aucun Redis (CACHE = aucun en v1).

## Prérequis

- Windows 11, PowerShell 5.1, 8 Go de RAM (voir « 8 Go de RAM » plus bas)
- Python 3.12 et [uv](https://docs.astral.sh/uv/)
- Docker Desktop (PostgreSQL 16 via `docker compose`)
- Une clé API Groq (à garder dans `.env`, jamais dans le chat ni dans git)

## Installation

### 1. Ouvrir le dossier et installer les dépendances

```powershell
cd C:\Users\HP\Desktop\ComptaFlow
uv sync
```

### 2. Créer le fichier `.env`

Si un fichier `.env` existe déjà, sauvegardez-le AVANT de le remplacer :

```powershell
Copy-Item .env ".env.backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
```

Puis copiez le modèle :

```powershell
Copy-Item .env.example .env
```

Ouvrez `.env` dans un éditeur (sans BOM, encodage UTF-8) et remplissez :

| Variable | Rôle |
|---|---|
| `GROQ_API_KEY` | clé API Groq |
| `GROQ_PRIMARY_MODEL` | `openai/gpt-oss-120b` (vérifié par `scripts/check_llm.py`) |
| `GROQ_FALLBACK_MODEL` | `openai/gpt-oss-20b` (vérifié par `scripts/check_llm.py`) |
| `GROQ_JUDGE_MODEL` | `openai/gpt-oss-20b` (évaluations seulement) |
| `POSTGRES_ADMIN_PASSWORD`, `RO_PASSWORD`, `APP_PASSWORD` | trois mots de passe différents, générés par vous |
| `DATABASE_URL` | `postgresql://comptaflow_app:<APP_PASSWORD>@127.0.0.1:5432/comptaflow` |
| `DATABASE_RO_URL` | `postgresql://comptaflow_ro:<RO_PASSWORD>@127.0.0.1:5432/comptaflow` |
| `USER_KEY`, `REVIEWER_KEY` | deux clés API longues et différentes (24 caractères minimum en prod) |
| `LANGGRAPH_AES_KEY` | exactement 32 caractères (chiffrement des points de contrôle en prod) |
| `WEBHOOK_SECRET` | au moins 24 caractères (signature HMAC-SHA256) |
| `USER_ID`, `REVIEWER_ID`, `WEBHOOK_USER_ID` | `USR-DEMO-COMPTA`, `USR-DEMO-CHEF`, `USR-DEMO-COMPTA` |

Pour générer une valeur aléatoire sans l'afficher dans le chat (exemple pour `LANGGRAPH_AES_KEY`, 32 caractères) :

```powershell
-join ((48..57)+(65..90)+(97..122) | Get-Random -Count 32 | ForEach-Object {[char]$_})
```

Recopiez la valeur directement dans `.env`. Ne la collez pas dans une conversation.

### 3. Démarrer la base et créer les tables

Le premier démarrage crée la base, les rôles, les tables et les données de démonstration
(`db/init/01_roles.sh` à `05_checkpoints.sql`).

```powershell
docker compose up -d db
```

Si le volume `db_data` existe déjà, les scripts d'init ne sont PAS rejoués. Appliquez alors
les migrations manquantes (une seule fois chacune) :

```powershell
Get-Content db\migrations\001_correction.sql | docker exec -i comptaflow-db psql -U comptaflow_admin -d comptaflow
Get-Content db\migrations\002_webhooks.sql | docker exec -i comptaflow-db psql -U comptaflow_admin -d comptaflow
Get-Content db\migrations\003_checkpointer.sql | docker exec -i comptaflow-db psql -U comptaflow_admin -d comptaflow
```

Contrôle de la base :

```powershell
uv run python scripts/check_db.py
```

## Lancement

### Développement (Windows, base Docker sur 127.0.0.1:5432)

```powershell
uv run python -m api.main
```

Ne pas lancer avec `uvicorn api.main:app` sous Windows : uvicorn prendrait la boucle
`ProactorEventLoop` et PostgreSQL async deviendrait indisponible (santé 503). `api.main`
utilise `orchestration.aio.run_async` (`SelectorEventLoop`).

Vérifier la santé dans un autre terminal :

```powershell
curl.exe -s http://127.0.0.1:8000/health
```

Réponse attendue : `{"status":"ok","base":"ok","env":"dev"}`.

### Pile Docker durcie (mode prod)

```powershell
docker compose up -d --build
```

Contrôles :

```powershell
docker inspect -f '{{.Name}} {{.State.Health.Status}}' comptaflow-app comptaflow-db
curl.exe -s http://127.0.0.1:8000/health
```

Réponse attendue : les deux conteneurs `healthy`, puis `{"status":"ok","base":"ok","env":"prod"}`.
Le port hôte est limité à `127.0.0.1:8000` ; l'application tourne dans le conteneur avec
`APP_ENV=prod`, `read_only`, `cap_drop: ALL`, utilisateur `appuser` (uid 1000).
Pour un mode dev en conteneur, copier `docker-compose.override.example.yml` en
`docker-compose.override.yml` et l'adapter (ne jamais l'envoyer en production).

### Exemple d'envoi d'une pièce (PowerShell, curl.exe)

```powershell
$cle = (Select-String -Path .env -Pattern '^USER_KEY=').Line.Split('=',2)[1]
curl.exe -s -X POST http://127.0.0.1:8000/pieces/upload -H "X-API-Key: $cle" -H "Idempotency-Key: demo-0001" -F "client_id=CLI-DEMO-1" -F "fichiers=@data\exemple.csv;type=text/csv"
```

Le dossier `data/` n'est pas fourni : créez un fichier CSV fictif avec l'en-tête
`fournisseur;date;montant_ht;montant_tva;montant_ttc;numero`.

## Tests et contrôles

```powershell
uv run pytest -q
```

Dernière vérification locale : `132 passed, 30 skipped` (162 tests collectés).
Les tests ignorés nécessitent PostgreSQL et des clés API de test ; ils ne sont pas
comptés comme validés dans cet environnement.

Contrôles live (le premier et le dernier appellent Groq : coût faible, réel) :

```powershell
uv run python scripts/check_env.py
uv run python scripts/check_llm.py
uv run python scripts/check_db.py
uv run python scripts/check_supervisor.py
uv run python scripts/check_historique.py
uv run python scripts/check_api.py
uv run python scripts/check_stabilite.py
uv run python -m evals.suites.llm_as_judge
```

| Script | Ce qu'il prouve |
|---|---|
| `check_env.py` | Python 3.12, `SelectorEventLoop`, 9 vérifications d'environnement |
| `check_llm.py` | liste réelle des modèles Groq lue par l'API ; les modèles déclarés existent |
| `check_db.py` | 12 tables, rôle lecture seule, audit immuable, isolation |
| `check_supervisor.py` | graphe compilé (8 nœuds) et 5/5 routages par le modèle |
| `check_historique.py` | recherche d'historique texte + trigramme, filtrée par dossier |
| `check_api.py` | 14 points : auth, idempotence, 403/409, export CSV, logs sans PII |
| `check_stabilite.py` | sortie stable sur 5 répétitions (écriture + décision de routage) |
| `evals.suites.llm_as_judge` | 35 cas : passed / failed (contre-exemples attendus) / error séparés |

Lancer les tests d'intégration avec la prod simulée (checkpointer Postgres chiffré) :

```powershell
$env:APP_ENV = "prod"
uv run pytest tests/integration/test_checkpointer.py -q
Remove-Item Env:APP_ENV
```

## 8 Go de RAM (WSL2)

Créer ou modifier `%USERPROFILE%\.wslconfig` :

```ini
[wsl2]
memory=3GB
swap=4GB
processors=2
```

Puis fermer et relancer Docker Desktop (`wsl --shutdown` si nécessaire).

Non applicables ici (aucun modèle local, aucun rerank, pas de torch) : `PRELOAD_MODELS`,
`RERANK_ENABLED`, `HF_HUB_OFFLINE`, `TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS`, torch CPU.

## Retour arrière (rollback)

Procédure testée le 2026-12-15 (voir `CHECKLIST.md`, K-04).

### Revenir à la version précédente d'un prompt

1. Avant toute modification, sauvegarder le fichier :

```powershell
Copy-Item prompts\library\supervisor_prompt.py "prompts\library\supervisor_prompt.py.bak"
```

2. Modifier le prompt (texte et/ou `PROMPT_VERSION`), puis vérifier la version chargée :

```powershell
uv run python -c "from prompts.library import version; print(version('supervisor'))"
```

3. Pour revenir en arrière, restaurer la sauvegarde puis relancer le contrôle :

```powershell
Copy-Item prompts\library\supervisor_prompt.py.bak prompts\library\supervisor_prompt.py -Force
uv run python scripts/check_supervisor.py
```

Le script affiche `Version du prompt superviseur : ...` : c'est la preuve que l'ancienne version tourne.
Les journaux `logs/api.log` portent `prompt_version` et `model_version` à chaque appel réussi.

### Revenir au modèle précédent

1. Sauvegarder `.env` :

```powershell
Copy-Item .env ".env.backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
```

2. Remettre dans `.env` l'ancien nom de modèle (uniquement un nom vérifié par `scripts/check_llm.py`)
   dans `GROQ_PRIMARY_MODEL`, puis relancer l'application (`uv run python -m api.main` ou
   `docker compose up -d --force-recreate app`).
3. Vérifier :

```powershell
uv run python scripts/check_llm.py
uv run python scripts/check_supervisor.py
```

Le champ `model_version` de `logs/api.log` montre le modèle qui a répondu.

### Revenir à l'image Docker précédente

`docker compose down` puis `docker compose up -d --build` avec le code de la version voulue
étiquetée (par exemple `comptaflow-api:0.1.0`). Il n'y a pas encore de registre d'images ni
d'historique git distant : conservez une copie du dossier avant mise à jour.

## Sécurité

- `.env` est ignoré par git (`.gitignore`) et par Docker (`.dockerignore`). Aucune clé n'est journalisée.
- Les journaux (`logs/api.log`) sont en JSON, avec `correlation_id`, identifiants hachés et PII masquée.
- La base lit via `comptaflow_ro` (SELECT seulement) ; les écritures passent par `comptaflow_app`.
- L'export CSV vérifie l'approbation en base au moment de produire le fichier (`build_export_csv`).
- Ne jamais committer `.env`, `data/`, `logs/`, ni des pièces réelles.

## Limites connues et non vérifié

- **Déploiement réel chez un cabinet non fait** : pas de serveur Linux dédié, pas de TLS/HTTPS,
  pas de sauvegarde automatique, pas de rotation de clés, pas de supervision/alertes (LATER #132, #159).
- **Installation sur une machine vierge non testée** : tout a été vérifié sur ce poste Windows 11.
- **Fournisseur** : seul Groq est branché (`orchestration/llm.py`). Sur 429, le message du
  fournisseur est lu : limite par minute → pause puis nouvel essai borné ; quota journalier
  (`QUOTA_JOURNALIER`) ou facturation (`FACTURATION`) → arrêt immédiat. Les 5xx et délais
  donnent un essai borné puis le modèle de secours. Tout est prouvé par tests unitaires avec
  client HTTP simulé, pas lors d'une vraie panne fournisseur.
- **Authentification** : clés API (`USER_KEY`/`REVIEWER_KEY`), pas de JWT.
- **Modèle comptable** : plan comptable et données de `db/init/04_seed_dev.sql` fictifs ;
  le référentiel cabinet réel reste `A_CONFIRMER`.
- **PDF scannés** : non lus (marqués `non_lisible`, envoyés à un humain) ; pas d'OCR.
- **Coût** : estimé avec les tarifs publics Groq relevés le 2026-12-14 dans `rules.yaml` ;
  à revérifier avant toute facturation.
- **Écriture** : l'imputation est en code déterministe ; le modèle ne sert qu'au routage
  du superviseur (et au juge d'évaluation).
- **Index trigramme** : présents, mais non choisis par PostgreSQL sur les 9 lignes de démonstration.
- **Webhooks** : vérifiés par les tests d'intégration ; pas d'envoi webhook réel via la pile Docker.

Voir [`docs/architecture.md`](docs/architecture.md) pour la liste complète et la passe
« prompt → fichier ».
