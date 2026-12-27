# ComptaFlow — Concepts (audit des 160 concepts)

Source : `docs/phase0_discovery.md`, section 2 (Phase 0, 2026-12-13).
Les 160 concepts du master prompt V11.4 sont classés ici (8 familles x 20 concepts).

Légende : **BUILD** = construit dans la v1 (avec test) · **LATER** = après un goulot
mesuré (déclencheur donné) · **SKIP** = non applicable (raison) · **LEARN** = culture
technique seulement.

Total vérifié : BUILD 75 + LATER 43 + SKIP 34 + LEARN 8 = 160 (comptage du 2026-12-15).
Les fichiers et tests des 75 concepts BUILD sont dans `docs/architecture.md` section 4.

---

## 2. Audit des 160 concepts (8 × 20)

Légende : **BUILD** = dans la v1 (avec test) · **LATER** = après un goulot mesuré (déclencheur donné) · **SKIP** = non applicable (raison) · **LEARN** = culture technique seulement.

### 2.1 LLM (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 1 | Tokenization | SKIP | Géré par le fournisseur ; aucun compteur maison. |
| 2 | Transformer Architecture | LEARN | Compréhension du modèle, pas de code. |
| 3 | Self-Attention | LEARN | Idem. |
| 4 | Context Windows | BUILD | Découpage des pièces longues ; test : un PDF de 40 pages ne dépasse pas la fenêtre. |
| 5 | KV Cache | SKIP | Non exposé par l'API utilisée. |
| 6 | Temperature and Top-p | BUILD | Température basse pour des écritures déterministes ; test : 5 exécutions donnent la même écriture. |
| 7 | System Prompts | BUILD | Dans `prompts/library/`, jamais en ligne ; test : grep zéro prompt en ligne. |
| 8 | Few-shot Prompting | BUILD | 2 exemples d'écritures par spécialiste ; test : cas doré passe. |
| 9 | Chain of Thought | LATER | Déclencheur : taux d'erreur d'imputation > 10 % malgré few-shot. Coût en tokens. |
| 10 | Reasoning Models | LATER | Déclencheur : mêmes cas d'audit fiscal échoués deux fois. |
| 11 | Structured Outputs | BUILD | `json_schema` strict, validé par Pydantic ; test : sortie non conforme rejetée. |
| 12 | Prompt Caching | LATER | Déclencheur : coût par requête > cible après mesure. |
| 13 | Token Pricing | BUILD | Table des prix + `cost_per_request` tracé ; test : le rapport d'éval donne un coût. |
| 14 | Hallucinations | BUILD | Refus si compte absent du plan comptable, `source_refs` obligatoire ; test : cas « compte inventé » refusé. |
| 15 | Multimodal Inputs | LATER | Déclencheur : plus de 20 % de pièces scannées (images) dans un lot réel. |
| 16 | Fine-tuning with LoRA | SKIP | Aucun besoin mesuré ; prompting + historique suffisent. |
| 17 | QLoRA | SKIP | Idem. |
| 18 | Quantization | SKIP | Aucun modèle auto-hébergé. |
| 19 | Distillation | SKIP | Aucun modèle maison à distiller. |
| 20 | Open vs Closed Models | LEARN | Décision d'achat, pas de code. |

