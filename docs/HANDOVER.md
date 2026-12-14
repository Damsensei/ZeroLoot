# Handover

**Objectif actuel** : premier scan réel contrôlé des stores et premier envoi vers un vrai webhook Discord (tous deux avec l'accord de l'utilisateur), puis déploiement sur PROX-DOCKER via Semaphore.

**Terminé**
- Phases 0 et 1 : dépôt, instructions, étude, architecture. D004 (socle) et D005 (déploiement par DMS-PROD et contrat d'image) validés.
- Phase 2 intégrée et vérifiée (backend FastAPI + auth locale D006, frontend React, Dockerfile, CI). Bug de déconnexion corrigé (t8). Revue de sécurité Codex : points mineurs corrigés (t10).
- **Phase 3 intégrée** (13/12/2026, D007) : connecteurs publics Epic, Steam, GOG, migration `0002`, planificateur en processus, API offres/plateformes/scans, limitation du login, UI Offres/Dashboard/Système. Smoke test `scripts/smoke_phase3.py`.
- **Phase 4 intégrée** (14/12/2026, plan Loom omxmgvoay, intégration t11) — décisions dans **D008** :
  - `zeroloot/crypto.py` : chiffrement en enveloppe (KEK = `ZEROLOOT_MASTER_KEY_FILE`, DEK par secret, AES-256-GCM, nonces de 12 octets, AAD usage + id, format `v1.`). Sans clé : 503 sur les secrets, découverte intacte.
  - `zeroloot/discord.py` : client urllib (thread), validation stricte et masquage des URL, 429/rate limit, embeds en français, ≤ 10 embeds par message.
  - Migration `0003` (canaux + outbox, downgrade), `zeroloot/outbox.py` (règles : anti-inondation, rappels J-3/J-1/H-6, résumé hebdo par semaine ISO, dédup), `zeroloot/notifier.py` (worker, backoff, 5 tentatives), `routers/notifications.py` (CRUD canaux, test, send-current, historique, réglages), `system/info.encryption_available`.
  - Frontend : section Notifications dans Paramètres (canaux, préférences, Tester, Envoyer les offres en cours, résumé hebdo, historique, avertissement clé manquante).
  - Revues croisées faites : crypto.py + discord.py relus par Claude (t9), stockage des webhooks + API relus par Codex (t10), constats corrigés.
  - Vérifications t11 : ruff OK, **pytest 142**, eslint OK, typecheck OK, **Vitest 78**, build OK ; contrat d'API aligné sans correction ; **smoke test `scripts/smoke_phase4.py` OK (33 contrôles, faux Discord sur 127.0.0.1)** ; gitleaks : historique et arbre propres. Détail dans docs/CURRENT_STATE.md.

**En cours** : rien en exécution.
- Premier scan réel (14/12/2026) et correctifs : lien Epic des jeux mystère (`productSlug` littéral `"[]"` → page `/free-games`) ; Steam : une remise de 100 % suffit (l'API renvoie parfois `final == initial`) ; GOG : bloc BEM `giveaway` reconnu en plus de `giveaway-banner` (non vérifié sur un vrai cadeau, aucun en cours). Résultat réel : Epic 2, Steam 2 DLC, GOG 0.

**Restant**
1. **Premier scan réel contrôlé** (avec accord explicite) : un seul `POST /api/v1/scans` sur une instance locale lancée avec `ZEROLOOT_SCAN_INTERVAL_HOURS=0`, comparer aux pages officielles, corriger les connecteurs, remplacer les fixtures synthétiques par des réponses réelles anonymisées.
2. **Premier envoi réel vers Discord** (avec accord explicite et un webhook de test fourni par l'utilisateur, jamais écrit dans le dépôt) : « Tester », puis « Envoyer les offres en cours » ; contrôler le rendu des embeds, les en-têtes de rate limit et le comportement d'un webhook supprimé (404).
3. Déploiement par Semaphore (DMS-PROD) : ajouter le secret de clé maîtresse (`ZEROLOOT_MASTER_KEY_FILE`) et `TZ=Europe/Paris` ; vérifier dans l'image que `zoneinfo.ZoneInfo('Europe/Paris')` fonctionne (sinon repli UTC). Créer le compte admin aussitôt après.
4. Jeton de setup optionnel pour le premier lancement.
5. Phase 5 : comptes de plateforme (réutiliser `SecretBox` de D008 pour credentials et sessions), puis ClaimGuard et récupération (phase 6), désactivée par défaut.
6. Rotation de la clé maîtresse (re-chiffrement des DEK) : non prévue, à concevoir avant la phase 5.
7. Tâches VS Code : Start/Stop Dev, Run Tests, Quality Gates, Docker Build. Activer Serena sur le projet ZeroLoot.

**Problèmes connus**
- **Notifications non validées contre un vrai Discord** : tout a été testé avec un faux client et un faux serveur local. Format des embeds, en-têtes `X-RateLimit-*`, corps des 429 et codes des webhooks supprimés viennent de la documentation.
- **Connecteurs non validés contre les vrais stores** : fixtures **synthétiques**. La combinaison Steam `json=1` + `category1=998|21` n'a jamais été testée. Bannière GOG et `discountPercentage` d'Epic tirés de l'étude (LootScraper).
- `uvicorn` en local sans `ZEROLOOT_SCAN_INTERVAL_HOURS=0` déclenche un **scan réel** au démarrage ; si des canaux Discord sont configurés avec une clé valide, les nouvelles offres partent **réellement** vers Discord.
- Fuseau : sous Windows sans paquet `tzdata`, `TZ=Europe/Paris` retombe sur UTC (constaté). Image Docker : `tzdata` non vérifié (pas de Docker en local).
- Perte ou changement de la clé maîtresse = webhooks illisibles (« Webhook illisible »), à ressaisir. Pas de rotation.
- Un message Discord peut être dupliqué si Discord l'accepte mais que la réponse se perd (pas d'idempotence côté webhook).
- Le setup du premier admin reste ouvert tant que personne ne l'a fait : **ne pas exposer l'instance à Internet avant le setup.**
- Limitation du login en mémoire (remise à zéro au redémarrage, IP du proxy derrière un reverse proxy, blocage possible de l'admin 15 min par un tiers).
- Planificateur, worker de notifications et verrous valables pour un seul processus uvicorn (pas de `--workers`).
- Pas de Docker en local : l'image est construite par la CI et sur l'hôte par Ansible.
- La sandbox Codex n'a ni accès à PyPI ni droit de commit Git : dépendances figées à l'avance, commits par Loom. Un worktree neuf n'a pas de `node_modules` : `npm ci --offline` depuis le cache npm.
- Le scan de secrets de Loom bloque les secrets écrits en dur dans les tests : mots de passe et URL de webhook générés à l'exécution (`secrets`).
- Dépôt GitHub public. CGU d'Epic et de GOG non lues (à faire avant le premier scan réel).

**Prochaine action** : l'utilisateur valide (ou non) le premier scan réel contrôlé et le premier envoi vers un webhook Discord de test (« Restant » 1 et 2).
