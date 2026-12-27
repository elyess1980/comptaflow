# ComptaFlow — Progression et continuité

Dernière mise à jour : 2026-12-15 (étape 11 terminée + corrections master prompt V11.4).

Ce fichier suit la section 20.1 du master prompt : étape en cours, travail vérifié,
travail non vérifié, blocages, prochaine action. Il permet de reprendre le projet dans
une nouvelle conversation.

## Documents de continuité à fournir dans une nouvelle conversation

1. `docs/progress.md` (ce fichier)
2. `CHECKLIST.md` (exigences et résultats observés)
3. `docs/decisions.md` (registre des décisions)
4. `docs/business_rules.md` (règles métier)
5. `docs/concepts.md` et `docs/architecture.md` (références)

Ne jamais mettre de secret ni de donnée personnelle dans ces documents.

## État actuel

- **Étape en cours** : aucune. Les étapes 0 à 11 sont terminées ; les 6 corrections du
  master prompt V11.4 sont appliquées et vérifiées.
- **Niveau de maturité** : READY FOR DEVELOPMENT (règles validées, architecture et plan
  approuvés, code local vérifié). Pas encore READY FOR CONTROLLED PRODUCTION : le
  déploiement réel n'est pas fait.

## Travail vérifié (preuves exécutées)

- `uv run pytest -q` → **159 passed** (2026-12-15, après les corrections V11.4).
- `tests/unit/test_fallback.py` → 8 passed (bascule secours, réessais bornés, 429 minute /
  quota journalier / facturation).
- Bonus déjà vérifié avant les corrections V11.4 : `scripts/check_api.py` 14/14,
  `scripts/check_supervisor.py` 5/5, `scripts/check_historique.py`, `scripts/check_stabilite.py`,
  `scripts/check_db.py`, `uv lock --check`, checkpointer prod 7 passed, évaluation 31/4/0,
  logs sans PII, rollback prompt et modèle.
- Docker : `docker compose config -q` OK ; pile `comptaflow-db` et `comptaflow-app`
  relancée avec limites de ressources (1 Go, 1 CPU, 256 processus par service) — voir
  `docs/architecture.md` section 1 pour le résultat observé.

## Travail non vérifié (NOT verified)

- Déploiement réel chez un cabinet : serveur, TLS/HTTPS, reverse proxy, sauvegardes,
  rotation des clés, supervision et alertes.
- Installation sur une machine vierge et sur Linux.
- Panne fournisseur réelle : seule la simulation (faux client HTTP) est prouvée.
- Index trigramme à volume réel (non choisis sur 9 lignes de démonstration).
- Authentification JWT (clés API à la place).
- Limiteur de débit multi-instances.
- Webhook réel via la pile Docker.
- Facturation et coût réel par client (estimation sur tarifs publics du 2026-12-14).
- Fournisseurs autres que Groq.
- Spécialistes pilotés par le modèle en production (imputation déterministe).
- PDF scannés / OCR / arabe.
- Test de charge.
- Parcours complet cliqué dans un navigateur par une personne non développeuse.
- Points de la section 8.3 du master prompt (vente) : licences, conditions Groq,
  obligations légales du pays, support et incidents, restauration testée.

## Blocages

- Aucun blocage technique.
- Prérequis local : Docker Desktop doit rester ouvert pour la base `comptaflow-db`.

## Prochaine action

Mise en service réelle dans le cabinet, étape par étape : installer sur la machine cible,
mettre HTTPS, sauvegardes, rotation de clés et supervision, puis faire tester le parcours
complet par une personne non développeuse. Commencer par le point 1 : choisir la machine
et le système (Linux ou Windows) qui hébergera la pile.

## Défauts connus

Aucun défaut critique ouvert. Limites assumées : voir `docs/architecture.md` section 2.
Dépôt git sans commit (sauvegarde par copies) ; mémoire des limites du limiteur de débit.