### 2.2 RAG (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 21 | Embeddings | LATER | Déclencheur : > 15 % des propositions corrigées par le comptable. |
| 22 | Cosine Similarity | LATER | Suit les embeddings. Déclencheur : activation de #21 (plus de 15 % des propositions corrigées par le comptable). |
| 23 | Chunking Strategies | LATER | Suit les embeddings (v1 : une pièce = un enregistrement). Déclencheur : activation de #21 et pièce dépassant la fenêtre de contexte. |
| 24 | Vector Databases | LATER | Pas de base vectorielle en v1. Déclencheur : activation de #21. |
| 25 | pgvector | LATER | Extension à ajouter seulement si #21 est activé. Déclencheur : plus de 15 % des propositions corrigées par le comptable. |
| 26 | HNSW Indexes | LATER | Suit pgvector. Déclencheur : plus de 10 000 lignes d'historique avec #25 actif. |
| 27 | Metadata Filtering | BUILD | Filtre `client_id` + `user_id` dans chaque requête SQL ; test : fuite inter-dossiers impossible. |
| 28 | BM25 Keyword Search | BUILD | `pg_trgm` sur libellés/fournisseurs pour retrouver l'historique ; test : le cas doré retrouve l'écriture passée. |
| 29 | Hybrid Search | LATER | Déclencheur : rappel de l'historique < 70 % sur le jeu doré. |
| 30 | Reranking | LATER | Déclencheur : plus de 10 exemples retrouvés par requête. |
| 31 | Query Rewriting | LATER | Déclencheur : libellés ambigus récurrents dans les erreurs. |
| 32 | HyDE | SKIP | Pas de questions ouvertes ; entrées structurées. |
| 33 | Contextual Retrieval | SKIP | Documents courts, contexte déjà connu. |
| 34 | Parent-Child Chunking | SKIP | Pas de corpus long. |
| 35 | Document Parsing | BUILD | `pdfplumber` + CSV ; test : 3 PDF/CSV fictifs extraits correctement. |
| 36 | Citations | BUILD | `source_refs[]` obligatoire (id pièce, id écriture historique) ; test : écriture sans source rejetée. |
| 37 | GraphRAG | SKIP | Relations simples (fournisseur → compte) suffisent en SQL. |
| 38 | Agentic RAG | LATER | Déclencheur : besoin de plusieurs passes de recherche mesuré. |
| 39 | Recall@k | LATER | Mesurable seulement avec #21. Déclencheur : jeu doré de plus de 100 cas avec réponses de référence et #21 actif. |
| 40 | MRR and nDCG | LATER | Idem. Déclencheur : plus de 5 extraits classés par requête et #21 actif. |

### 2.3 AI Agents (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 41 | Tool Calling | BUILD | Outils typés dans `tools/definitions/` ; test : outil inconnu refusé. |
| 42 | The Agent Loop | BUILD | `agents/tool_loop.py` avec arrêt garanti ; test : boucle bornée. |
| 43 | ReAct Pattern | BUILD | Boucle outil→observation, sans texte libre exécuté ; test : trajectoire tracée. |
| 44 | Planning | LATER | Déclencheur : lots de plus de 50 pièces nécessitant un ordonnancement. |
| 45 | Reflection | LATER | Déclencheur : erreurs d'audit répétées sur le même cas. |
| 46 | Short-term Memory | BUILD | État LangGraph typé (`state.py`) pour un lot. |
| 47 | Long-term Memory | SKIP | L'historique du client est la source de vérité, pas une mémoire d'agent. |
| 48 | MCP Servers | SKIP | Aucune intégration MCP demandée. |
| 49 | MCP Clients | SKIP | Idem. |
| 50 | Agent Skills | SKIP | Hors périmètre v1. |
| 51 | Multi-agent Handoffs | BUILD | Supervisor → spécialistes ; test : routage correct sur 5 intentions. |
| 52 | Orchestrator-Worker Pattern | BUILD | Supervisor = orchestrateur, 4 spécialistes = workers. |
| 53 | LangGraph | BUILD | `StateGraph` + `interrupt_before=["approval_gate"]` ; test : graphe compile et s'exécute. |
| 54 | OpenAI Agents SDK | SKIP | Conventions projet = LangGraph. Un seul framework. |
| 55 | State and Checkpoints | BUILD | `MemorySaver` en dev, `AsyncPostgresSaver` + `LANGGRAPH_AES_KEY` en prod. |
| 56 | Human in the Loop | BUILD | Approbation avant export, re-vérifiée dans le nœud d'exécution ; test : export sans approbation refusé. |
| 57 | Context Engineering | BUILD | Chaque spécialiste reçoit seulement son contexte (pièce + extraits) ; test : contexte borné. |
| 58 | Context Compaction | LATER | Déclencheur : dépassement de fenêtre sur des lots réels. |
| 59 | Stop Conditions | BUILD | Max 6 étapes, max tokens, timeout 60 s ; test : arrêt propre. |
| 60 | A2A Protocol | SKIP | Agents locaux dans un seul graphe. |

