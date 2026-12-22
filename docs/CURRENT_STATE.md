# État actuel — 14/12/2026 (intégration de la phase 5 partielle)

Phases 0 à 2 terminées. Phase 3 (découverte MVP sans compte : Epic, Steam, GOG) intégrée et vérifiée **en local, hors ligne, sur fixtures synthétiques**. Les connecteurs n'ont **jamais** été exécutés contre les vrais stores. Phase 4 (notifications Discord, chiffrement en enveloppe des webhooks, D008) intégrée et vérifiée **hors ligne, contre un faux Discord local** : **aucun envoi vers un vrai Discord**. Phase 5 **partielle** (comptes Steam et vérification de possession par l'API Web officielle, D009) intégrée et vérifiée **hors ligne, contre un faux serveur Steam local** : **aucun appel à la vraie API Steam**. Sessions, MFA, récupération, Epic/GOG : non commencés. Déploiement géré dans DMS-PROD (D005).

## Stack (D004)
- Backend `src/backend/` : Python 3.12, FastAPI, SQLAlchemy, Alembic, SQLite en WAL, argon2-cffi, cryptography (AES-256-GCM), uvicorn. Projet uv (`pyproject.toml`, `uv.lock`), ruff, pytest. Aucune dépendance ajoutée en phases 3 à 5 (connecteurs, clients Discord et Steam en bibliothèque standard ; `cryptography` était déjà verrouillé).
- Frontend `src/frontend/` : React 19, TypeScript, Vite 8, React Router, ESLint, Vitest + jsdom. Node ≥ 22.22 (`.nvmrc` = 22). Aucune dépendance ajoutée en phases 3 à 5.
- `Dockerfile` multi-étapes à la racine : `node:22-alpine` (build Vite), puis `python:3.12-slim` + uv 0.13.15 (venv), puis l'image finale. UID 10001, port 8000, `VOLUME /data`, healthcheck en Python sur `/health`. `.dockerignore` en liste blanche.
- CI `.github/workflows/ci.yml` : jobs backend (ruff, format, pytest), frontend (lint, typecheck, test, build), docker (build, puis `--read-only --tmpfs /tmp` **avec `ZEROLOOT_SCAN_INTERVAL_HOURS=0`** et attente de `/health` = 200 et de l'état `healthy`), gitleaks (historique complet). Aucun job ne contacte les stores : pytest bloque `urllib.request.urlopen` (`tests/conftest.py`) et le conteneur de la CI démarre sans planificateur.

## Commandes de développement
- Backend (`src/backend`) : `uv sync --frozen` · `uv run ruff check .` · `uv run ruff format --check .` · `uv run pytest` · `uv run uvicorn zeroloot.main:app --reload` (port 8000 ; **lance un scan réel des stores** au démarrage sauf `ZEROLOOT_SCAN_INTERVAL_HOURS=0`).
- Frontend (`src/frontend`) : `npm ci` · `npm run lint` · `npm run typecheck` · `npm run test` · `npm run build` · `npm run dev` (Vite redirige `/api` et `/health` vers `http://127.0.0.1:8000`).
- Smoke tests hors ligne (racine du dépôt) : `uv run --project src/backend python scripts/smoke_phase3.py` (découverte) `uv run --project src/backend python scripts/smoke_phase4.py` (notifications, faux Discord sur 127.0.0.1) et `uv run --project src/backend python scripts/smoke_phase5.py` (comptes Steam et possession, faux Steam et faux Discord sur 127.0.0.1).
- Servir l'interface depuis le backend : `ZEROLOOT_STATIC_DIR=../frontend/dist` après `npm run build`.

## Variables d'environnement
| Variable | Rôle |
|---|---|
| `ZEROLOOT_DATA_DIR` | Dossier de la base SQLite (`zeroloot.db`). Par défaut `./data`, `/data` dans l'image. Migrations Alembic appliquées au démarrage. |
| `ZEROLOOT_STATIC_DIR` | Dossier `dist` de Vite. `/app/static` dans l'image. S'il est absent, le serveur ne sert que l'API. |
| `ZEROLOOT_MASTER_KEY_FILE` | Fichier contenant 32 octets en base64 : clé maîtresse (KEK) du chiffrement en enveloppe des webhooks (D008) et des clés Web API Steam (D009). Absente ou invalide : `encryption_available=false`, création/test de canal et création de compte → 503, découverte inchangée. |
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
- Phase 5 (session requise ; toute écriture sous `/api/v1/accounts` exige un corps JSON, `{}` pour les actions et `DELETE`, 415 sinon) — D009 :
  - `GET /api/v1/accounts` → liste ; `POST` → 201 ; `PATCH /{id}` (libellé, activé, SteamID, clé) → 200 ; `DELETE /{id}` → 204 (statuts de possession effacés). Compte = `{id, platform, label, steam_id (masqué ••••1234), key_hint (masqué), enabled, state (ok|error|unknown), message, last_checked_at, created_at}`. `api_key` en écriture seule. 422 (« Données invalides », SteamID ou clé invalide, sans renvoyer la valeur), 404 inconnu, 503 sans clé maîtresse.
  - `POST /api/v1/accounts/{id}/check` (corps `{}`) → 202 `{"status":"queued"}`, 409 si le compte est désactivé.
  - `GET|PUT /api/v1/accounts/settings` → `{notify_skip_owned}` (vrai par défaut).
  - `GET /api/v1/offers` : chaque offre porte `account_ownership: [{account_id, account_label, status (owned|not_owned|unknown), checked_at}]` (comptes activés, liste vide sans compte), distinct de `ownership`.
- D011 (session requise ; écriture sous `/api/v1/offers` en JSON, 415 sinon) : `PUT /api/v1/offers/{id}/mark` avec `{"mark": "owned"|"ignored"|null}` → 200 `{id, mark}`, 404 si l'offre est inconnue. `GET /api/v1/offers` : champ `mark` par offre.
- Les POST `auth/setup`, `auth/login`, `auth/logout` et `scans` exigent `Content-Type: application/json` (415 sinon).
- `/api/*` inconnu → 404 JSON. Toutes les réponses `/api/*` portent `Cache-Control: no-store`. Toute autre route GET sert le fichier statique correspondant, ou `index.html` en repli (SPA).

## Base
- Migration `0001` : `settings`, `platforms`, `offers`, `users`, `ui_sessions`.
- Migration `0002` (D007) : offres enrichies (`kind`, `ownership`, `license_platform`, `image_url`, `first_seen_at`, `last_seen_at` ; statut calculé à la lecture), état par connecteur dans `platforms` (`state`, `last_scan_at`, `last_success_at`, `last_message`), table `scan_runs`. Unicité `(platform_id, external_id)`, rien n'est supprimé.

- Migration `0003` (D008, avec downgrade) : `notification_channels` (webhook chiffré, indice masqué, préférences, filtres, `AUTOINCREMENT`) et `notifications` (outbox, UNIQUE `(channel_id, dedup_key)`, index `(status, next_attempt_at)` et `created_at`) ; réglages dans `settings` (clé `notifications`).
- Migration `0004` (D009, avec downgrade) : `platform_accounts` (secret = jeton `v1.` de `SecretBox`, usage `platform_account`, `AUTOINCREMENT`) et `ownership` (UNIQUE `(account_id, offer_id)`, `ON DELETE CASCADE`, index sur `offer_id`) ; réglage `notify_skip_owned` dans `settings` (clé `ownership`).
- Migration `0005` (D011, avec downgrade) : `offer_marks` (`offer_id` clé primaire, `ON DELETE CASCADE`, `mark` ∈ {owned, ignored}, `marked_at`).

## Frontend
- Page Offres : filtres (statut, plateforme, type, recherche), lien officiel, compte à rebours de fin, badges plateforme et type, état vide ; badge Possédé / Non possédé / Inconnu par compte et case « Masquer les offres possédées » (phase 5).
- Dashboard : offres actives, prochaine fin, état des connecteurs, dernier scan.
- Page Système : état des connecteurs, historique des scans, bouton « Scanner maintenant » (gère 409), clé maîtresse et chiffrement disponibles.
- Paramètres → **Notifications Discord** (phase 4) : ajout, édition, suppression (confirmation), activation d'un canal ; URL jamais réaffichée (indice masqué) ; préférences d'événements et filtres ; « Tester » ; « Envoyer les offres en cours » (confirmation) ; jour et heure du résumé hebdomadaire ; historique paginé des envois avec statut et erreur ; avertissement si la clé maîtresse manque.

- Paramètres → **Comptes** (phase 5) : ajout d'un compte Steam (libellé, SteamID64 ou URL /profiles/, clé Web API avec lien vers https://steamcommunity.com/dev/apikey et avertissement « gardez-la secrète », champ vidé après envoi), état, message, dernier contrôle, Vérifier, activer/désactiver, suppression (confirmation), réglage « ne pas notifier les offres déjà possédées », avertissement si la clé maîtresse manque. Pas d'écran de modification d'un compte existant (l'API `PATCH` existe).

