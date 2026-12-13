# État actuel — 13/12/2026 (intégration de la phase 2)

Phases 0 et 1 terminées. Phase 2 (socle applicatif) intégrée et vérifiée en local. Le défaut de déconnexion (415) est corrigé (t8). Le déploiement est géré dans DMS-PROD (D005).

## Stack (D004)
- Backend `src/backend/` : Python 3.12, FastAPI, SQLAlchemy (SQL textuel), Alembic, SQLite en WAL, argon2-cffi, uvicorn. Projet uv (`pyproject.toml`, `uv.lock`), ruff, pytest.
- Frontend `src/frontend/` : React 19, TypeScript, Vite 8, React Router, ESLint, Vitest + jsdom. Node ≥ 22.22 (`.nvmrc` = 22).
- `Dockerfile` multi-étapes à la racine : `node:22-alpine` (build Vite), puis `python:3.12-slim` + uv 0.13.15 (venv), puis l'image finale. UID 10001, port 8000, `VOLUME /data`, healthcheck en Python sur `/health`. `.dockerignore` en liste blanche.
- CI `.github/workflows/ci.yml` : jobs backend (ruff, format, pytest), frontend (lint, typecheck, test, build), docker (build, puis `--read-only --tmpfs /tmp` et attente de `/health` = 200 et de l'état `healthy`), gitleaks (historique complet).

## Commandes de développement
- Backend (`src/backend`) : `uv sync --frozen` · `uv run ruff check .` · `uv run ruff format --check .` · `uv run pytest` · `uv run uvicorn zeroloot.main:app --reload` (port 8000).
- Frontend (`src/frontend`) : `npm ci` · `npm run lint` · `npm run typecheck` · `npm run test` · `npm run build` · `npm run dev` (Vite redirige `/api` et `/health` vers `http://127.0.0.1:8000`).
- Servir l'interface depuis le backend : `ZEROLOOT_STATIC_DIR=../frontend/dist` après `npm run build`.

## Variables d'environnement
| Variable | Rôle |
|---|---|
| `ZEROLOOT_DATA_DIR` | Dossier de la base SQLite (`zeroloot.db`). Par défaut `./data`, `/data` dans l'image. Migrations Alembic appliquées au démarrage. |
| `ZEROLOOT_STATIC_DIR` | Dossier `dist` de Vite. `/app/static` dans l'image. S'il est absent, le serveur ne sert que l'API. |
| `ZEROLOOT_MASTER_KEY_FILE` | Fichier contenant 32 octets en base64. Seule sa validité est contrôlée (`master_key_configured`). Aucun chiffrement pour l'instant. |
| `ZEROLOOT_COOKIE_SECURE` | `true`/`1` sous HTTPS. Vaut `false` par défaut. |
| `ZEROLOOT_LOG_LEVEL` | Vaut `INFO` par défaut. Le journal d'accès uvicorn est désactivé. |

## Endpoints
- `GET /health` → `{"status":"ok"}` (fait un `SELECT 1`, renvoie 503 si la base est indisponible).
- `GET /api/v1/auth/status` → `setup_required`, `authenticated`, `username`.
- `POST /api/v1/auth/setup` : crée le premier admin (mot de passe ≥ 12 caractères), renvoie 409 si un compte existe déjà.
- `POST /api/v1/auth/login` : 401 générique en cas d'échec, avec un hachage factice pour lisser le temps de réponse.
- `POST /api/v1/auth/logout` → 204.
- Ces trois POST exigent `Content-Type: application/json` et renvoient 415 sinon.
- `GET /api/v1/system/info` (session requise, 401 sinon) : nom, version, version de Python, `database` (moteur, `journal_mode`, révision Alembic), `data_dir`, `data_dir_writable`, `master_key_configured`, `time`.
- `/api/*` inconnu → 404 JSON. Toutes les réponses `/api/*` portent `Cache-Control: no-store`. Toute autre route GET sert le fichier statique correspondant, ou `index.html` en repli (SPA).

## Base (migration `0001`)
`settings` (key, value JSON, updated_at), `platforms` (slug unique, name, enabled), `offers` (platform_id → platforms, title, url, starts_at, ends_at, status, external_id, unique(platform_id, external_id)), `users` (username unique, password_hash argon2), `ui_sessions` (token_hash SHA-256 unique, user_id, expires_at à 7 jours).

## Vérifié le 13/12/2026 dans le worktree d'intégration (t5, puis revérifié par t7)
- Backend : `uv sync --frozen` OK. ruff check OK. ruff format OK (9 fichiers). pytest : 11 passés.
- Frontend : `npm ci` OK (0 vulnérabilité). Lint OK, typecheck OK. Vitest : 25 tests passés (4 fichiers). Build OK (JS 272 kB, 86 kB gzip).
- Test de bout en bout avec uvicorn local (`ZEROLOOT_DATA_DIR` = dossier temporaire système, supprimé ensuite ; `ZEROLOOT_STATIC_DIR` = chemin absolu de `src/frontend/dist`) :
  - `/health` → 200 ; `/` et `/offers` → `index.html` ; `/assets/index-*.js` → 200 (`text/javascript`) ; `/api/v1/nope` → 404.
  - `system/info` sans cookie → 401 ; `auth/status` → `setup_required: true`.
  - setup → 200, cookie `HttpOnly; SameSite=strict; Path=/; Max-Age=604800` ; second setup → 409.
  - `system/info` avec cookie → 200 (WAL, révision 0001, `Cache-Control: no-store`).
  - Déconnexion telle que l'envoie le frontend (POST sans corps ni `Content-Type`) → **415**, session toujours active. Déconnexion avec `{}` en JSON → 204, puis `authenticated: false` ; connexion → 200.
  - Mot de passe généré à l'exécution, jamais écrit.
- **Correctif de la déconnexion (t8, 13/12/2026)** : `src/frontend/src/api/client.ts` envoie toujours `Content-Type: application/json` et un corps JSON (`{}` par défaut) sur POST/PUT/PATCH/DELETE ; `api.logout` envoie `{}`. `AuthProvider` : un 401 mène à l'écran de connexion, toute autre erreur est affichée (`AppShell`) et l'utilisateur reste connecté. Backend inchangé.
  - Frontend : lint OK, typecheck OK, Vitest 35 tests passés (4 fichiers), build OK.
  - Bout en bout (uvicorn local, données en dossier temporaire système supprimé ensuite) : ancienne requête → 415 ; requête du nouveau client → 204 avec cookie effacé ; `system/info` avec l'ancien cookie → 401.
- gitleaks 8.30.1 :
  - `gitleaks git --no-banner` (historique, 8 commits) : aucune fuite.
  - `gitleaks dir . --no-banner` : 2 alertes `generic-api-key`, toutes deux dans `src/backend/.venv/` (code de SQLAlchemy : `orm/mapped_collection.py`, `orm/unitofwork.py`). Faux positifs hors dépôt (`.venv` ignoré par Git). Aucune alerte dans le code du projet.
- Contrôlé par lecture : les appels du frontend correspondent aux routes et aux schémas du backend (types `AuthStatus`, `AuthUser` et `SystemInfo` alignés, longueur minimale du mot de passe 12 des deux côtés). L'étape frontend du Dockerfile correspond à `src/frontend` (`package-lock.json`, `npm ci`, `npm run build` → `dist`). La seule exception, la déconnexion, est corrigée depuis t8.
- **Non vérifié** : build et exécution de l'image Docker (pas de Docker en local) et exécution de la CI GitHub (rien n'est poussé).

## Outils et environnement
- Outils présents : git, node, npm, python, uv, claude, codex, loom, rtk, rg, fd, jq, ast-grep, gh, glab, gitleaks, trivy, k6, opencode.
- Outils absents : docker, semgrep, ollama. Les builds Docker se font dans la CI et sur PROX-DOCKER (D005).
- Loom : projet `ZeroLoot` avec claude-code, codex et opencode.
- Serena n'est pas encore activé sur ZeroLoot.
- Sandbox Codex : pas d'accès à PyPI et pas de droit de commit Git (constaté pendant la phase 2).
- Scan de secrets de Loom (au commit) : il bloque les mots de passe écrits en dur dans les tests et parcourt l'historique. Les mots de passe de test sont générés à l'exécution (`secrets.token_urlsafe`).