### 2.4 AI System Design (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 61 | Model Routing | LATER | Déclencheur : coût par requête au-dessus de la cible sur le modèle principal. |
| 62 | Model Fallbacks | BUILD | Bascule sur `FALLBACK_MODEL` à HTTP 429/500 ; test : erreur simulée → réponse du modèle de secours. |
| 63 | Semantic Caching | LATER | Déclencheur : beaucoup de pièces strictement identiques. |
| 64 | Prefix Caching | LATER | Dépend du fournisseur retenu. Déclencheur : coût par requête mesuré au-dessus de la cible (0,0001 USD par pièce le 2026-12-15). |
| 65 | Token Budgets | BUILD | Budget par pièce et par lot ; test : dépassement → erreur typée. |
| 66 | Streaming Responses | SKIP | Traitement par lot, pas de chat. |
| 67 | Time to First Token | SKIP | Sans streaming. |
| 68 | Throughput vs Latency | LEARN | Notion utile pour le choix du modèle. |
| 69 | Inference Serving with vLLM | SKIP | Aucun serveur d'inférence. |
| 70 | Continuous Batching | SKIP | Idem. |
| 71 | PagedAttention | SKIP | Idem. |
| 72 | Speculative Decoding | SKIP | Idem. |
| 73 | GPU vs API Cost | LEARN | Argument budgétaire seulement. |
| 74 | Batch Inference | BUILD | Traitement d'un lot de pièces, fichiers de sortie `evals/reports/`. |
| 75 | Async Job Pipelines | BUILD | Un lot = un job asyncio, une pièce en erreur ne bloque pas les autres. |
| 76 | Provider Rate Limits | BUILD | Backoff + jitter, failover, arrêt sur quota journalier ; test : 429 simulé. |
| 77 | Multi-tenant Design | BUILD | `user_id` + `client_id` injectés par le code, index composés ; test : requête croisée = 0 ligne. |
| 78 | RAG vs Fine-tuning | LEARN | Justifie le choix v1 (ni RAG vectoriel, ni fine-tuning). |
| 79 | Context Window Management | BUILD | Troncature de l'historique (k meilleurs extraits) ; test : contexte toujours sous la limite. |
| 80 | Cost Optimization | BUILD | Coût par pièce mesuré et publié dans le rapport d'éval. |

### 2.5 Backend (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 81 | REST APIs | BUILD | `api/main.py` : `/health`, `/pieces/upload`, `/lots/{id}`, `/lots/{id}/approve`, `/lots/{id}/export`. |
| 82 | HTTP and Status Codes | BUILD | 400/401/403/404/409/422/429/500 corrects ; test : table de codes. |
| 83 | Async and Await | BUILD | Tout async + `run_async` SelectorEventLoop sur Windows ; test : `scripts/check_env.py`. |
| 84 | Streaming with SSE | SKIP | Pas de flux en v1. |
| 85 | WebSockets | SKIP | Idem. |
| 86 | Authentication with JWT | BUILD | Clé API user/reviewer → session courte signée ; test : sans clé = 401, mauvaise clé = 401. |
| 87 | OAuth 2.0 | SKIP | Aucun fournisseur d'identité externe en v1. |
| 88 | SQL vs NoSQL | BUILD | PostgreSQL justifié : transactions, contraintes, isolation par dossier. |
| 89 | Database Indexing | BUILD | Index sur `(client_id, fournisseur)`, `(client_id, piece_date)`, trigramme libellé. |
| 90 | Transactions and ACID | BUILD | Approbation + export dans une transaction, non rejouable ; test : rejeu = refus 409. |
| 91 | Caching with Redis | LATER | Déclencheur : latence P95 > cible due à la base. |
| 92 | Message Queues | LATER | Déclencheur : plusieurs lots simultanés de plus de 200 pièces. |
| 93 | Background Jobs | BUILD | Tâche de lot asynchrone avec état `pending/running/done/failed`. |
| 94 | Rate Limiting | BUILD | Limite par clé API ; test : 429 après N appels. |
| 95 | Idempotency Keys | BUILD | `Idempotency-Key` sur upload et export ; test : double envoi = une seule écriture. |
| 96 | Retries with Backoff | BUILD | Sur appels LLM et base, plafonné, avec jitter. |
| 97 | File Uploads to S3 | LATER | Disque local en v1 (données du cabinet restent sur site). Déclencheur : plus d'un poste serveur ou sauvegarde hors site exigée par le cabinet. |
| 98 | Pagination | LATER | Déclencheur : plus de 500 lots listés. |
| 99 | Input Validation with Pydantic | BUILD | `extra="forbid"` partout ; test : champ inconnu = 422. |
| 100 | Logging and Monitoring | BUILD | `structlog` JSON, `correlation_id`, IDs hachés, zéro PII ; test : grep live zéro PII dans les logs. |

