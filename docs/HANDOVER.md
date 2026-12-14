# Handover

**Objectif actuel** : premier scan réel contrôlé des stores (validé par l'utilisateur), puis déploiement sur PROX-DOCKER via Semaphore et phase 4 (notifications Discord).

**Terminé**
- Phases 0 et 1 : dépôt, instructions, étude, architecture. D004 (socle) et D005 (déploiement par DMS-PROD et contrat d'image) validés.
- Phase 2 intégrée et vérifiée (backend FastAPI + auth locale D006, frontend React, Dockerfile, CI). Bug de déconnexion corrigé (t8). Revue de sécurité Codex : points mineurs corrigés (t10).
- **Phase 3 intégrée (plan Loom, tâches t1 à t5, intégration t4 le 13/12/2026)** — décisions dans D007 :
  - Connecteurs publics Epic, Steam, GOG en bibliothèque standard, filtres de faux positifs, 403/429/CAPTCHA → `degraded` sans nouvelle tentative.
  - Migration `0002` (offres enrichies, statut calculé, dédup `(plateforme, external_id)`, historique conservé, `scan_runs`, état par connecteur).
  - Planificateur en processus (`ZEROLOOT_SCAN_INTERVAL_HOURS`, défaut 6, `0` = désactivé), verrou, scan au démarrage, erreurs isolées.
  - API `GET /offers`, `GET /platforms`, `GET /scans`, `POST /scans` (202/409).
  - Limitation des tentatives de connexion (5 échecs par nom, 20 par IP sur 15 min, 429 + `Retry-After`).
  - UI : Offres, Dashboard, Système (« Scanner maintenant »).
  - Vérifications t4 : ruff OK, pytest 51, eslint OK, typecheck OK, Vitest 63, build OK ; contrat d'API aligné ; smoke test hors ligne `scripts/smoke_phase3.py` OK (202, 409, 429, dédup) ; gitleaks : historique propre, seuls 2 faux positifs dans `.venv`. CI : le conteneur du job docker démarre avec `ZEROLOOT_SCAN_INTERVAL_HOURS=0` pour ne jamais contacter les stores. Détail dans docs/CURRENT_STATE.md.

**En cours** : rien en exécution.

**Restant**
1. **Premier scan réel contrôlé** (avec accord explicite de l'utilisateur) : un seul `POST /api/v1/scans` sur une instance locale lancée avec `ZEROLOOT_SCAN_INTERVAL_HOURS=0`, puis comparer les offres obtenues aux pages officielles et corriger les connecteurs. Remplacer ensuite les fixtures synthétiques par des réponses réelles anonymisées.
2. Déploiement par Semaphore (DMS-PROD, commit 133dce0 poussé) : synchroniseur, puis « Docker | Installer un projet » → ZeroLoot. Créer le compte admin aussitôt après.
3. Phase 4 : notifications Discord (webhooks, rappels J-3/J-1/H-6, résumé hebdomadaire, déduplication).
4. Jeton de setup optionnel pour le premier lancement (fourni par l'environnement, exigé par `/api/v1/auth/setup` s'il est configuré).
5. ClaimGuard (contrôle « total = 0 », arrêt et passage en manuel en cas de doute), puis la récupération, désactivée par défaut.
6. Chiffrement AES-256-GCM des credentials et sessions de plateforme, clé lue depuis `ZEROLOOT_MASTER_KEY_FILE`.
7. Tâches VS Code : Start/Stop Dev, Run Tests, Quality Gates, Docker Build.
8. Activer Serena sur le projet ZeroLoot.

**Problèmes connus**
- **Connecteurs non validés contre les vrais stores** : aucun appel réseau n'a été fait, les fixtures sont **synthétiques**. La combinaison Steam `json=1` + `category1=998|21` n'a jamais été testée. Le format de la bannière GOG et le sens de `discountPercentage` chez Epic viennent de l'étude (LootScraper), pas d'une observation directe récente.
- `uvicorn` en local sans `ZEROLOOT_SCAN_INTERVAL_HOURS=0` déclenche un **scan réel** au démarrage : ne pas lancer sans accord tant que le point 1 n'est pas fait.
- Le setup du premier admin reste ouvert tant que personne ne l'a fait : quiconque atteint l'instance peut créer le compte. **Ne pas exposer l'instance à Internet avant le setup.**
- Limitation du login en mémoire : remise à zéro à chaque redémarrage. Derrière un reverse proxy, l'IP vue est celle du proxy (compteur IP partagé). Un tiers peut bloquer temporairement (15 min) la connexion de l'admin en échouant 5 fois avec son nom.
- Planificateur et verrou valables pour un seul processus uvicorn (pas de `--workers`).
- Pas de Docker en local : l'image est construite par la CI et sur l'hôte par Ansible.
- La sandbox Codex n'a ni accès à PyPI ni droit de commit Git : dépendances figées à l'avance, commits par Loom.
- Le scan de secrets de Loom bloque les mots de passe écrits en dur dans les tests : les générer à l'exécution (`secrets.token_urlsafe`).
- Dépôt GitHub public. CGU d'Epic et de GOG non lues (à faire avant le premier scan réel).

**Prochaine action** : l'utilisateur valide (ou non) le premier scan réel contrôlé décrit dans « Restant » 1.

## Reprise phase 4 (état au 14/12/2026, ~01 h)

- **En production (main poussé, CI verte)** : phases 2 et 3, plus correctifs du premier scan réel (`6b4fef6` lien Epic des jeux mystère → `/free-games` ; `0dd409d` Steam : remise de 100 % suffit car l'API renvoie parfois `final == initial` ; GOG : bloc BEM `giveaway` en plus de `giveaway-banner`). Vérifié contre les vrais stores : Epic 2, Steam 2 DLC, GOG 0 (aucun cadeau en cours, détection du bloc réel non vérifiée faute de cadeau).
- `9ee6af4` : dépendance `cryptography` 51 ajoutée et verrouillée (pour D004/phase 4).
- **Run Loom `omxmgvoay` (phase 4, notifications Discord) interrompu, NON fusionné** : les workers claude-code ont atteint la limite de dépense de l'organisation.
  - Fait : t1 (Codex) `crypto.py` (enveloppe AES-256-GCM, format `v1.`) + `discord.py` (validation stricte des URL, 429, embeds) + tests ; t2 (Claude) migration 0003 + outbox + règles (anti-inondation, rappels J-3/J-1/H-6, résumé hebdo) + tests. Présents sur la branche `loom/orchestra/omxmgvoay/main` (worktree `integration`).
  - Non faits (aucun fichier) : t3 worker + API + câblage, t4 frontend Paramètres > Notifications, t5 revue croisée de crypto/discord par Claude ; t6 (revue Codex de t3) sans objet tant que t3 n'existe pas.
  - Reprise : relancer t3, t4, t5 (relancer le run ou reprendre à la main depuis la branche), puis t6 et l'intégration (lint/tests, smoke test hors ligne, gitleaks, D008, docs). Les briefs complets sont dans `loom orchestra omxmgvoay`.
- Point à vérifier en CI : présence de tzdata dans l'image python:3.12-slim pour `TZ=Europe/Paris` (sinon repli UTC prévu par le brief t3).
