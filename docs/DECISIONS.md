# Décisions (ADR courts)

## D001 — 2026-12-13 — Dépôt indépendant à côté de DMS-PROD
`C:\Users\Dams\Github\ZeroLoot`, dépôt Git autonome, sans lien avec DMS-PROD ni avec les autres dépôts.

## D002 — 2026-12-13 — Orchestration : Loom via le CLI, sans MCP pour l'instant
Le daemon Loom 2.1.0 tourne, et `loom init` détecte claude-code, codex et opencode. Le MCP Loom n'est enregistré ni dans Claude ni dans Codex : `loom connect` modifierait leur configuration globale, ce qui demande l'accord de l'utilisateur. Le CLI (`loom orchestrate`, `loom review`, `loom spawn`) suffit, donc rien n'est bloqué. Pour l'étude préalable (lecture seule, fichiers distincts, sans conflit possible), on a lancé directement `codex exec` et un sous-agent Claude : c'est moins coûteux qu'un orchestrateur Loom qui planifie.

## D003 — 2026-12-13 — Mode par défaut BALANCED
2 workers (Claude Code et Codex), délégation sur un seul niveau, branche `integration` pour intégrer.

## D004 — 2026-12-13 — Socle applicatif validé
Validé par l'utilisateur, sans modification : Python 3.12 + FastAPI, SQLite (WAL) + SQLAlchemy/Alembic, React + TypeScript + Vite servi en statique par le backend. Monolithe modulaire dans un seul conteneur, ClaimGuard, récupération automatique désactivée par défaut. Détail : docs/architecture/ARCHITECTURE_DECISION.md. Phase 2 lancée par un plan Loom BALANCED (Claude orchestrateur, workers Claude et Codex).

## D005 — 2026-12-13 — Déploiement par Semaphore/Ansible dans DMS-PROD
Le déploiement vit dans DMS-PROD (`ANSIBLE/playbooks/docker/projects/zeroloot`, entrée `zeroloot` du catalogue Semaphore, cible `docker_media` → PROX-DOCKER .162, port 10030). Le playbook clone ce dépôt sur l'hôte et construit l'image. ZeroLoot ne contient aucun fichier de déploiement propre au homelab. Contrat imposé à l'image :
- `Dockerfile` à la racine du dépôt ;
- HTTP sur le port 8000 du conteneur, `GET /health` → 200, `python` disponible (healthcheck) ;
- utilisateur non root UID 10001 ;
- données dans `ZEROLOOT_DATA_DIR=/data` (volume) ;
- clé maîtresse lue depuis le fichier `ZEROLOOT_MASTER_KEY_FILE` (32 octets en base64) ;
- racine en lecture seule, écriture uniquement dans `/data` et `/tmp`.

## D006 — 2026-12-13 — Authentification locale de l'interface et service de la SPA par le backend
- **Compte unique** : un seul administrateur, créé au premier lancement depuis un écran de setup (`POST /api/v1/auth/setup`).
  - La création est sérialisée par `BEGIN IMMEDIATE`. Une fois le compte créé, la route renvoie 409.
  - Pas de compte par défaut ni de mot de passe initial dans la configuration.
  - Conséquence : tant que le setup n'est pas fait, toute personne qui atteint l'instance peut créer le compte. Ne pas exposer l'instance avant le setup.
- **Mots de passe** : hachés en argon2 (`argon2-cffi`, paramètres par défaut), 12 caractères au minimum.
  - Le login renvoie une erreur générique et vérifie un hachage factice quand l'utilisateur est inconnu.
  - Les erreurs de validation ne renvoient jamais les champs soumis.
- **Sessions côté serveur** : table `ui_sessions`, durée de 7 jours.
  - Le jeton aléatoire (`secrets.token_urlsafe(32)`) n'est stocké que sous forme de SHA-256.
  - Il est transmis dans le cookie `zeroloot_session` : `HttpOnly`, `SameSite=Strict`, `Path=/`, et `Secure` si `ZEROLOOT_COOKIE_SECURE=true`.
  - Les POST d'authentification exigent `application/json`. Avec `SameSite=Strict`, cela fait office de protection CSRF de base.
  - Les réponses `/api/*` portent `Cache-Control: no-store`.
- **SPA servie par le backend** : FastAPI sert le build Vite depuis `ZEROLOOT_STATIC_DIR`.
  - Le fichier demandé est servi s'il existe sous la racine (contrôle anti-traversée), sinon `index.html` en repli pour le routage côté client.
  - `/api/*` et `/health` ne passent jamais par ce repli (404 JSON).
  - Un seul conteneur, une seule origine : pas de CORS.
- Raisons : simplicité en self-hosted (une instance, un administrateur), aucun secret par défaut, déploiement mono-conteneur conforme à D004 et D005. Le multi-utilisateur et le SSO ou un proxy d'authentification restent possibles plus tard.