## Vérifié le 14/12/2026 dans le worktree d'intégration de la phase 5 (plan Loom omxnq7ilz, t6)
- Backend : `ruff check` OK, `ruff format --check` OK (46 fichiers ; `scripts/` aussi, 3 fichiers). **pytest : 205 passés** (dont test_steam_api 17, test_accounts 22).
- Frontend : `npm ci --offline` OK (0 vulnérabilité). Lint OK, typecheck OK. **Vitest : 94 tests passés (9 fichiers)**. Build OK (JS 310 kB, 95 kB gzip ; CSS 7,5 kB).
- Contrat d'API contrôlé par lecture entre `zeroloot/routers/accounts.py`, `zeroloot/ownership.py`, `zeroloot/routers/offers.py` et `src/frontend/src/api/{types,client}.ts` + `pages/AccountsSection.tsx` : champs `Account`, `AccountOwnership`, `AccountSettings`, `AccountCheckQueued`, méthodes (`PATCH`, `DELETE` avec `{}`), codes 201/202/204/409/422/503 (messages `detail` affichés). **Aucun écart, aucune correction.** Seule différence, sans effet : le frontend accepte tout SteamID de 17 chiffres, le backend exige le préfixe `7656119` (422 clair).
- **Smoke test hors ligne** `scripts/smoke_phase5.py` (**34 contrôles OK**) : clé maîtresse générée dans un dossier temporaire, `TestClient`, planificateurs à 0, connecteur « steam » factice en mémoire, **vrai `SteamApiClient`** et **vrai `DiscordSender`** dont l'opener vise un faux serveur sur 127.0.0.1, garde qui fait échouer `urlopen` et toute ouverture hors 127.0.0.1, clés, SteamID, mot de passe et webhook générés. Vérifié : création 503 sans clé maîtresse ; vanity URL 422 ; création 201 (URL /profiles/), ni clé ni SteamID complet dans la réponse, en base jeton `v1.` sans la clé ; `notify_skip_owned` vrai par défaut ; après scan : `owned` (appid présent), `not_owned` (jeu absent), `unknown` (DLC) ; `account_ownership` distinct de `ownership` ; offre possédée **non annoncée**, les autres annoncées ; requêtes Steam sur `/IPlayerService/GetOwnedGames/v1/` avec les seuls paramètres documentés, sans `appids_filter` ; check 202 `{status: queued}` puis état `ok` et dernier contrôle ; bibliothèque privée → état et statuts `unknown` ; 401 → état `error`, « Clé Web API refusée par Steam », aucun statut ; compte désactivé → check 409 ; réglage désactivé → offres possédées annoncées, sans doublon au scan suivant ; `DELETE` sans JSON 415, avec `{}` 204, statuts effacés, check ensuite 404 ; clés et SteamID absents des réponses et des journaux. `smoke_phase3.py` (liste des champs d'offre complétée par `account_ownership`) et `smoke_phase4.py` toujours OK.
- gitleaks 8.30.1 : `gitleaks git --redact` (historique, 33 commits scannés) : aucune fuite. `gitleaks dir --redact` avec une configuration temporaire excluant `.venv`, `node_modules`, `dist`, `research`, `.git` : aucune fuite.
- Revues croisées : `steam_api.py` (Codex) relu par Claude (t4, 4 constats corrigés : lecture par blocs avec durée totale bornée, masquage sûr des valeurs courtes, identifiants mal formés rejetés sans appel réseau, validation du délai) ; backend comptes/possession (Claude) relu par Codex (t5, corrigés avec tests : bibliothèque privée jamais lisible dans `classify`, appid borné, comptes désactivés exclus de `account_ownership` et des mises à jour, messages enregistrés tirés d'une liste fermée, compte rechargé avant chaque appel, SteamID masqué dans l'API, libellé ressemblant à un SteamID refusé).
- **Non vérifié** :
  - **Aucun appel à la vraie API Steam** : format réel de `GetOwnedGames` (bibliothèque privée, `game_count`, codes 401/403/429), comportement avec une vraie clé et un vrai profil viennent de la documentation et du constat du 14/12/2026 (401 sans clé), pas d'une observation complète.
  - Interface dans un vrai navigateur ; image Docker et CI GitHub.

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
