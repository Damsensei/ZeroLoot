# État actuel — 14/12/2026 (intégration de la phase 4)

Phases 0 à 2 terminées. Phase 3 (découverte MVP sans compte : Epic, Steam, GOG) intégrée et vérifiée **en local, hors ligne, sur fixtures synthétiques**. Les connecteurs n'ont **jamais** été exécutés contre les vrais stores. Phase 4 (notifications Discord, chiffrement en enveloppe des webhooks, D008) intégrée et vérifiée **hors ligne, contre un faux Discord local** : **aucun envoi vers un vrai Discord**. Déploiement géré dans DMS-PROD (D005).

## Stack (D004)
- Backend `src/backend/` : Python 3.12, FastAPI, SQLAlchemy, Alembic, SQLite en WAL, argon2-cffi, cryptography (AES-256-GCM), uvicorn. Projet uv (`pyproject.toml`, `uv.lock`), ruff, pytest. Aucune dépendance ajoutée en phases 3 et 4 (connecteurs et client Discord en bibliothèque standard ; `cryptography` était déjà verrouillé).
- Frontend `src/frontend/` : React 19, TypeScript, Vite 8, React Router, ESLint, Vitest + jsdom. Node ≥ 22.22 (`.nvmrc` = 22). Aucune dépendance ajoutée en phases 3 et 4.
- `Dockerfile` multi-étapes à la racine : `node:22-alpine` (build Vite), puis `python:3.12-slim` + uv 0.13.15 (venv), puis l'image finale. UID 10001, port 8000, `VOLUME /data`, healthcheck en Python sur `/health`. `.dockerignore` en liste blanche.
- CI `.github/workflows/ci.yml` : jobs backend (ruff, format, pytest), frontend (lint, typecheck, test, build), docker (build, puis `--read-only --tmpfs /tmp` **avec `ZEROLOOT_SCAN_INTERVAL_HOURS=0`** et attente de `/health` = 200 et de l'état `healthy`), gitleaks (historique complet). Aucun job ne contacte les stores : pytest bloque `urllib.request.urlopen` (`tests/conftest.py`) et le conteneur de la CI démarre sans planificateur.

## Commandes de développement
- Backend (`src/backend`) : `uv sync --frozen` · `uv run ruff check .` · `uv run ruff format --check .` · `uv run pytest` · `uv run uvicorn zeroloot.main:app --reload` (port 8000 ; **lance un scan réel des stores** au démarrage sauf `ZEROLOOT_SCAN_INTERVAL_HOURS=0`).
- Frontend (`src/frontend`) : `npm ci` · `npm run lint` · `npm run typecheck` · `npm run test` · `npm run build` · `npm run dev` (Vite redirige `/api` et `/health` vers `http://127.0.0.1:8000`).
- Smoke tests hors ligne (racine du dépôt) : `uv run --project src/backend python scripts/smoke_phase3.py` (découverte) et `uv run --project src/backend python scripts/smoke_phase4.py` (notifications, faux Discord sur 127.0.0.1).
- Servir l'interface depuis le backend : `ZEROLOOT_STATIC_DIR=../frontend/dist` après `npm run build`.

## Variables d'environnement
| Variable | Rôle |
|---|---|
| `ZEROLOOT_DATA_DIR` | Dossier de la base SQLite (`zeroloot.db`). Par défaut `./data`, `/data` dans l'image. Migrations Alembic appliquées au démarrage. |
| `ZEROLOOT_STATIC_DIR` | Dossier `dist` de Vite. `/app/static` dans l'image. S'il est absent, le serveur ne sert que l'API. |
| `ZEROLOOT_MASTER_KEY_FILE` | Fichier contenant 32 octets en base64 : clé maîtresse (KEK) du chiffrement en enveloppe des webhooks (D008). Absente ou invalide : `encryption_available=false`, création/test de canal → 503, découverte inchangée. |
| `ZEROLOOT_NOTIFY_INTERVAL_SECONDS` | Période du worker de notifications, `60` par défaut, `0` = boucle désactivée (envois après scan et manuels conservés), sinon 5 à 3600. Valeur invalide = échec du démarrage. (D008) |
| `TZ` | Fuseau IANA du résumé hebdomadaire et des dates des messages, `Europe/Paris` par défaut. Introuvable : repli sur UTC avec un avertissement (cas de Windows sans paquet `tzdata`). |
| `ZEROLOOT_COOKIE_SECURE` | `true`/`1` sous HTTPS. Vaut `false` par défaut. |
| `ZEROLOOT_LOG_LEVEL` | Vaut `INFO` par défaut. Le journal d'accès uvicorn est désactivé. |
| `ZEROLOOT_SCAN_INTERVAL_HOURS` | Intervalle des scans de découverte, en heures. `6` par défaut, `0` = planificateur désactivé (scan manuel seulement), sinon entre 0,25 et 8760. Valeur invalide = échec du démarrage. (D007) |

## Endpoints
- `GET /health` → `{"status":"ok"}` (fait un `SELECT 1`, renvoie 503 si la base est indisponible).
- `GET /api/v1/auth/status` → `setup_required`, `authenticated`, `username`.
- `POST /api/v1/auth/setup` : crée le premier admin (mot de passe ≥ 12 caractères), renvoie 409 si un compte existe déjà.
- `POST /api/v1/auth/login` : 401 générique en cas d'échec, avec un hachage factice pour lisser le temps de réponse. **Limitation** en mémoire, fenêtre glissante de 15 min : 5 échecs par nom d'utilisateur, 20 par IP → 429 + `Retry-After`, message générique.
- `POST /api/v1/auth/logout` → 204.
- `GET /api/v1/system/info` (session requise) : nom, version, version de Python, `database`, `data_dir`, `data_dir_writable`, `master_key_configured`, `encryption_available`, `time`.
- Phase 3 (session requise, 401 sinon) :
  - `GET /api/v1/offers?status=current|active|upcoming|expired|all&platform=&kind=game|dlc&q=&sort=ends_at` → `{items, total}`. `current` (défaut) = actives + à venir. Tri par `ends_at` croissant, offres sans fin en dernier.
  - `GET /api/v1/platforms` → `{items: [{slug, name, enabled, capabilities, state, last_scan, last_success_at, active_offers}]}`.
  - `GET /api/v1/scans?limit=1..100&offset=` → `{items, total, limit, offset, running}`, du plus récent au plus ancien.
  - `POST /api/v1/scans` (corps `{}`) → 202 `{"status":"started"}`, 409 si un scan est en cours.
- Phase 4 (session requise ; toute écriture sous `/api/v1/notifications` exige un corps JSON, `{}` pour les actions) :
  - `GET|POST /api/v1/notifications/channels`, `PUT|DELETE /api/v1/notifications/channels/{id}` : canal = `{id, name, enabled, webhook_hint, events{new_offer, reminder_3d, reminder_1d, reminder_6h, weekly_summary}, platforms, kinds, created_at, updated_at, last_sent_at}`. `webhook_url` en écriture seule (jamais renvoyée), 422 si invalide, 503 sans clé maîtresse.
  - `POST /api/v1/notifications/channels/{id}/test` → 202 `{notification_id}` ; `POST …/{id}/send-current` → 202 `{notification_id, offers}` (un seul message récapitulatif).
  - `GET /api/v1/notifications/history?page=&page_size=1..100&channel_id=` → `{items, total, page, page_size}` ; item = `{id, channel_id, channel_name, type, offer_id, offer_title, status, attempts, error, created_at, next_attempt_at, sent_at}`.
  - `GET|PUT /api/v1/notifications/settings` → `{weekly_summary_day (0 = lundi), weekly_summary_hour, timezone, encryption_available}`.
- Les POST `auth/setup`, `auth/login`, `auth/logout` et `scans` exigent `Content-Type: application/json` (415 sinon).
- `/api/*` inconnu → 404 JSON. Toutes les réponses `/api/*` portent `Cache-Control: no-store`. Toute autre route GET sert le fichier statique correspondant, ou `index.html` en repli (SPA).

## Base
- Migration `0001` : `settings`, `platforms`, `offers`, `users`, `ui_sessions`.
- Migration `0002` (D007) : offres enrichies (`kind`, `ownership`, `license_platform`, `image_url`, `first_seen_at`, `last_seen_at` ; statut calculé à la lecture), état par connecteur dans `platforms` (`state`, `last_scan_at`, `last_success_at`, `last_message`), table `scan_runs`. Unicité `(platform_id, external_id)`, rien n'est supprimé.

- Migration `0003` (D008, avec downgrade) : `notification_channels` (webhook chiffré, indice masqué, préférences, filtres, `AUTOINCREMENT`) et `notifications` (outbox, UNIQUE `(channel_id, dedup_key)`, index `(status, next_attempt_at)` et `created_at`) ; réglages dans `settings` (clé `notifications`).

## Frontend
- Page Offres : filtres (statut, plateforme, type, recherche), lien officiel, compte à rebours de fin, badges plateforme et type, état vide.
- Dashboard : offres actives, prochaine fin, état des connecteurs, dernier scan.
- Page Système : état des connecteurs, historique des scans, bouton « Scanner maintenant » (gère 409), clé maîtresse et chiffrement disponibles.
- Paramètres → **Notifications Discord** (phase 4) : ajout, édition, suppression (confirmation), activation d'un canal ; URL jamais réaffichée (indice masqué) ; préférences d'événements et filtres ; « Tester » ; « Envoyer les offres en cours » (confirmation) ; jour et heure du résumé hebdomadaire ; historique paginé des envois avec statut et erreur ; avertissement si la clé maîtresse manque.

## Vérifié le 14/12/2026 dans le worktree d'intégration de la phase 4 (t11)
- Backend : `uv sync --offline` OK. `ruff check` OK, `ruff format --check` OK (40 fichiers ; `scripts/` aussi). **pytest : 142 passés** (dont test_crypto, test_discord, test_outbox, test_notifier, test_notifications, test_notifications_api, test_migrations).
- Frontend : `npm ci --offline` OK (cache local). Lint OK, typecheck OK. **Vitest : 78 tests passés (8 fichiers)**. Build OK (JS 301 kB, 93 kB gzip ; CSS 7,5 kB).
- Contrat d'API contrôlé par lecture entre `zeroloot/routers/notifications.py`, `zeroloot/outbox.py` (`history`, réglages), `zeroloot/main.py` (`system/info`) et `src/frontend/src/api/{types,client}.ts` : champs des canaux, de l'historique, des réglages, réponses 202, méthodes et corps `{}`. **Aucun écart, aucune correction nécessaire.**
- **Smoke test hors ligne** `scripts/smoke_phase4.py` (33 contrôles **OK**) : clé maîtresse générée dans un dossier temporaire, `TestClient`, planificateurs à 0, connecteur factice en mémoire, **vrai `DiscordSender`** dont l'opener est redirigé vers un faux Discord HTTP sur 127.0.0.1, garde qui fait échouer `urlopen` et toute ouverture hors 127.0.0.1, mot de passe et webhook générés. Vérifié : setup ; canal créé (201, URL absente, indice masqué) ; test → 202 puis message reçu (`allowed_mentions` vide) ; offre vue avant le canal **non** annoncée, offre vue après annoncée seule (embed : lien, plateforme, date de fin en français) ; nouveau scan sans doublon ; send-current → 202, **un seul** message avec 2 embeds ; 429 (`retry_after` 2,5 s) → `pending`, 1 tentative, erreur « Limite de débit Discord (429) », pas de renvoi avant max(backoff 30 s, retry_after), puis `sent` ; historique paginé (total 4) ; sans clé : création 503, test 503, `/offers` 200, `encryption_available=false` (system/info et settings) ; URL et jeton absents de toutes les réponses et des journaux. `smoke_phase3.py` toujours OK.
- gitleaks 8.30.1 : `gitleaks detect --redact` (historique, 27 commits) : aucune fuite. `gitleaks dir .` avec une configuration temporaire excluant `.venv`, `node_modules`, `dist`, `research`, `.git` : aucune fuite.
- Dockerfile lu (non construit) : l'image finale est `python:3.12-slim` et n'installe pas `tzdata` elle-même ; le paquet Python `tzdata` n'est pas dans `uv.lock`. Les images officielles `python:*-slim` installent normalement le paquet Debian `tzdata` (non vérifié ici, sans réseau ni Docker). Si `/usr/share/zoneinfo` manque, `TZ=Europe/Paris` retombe sur UTC avec un avertissement (comportement testé). Vérification à faire sur l'image : `docker run --rm <image> python -c "import zoneinfo; zoneinfo.ZoneInfo('Europe/Paris')"`.
- **Non vérifié** :
  - **Aucun envoi vers un vrai Discord** : format réel des embeds, en-têtes de rate limit, 429 réels et codes d'erreur des webhooks supprimés viennent de la documentation, pas d'une observation.
  - Image Docker (build, `tzdata`, démarrage avec clé maîtresse en secret) et CI GitHub (rien n'est poussé).
  - Scan réel des stores ; worker sur la durée (rappels J-3/J-1/H-6 et résumé hebdomadaire en temps réel, redémarrages) ; interface dans un vrai navigateur.
  - En local sous Windows, sans paquet `tzdata`, `Europe/Paris` retombe sur UTC (constaté).

## Vérifié le 13/12/2026 dans le worktree d'intégration de la phase 3 (t4)
- Backend : `uv sync --frozen` OK. `ruff check` OK. `ruff format --check` OK (28 fichiers). **pytest : 51 passés** (test_app, test_connectors, test_discovery, test_login_rate_limit, test_migrations).
- Frontend : `npm ci` OK (0 vulnérabilité). Lint OK (0 avertissement), typecheck OK. **Vitest : 63 tests passés (7 fichiers)**. Build OK (JS 286 kB, 90 kB gzip ; CSS 6,5 kB).
- Contrat d'API contrôlé par lecture entre `zeroloot/routers/{offers,platforms,scans}.py` + `zeroloot/store.py` et `src/frontend/src/api/{types,client}.ts` : noms de champs (`Offer`, `Platform`, `ScanRun`, `ScanList`), paramètres (`status`, `platform`, `kind`, `q`, `sort`, `limit`, `offset`), 202/409, corps `{}` + JSON sur `POST /scans`. Aucun écart.
- **Smoke test hors ligne** `scripts/smoke_phase3.py` : application réelle via `TestClient`, données dans un dossier temporaire supprimé ensuite, `ZEROLOOT_SCAN_INTERVAL_HOURS=0`, horloge figée au 13/12/2026 12:00 UTC, connecteurs réels Epic/Steam/GOG alimentés par `src/backend/tests/fixtures`, `urlopen` bloqué, mot de passe généré par `secrets`. Résultat **OK** :
  - `/health` 200 ; `/offers` sans session 401 ; setup 200 ; plateformes `unknown` avant scan ; `POST /scans` sans JSON 415.
  - `POST /scans {}` 202 ; pendant le scan (Epic retenu volontairement), `running=true` et second POST **409**.
  - 3 exécutions `manual` en `ok` (Epic 4, Steam 2, GOG 1 offres) ; 7 offres sur les 3 plateformes, champs identiques au type `Offer`, liens `https://` ; filtre `kind=dlc` ; tri par `ends_at` ; plateformes `ok` avec dernier scan.
  - Second scan : même nombre d'offres (déduplication), 6 exécutions dans l'historique.
  - Login : 5 × 401 puis **429** avec `Retry-After` ; l'admin se connecte toujours (autre nom d'utilisateur).
- gitleaks 8.30.1 :
  - `gitleaks git --no-banner .` (historique, 16 commits) : aucune fuite.
  - `gitleaks dir --no-banner .` : 2 alertes, toutes deux dans `src/backend/.venv/` (SQLAlchemy `orm/mapped_collection.py`, `orm/unitofwork.py`), mêmes faux positifs qu'en phase 2, hors dépôt. Aucune alerte dans le code du projet.
- **Non vérifié** :
  - Connecteurs contre les **vrais stores** Epic, Steam, GOG (aucun appel réseau effectué) : les fixtures sont **synthétiques**, rédigées d'après la structure décrite dans docs/research/STORE_CAPABILITIES.md. La combinaison Steam `json=1` + `category1` n'a jamais été testée.
  - Build et exécution de l'image Docker (pas de Docker en local) et exécution de la CI GitHub (rien n'est poussé).
  - Fonctionnement sur la durée du planificateur (scans toutes les 6 h, redémarrages) et interface dans un vrai navigateur.

## Outils et environnement
- Outils présents : git, node, npm, python, uv, claude, codex, loom, rtk, rg, fd, jq, ast-grep, gh, glab, gitleaks, trivy, k6, opencode.
- Outils absents : docker, semgrep, ollama. Les builds Docker se font dans la CI et sur PROX-DOCKER (D005).
- Loom : projet `ZeroLoot` avec claude-code, codex et opencode.
- Sandbox Codex : pas d'accès à PyPI et pas de droit de commit Git.
- Scan de secrets de Loom (au commit) : il bloque les mots de passe écrits en dur dans les tests et parcourt l'historique. Les mots de passe de test sont générés à l'exécution (`secrets.token_urlsafe`).