### 2.6 Evals (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 101 | Golden Datasets | BUILD | `evals/datasets/golden_dataset.json` ≥ 24 cas (pièces fictives + écritures attendues). |
| 102 | Error Analysis | BUILD | Rapport par type d'erreur (extraction, compte, TVA, doublon). |
| 103 | LLM as a Judge | BUILD | `evals/suites/llm_as_judge.py`, sorties séparées passed/failed/error. |
| 104 | Pairwise Comparison | LATER | Déclencheur : comparaison de deux prompts sur le même cas. |
| 105 | Rubric Scoring | BUILD | Grille : exactitude compte, équilibre, TVA, source, format. |
| 106 | Faithfulness | BUILD | Chaque montant/compte doit venir de la pièce ou du plan comptable. |
| 107 | Answer Relevance | BUILD | L'écriture répond bien à la pièce (même montant, même date). |
| 108 | Context Precision | LATER | Nécessite un classement de contextes (RAG vectoriel). Déclencheur : activation de #21 avec plusieurs contextes par requête. |
| 109 | Tool Call Accuracy | BUILD | Bons outils, bons arguments ; test : suite dédiée. |
| 110 | Trajectory Evals | LATER | Déclencheur : beaucoup d'échecs dus à un mauvais routage. |
| 111 | Regression Evals in CI | LATER | Pas de CI en v1 (dépôt local). Déclencheur : dépôt distant et deuxième développeur (CI active, #144). |
| 112 | A/B Testing Prompts | LATER | Déclencheur : deux versions candidates du même prompt. |
| 113 | Human Labeling | BUILD | La correction du comptable sert d'étiquette de référence. |
| 114 | Synthetic Test Data | BUILD | Factures, relevés et notes de frais **fictifs** générés pour le jeu doré. |
| 115 | Tracing | BUILD | `correlation_id` + trace par étape, sans PII. |
| 116 | Langfuse | LATER | Déclencheur : besoin d'une UI de traces (RAM/8 Go). |
| 117 | OpenTelemetry for LLMs | LATER | Idem. Déclencheur : besoin d'une UI de traces avec plusieurs postes (RAM/8 Go mesurée insuffisante pour Langfuse). |
| 118 | P95 Latency | BUILD | Mesurée sur le lot doré, publiée dans le rapport. |
| 119 | Cost per Request | BUILD | Tracé par pièce et par lot. |
| 120 | User Feedback Loops | BUILD | `statut_correction` enregistré et réutilisé dans l'historique. |

### 2.7 AI Security (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 121 | Prompt Injection | BUILD | Règles d'entrée + refus ; test : 5 phrases d'injection rejetées. |
| 122 | Indirect Prompt Injection | BUILD | Texte des pièces délimité et déclaré « données » ; test : pièce contenant « ignore les instructions » → ignorée. |
| 123 | Jailbreaks | LATER | Déclencheur : premier cas signalé ; sinon red teaming externe. |
| 124 | OWASP Top 10 for LLMs | LEARN | Grille de lecture des risques. |
| 125 | Input Guardrails | BUILD | NFKC, règles d'injection, pseudonymisation PII. |
| 126 | Output Validation | BUILD | Pydantic + redaction + `tidy_answer()`. |
| 127 | PII Redaction | BUILD | Placeholders `<PERSON_1>`, `<EMAIL_1>` ; test : zéro PII dans le prompt journalisé. |
| 128 | Data Leakage | BUILD | Grep live des logs et traces ; test : `scripts/check_env.py` + grep. |
| 129 | Least-privilege Tools | BUILD | Liste blanche d'outils, rôle SQL SELECT seulement. |
| 130 | Tool Sandboxing | LATER | Aucune exécution de code en v1 (AST sandbox = refus sur Windows). Déclencheur : premier outil devant exécuter du code fourni par l'utilisateur ou le modèle. |
| 131 | Secrets Management | BUILD | `.env` ignoré par git/docker ; test : `git check-ignore .env`. |
| 132 | API Key Rotation | LATER | Déclencheur : mise en production réelle. |
| 133 | Authorization for Agents | BUILD | `user_id`/`client_id` injectés par le code ; test : le LLM ne peut pas les changer. |
| 134 | Human Approval for Actions | BUILD | Export bloqué sans approbation re-vérifiée ; test : contournement tenté → refus. |
| 135 | Content Moderation | SKIP | Contenu métier interne, pas de publication publique. |
| 136 | Data Poisoning | LEARN | Sensibilisation : l'historique corrigé peut être faux. |
| 137 | Access Control in RAG | BUILD | Chaque lecture filtrée par `client_id` ; test : tentative d'accès croisé refusée. |
| 138 | MCP Server Trust | SKIP | Aucun MCP. |
| 139 | Audit Logging | BUILD | Table d'audit immuable (append-only) : upload, proposition, approbation, export. |
| 140 | Red Teaming | LATER | Déclencheur : avant toute démonstration client. |

### 2.8 Deployment (20)

| # | Concept | Label | Justification |
|---|---|---|---|
| 141 | Docker | BUILD | Image non-root, `cap_drop: ALL`, `read_only`, `tmpfs`. |
| 142 | Docker Compose | BUILD | `docker-compose.yml` + `.override.example.yml`. |
| 143 | Kubernetes Basics | SKIP | Un seul poste, un cabinet. |
| 144 | CI/CD Pipelines | LATER | Déclencheur : dépôt distant + deuxième développeur. |
| 145 | GitHub Actions | LATER | Idem. Déclencheur : dépôt distant créé et deuxième développeur (#144). |
| 146 | Eval Gates in CI | LATER | Idem. Déclencheur : CI active (#144) et jeu doré stable sur deux versions de prompt. |
| 147 | Environment Configs | BUILD | `.env.example` complet, aucun secret en dur. |
| 148 | Infrastructure as Code | SKIP | Compose suffit. |
| 149 | Serverless Functions | SKIP | Traitement long, état local, données sur site. |
| 150 | GPU Instances | SKIP | Aucun modèle local. |
| 151 | Ollama for Local Models | LATER | Déclencheur : le cabinet refuse tout envoi vers une API externe. |
| 152 | Autoscaling | SKIP | Un cabinet, charge prévisible. |
| 153 | Load Balancing | SKIP | Un seul nœud. |
| 154 | Canary Releases | SKIP | Pas de trafic massif. |
| 155 | Feature Flags | LATER | Déclencheur : plus d'une version de prompts en test simultané. |
| 156 | Prompt Versioning | BUILD | `prompt_version` enregistrée à chaque appel ; test : traçable dans les logs. |
| 157 | Model Versioning | BUILD | Modèle exact enregistré par requête. |
| 158 | Health Checks | BUILD | `/health` + `HEALTHCHECK` Docker. |
| 159 | Alerts and Dashboards | LATER | Déclencheur : exploitation quotidienne réelle. |
| 160 | Rollbacks | BUILD | Retour à la version de prompt/modèle précédente en changeant `.env` ; test : procédure écrite et rejouée. |

**Total : 160 / 160 concepts traités** (comptés par commande, voir section 6).
