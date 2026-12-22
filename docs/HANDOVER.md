# Handover

**Objectif actuel** : validations réelles contrôlées (scan des stores, webhook Discord de test, vérification de possession avec la clé Web API Steam de l'utilisateur — chacune avec son accord explicite), puis déploiement sur PROX-DOCKER via Semaphore.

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
- **Phase 5 partielle intégrée** (14/12/2026, plan Loom omxnq7ilz, intégration t6) — décisions dans **D009** :
  - Migration `0004` (`platform_accounts`, `ownership`), `zeroloot/steam_api.py` (GetOwnedGames, urllib, sans `appids_filter`), `zeroloot/ownership.py` (règles owned/not_owned/unknown, DLC toujours inconnus, vérification après scan avant notifications, `notify_skip_owned` activé par défaut), `routers/accounts.py` (CRUD, check 202, réglages), champ `account_ownership` des offres.
  - Frontend : section Comptes dans Paramètres, badges de possession et filtre « Masquer les offres possédées » sur la page Offres.
  - Revues croisées : `steam_api.py` relu par Claude (t4, 4 constats corrigés) ; backend comptes/possession relu par Codex (t5, 6 constats corrigés avec tests).
  - Vérifications t6 : ruff OK, **pytest 205**, eslint OK, typecheck OK, **Vitest 94**, build OK ; contrat d'API aligné sans correction ; **smoke test `scripts/smoke_phase5.py` OK (34 contrôles, faux Steam et faux Discord sur 127.0.0.1)** ; `smoke_phase3.py` mis à jour (champ `account_ownership`) et OK ; gitleaks : historique et arbre propres. Détail dans docs/CURRENT_STATE.md.

**En cours** : rien en exécution.
- Premier scan réel (14/12/2026) et correctifs : lien Epic des jeux mystère (`productSlug` littéral `"[]"` → page `/free-games`) ; Steam : une remise de 100 % suffit (l'API renvoie parfois `final == initial`) ; GOG : bloc BEM `giveaway` reconnu en plus de `giveaway-banner` (non vérifié sur un vrai cadeau, aucun en cours). Résultat réel : Epic 2, Steam 2 DLC, GOG 0.
- Phase 7 entamée : connecteur itch.io (D010), 18 offres réelles trouvées le 14/12/2026.
- Marquage manuel des offres (D011, 22/12/2026) : boutons « Je l'ai déjà » / « Ignorer » sur la page Offres, migration `0005`, offres marquées exclues des annonces et rappels. pytest 221, Vitest 99.

**Restant**
1. **Premier scan réel contrôlé** (avec accord explicite) : un seul `POST /api/v1/scans` sur une instance locale lancée avec `ZEROLOOT_SCAN_INTERVAL_HOURS=0`, comparer aux pages officielles, corriger les connecteurs, remplacer les fixtures synthétiques par des réponses réelles anonymisées.
2. **Premier envoi réel vers Discord** (avec accord explicite et un webhook de test fourni par l'utilisateur, jamais écrit dans le dépôt) : « Tester », puis « Envoyer les offres en cours » ; contrôler le rendu des embeds, les en-têtes de rate limit et le comportement d'un webhook supprimé (404).
3. Déploiement par Semaphore (DMS-PROD) : ajouter le secret de clé maîtresse (`ZEROLOOT_MASTER_KEY_FILE`) et `TZ=Europe/Paris` ; vérifier dans l'image que `zoneinfo.ZoneInfo('Europe/Paris')` fonctionne (sinon repli UTC). Créer le compte admin aussitôt après.
4. Jeton de setup optionnel pour le premier lancement.
5. **Première vérification de possession réelle** (avec accord explicite, clé Web API et SteamID fournis par l'utilisateur au moment du test, jamais écrits dans le dépôt ni dans un prompt) : un compte, « Vérifier », comparer à la bibliothèque, observer la réponse d'une bibliothèque privée et d'une clé révoquée (401/403).
6. Suite de la phase 5 : écran de modification d'un compte existant (l'API `PATCH` existe), sessions/cookies de store, MFA interactif, Epic/GOG (aucune API officielle de possession) ; puis ClaimGuard et récupération (phase 6), désactivée par défaut.
7. Rotation de la clé maîtresse (re-chiffrement des DEK) : non prévue, à concevoir avant les sessions de store.
8. Tâches VS Code : Start/Stop Dev, Run Tests, Quality Gates, Docker Build. Activer Serena sur le projet ZeroLoot.

**Problèmes connus**
- **Possession Steam non validée contre la vraie API** : tests et smoke test sur faux serveur local ; formats de réponse (bibliothèque privée, `game_count`) et codes 401/403/429 tirés de la documentation. Une clé Web API personnelle est requise (pas de résolution de vanity URL). Bibliothèque privée ⇒ « Inconnu » ; DLC toujours « Inconnu » (GetOwnedGames ne les liste pas). Pas d'écran de modification d'un compte existant. Désactiver `notify_skip_owned` fait annoncer au scan suivant les offres possédées écartées jusque-là (une fois).
- **Notifications non validées contre un vrai Discord** : tout a été testé avec un faux client et un faux serveur local. Format des embeds, en-têtes `X-RateLimit-*`, corps des 429 et codes des webhooks supprimés viennent de la documentation.
- **Connecteurs non validés contre les vrais stores** : fixtures **synthétiques**. La combinaison Steam `json=1` + `category1=998|21` n'a jamais été testée. Bannière GOG et `discountPercentage` d'Epic tirés de l'étude (LootScraper).
- `uvicorn` en local sans `ZEROLOOT_SCAN_INTERVAL_HOURS=0` déclenche un **scan réel** au démarrage ; si des canaux Discord sont configurés avec une clé valide, les nouvelles offres partent **réellement** vers Discord.
- Fuseau : sous Windows sans paquet `tzdata`, `TZ=Europe/Paris` retombe sur UTC (constaté). Image Docker : `tzdata` non vérifié (pas de Docker en local).
- Perte ou changement de la clé maîtresse = webhooks et clés Steam illisibles (« Webhook illisible », « Clé illisible : ressaisissez-la »), à ressaisir. Pas de rotation.
- Un message Discord peut être dupliqué si Discord l'accepte mais que la réponse se perd (pas d'idempotence côté webhook).
- Le setup du premier admin reste ouvert tant que personne ne l'a fait : **ne pas exposer l'instance à Internet avant le setup.**
- Limitation du login en mémoire (remise à zéro au redémarrage, IP du proxy derrière un reverse proxy, blocage possible de l'admin 15 min par un tiers).
- Planificateur, worker de notifications et verrous valables pour un seul processus uvicorn (pas de `--workers`).
- Pas de Docker en local : l'image est construite par la CI et sur l'hôte par Ansible.
- La sandbox Codex n'a ni accès à PyPI ni droit de commit Git : dépendances figées à l'avance, commits par Loom. Un worktree neuf n'a pas de `node_modules` : `npm ci --offline` depuis le cache npm.
- Le scan de secrets de Loom bloque les secrets écrits en dur dans les tests : mots de passe et URL de webhook générés à l'exécution (`secrets`).
- Dépôt GitHub public. CGU d'Epic et de GOG non lues (à faire avant le premier scan réel).

**Prochaine action** : l'utilisateur valide (ou non) le premier scan réel contrôlé, le premier envoi vers un webhook Discord de test et la première vérification de possession avec sa clé Web API Steam (« Restant » 1, 2 et 5).
