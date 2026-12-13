# Backend ZeroLoot

Depuis `src/backend`, utiliser uv (0.13.15, version épinglée dans le
Dockerfile et la CI) et Python 3.12. `uv.lock` est versionné : après toute
modification des dépendances, relancer `uv lock` et le committer. Docker et la
CI utilisent `--frozen`.

Pour démarrer en local, exécuter les commandes suivantes.

```sh
uv sync --frozen
uv run uvicorn zeroloot.main:app --reload
```

Vérifier [la santé du service](http://127.0.0.1:8000/health).
Limiter l'accès à la machine locale jusqu'à la création de l'administrateur
dans l'interface ou via `POST /api/v1/auth/setup` (JSON, champs `username` et
`password`, 12 caractères minimum pour le mot de passe). Toutes les requêtes
POST d'authentification exigent `Content-Type: application/json`, y compris
la déconnexion avec un objet vide. Les sessions expirent après sept jours.

| Variable | Comportement |
| --- | --- |
| ZEROLOOT_DATA_DIR | Dossier SQLite accessible en écriture, par défaut `./data` ou `/data` dans l'image. Alembic applique les migrations au démarrage. |
| ZEROLOOT_STATIC_DIR | Facultatif, chemin du dossier dist de Vite. Dans l'image, `/app/static`. Dossier absent ou non défini, API seule. |
| ZEROLOOT_MASTER_KEY_FILE | Facultatif, fichier contenant 32 octets encodés en base64. Un fichier absent, illisible ou invalide donne `master_key_configured=false`. Aucun chiffrement à cette phase. |
| ZEROLOOT_COOKIE_SECURE | `false` par défaut. Activer avec `true` sous HTTPS. |
| ZEROLOOT_LOG_LEVEL | Niveau des journaux applicatifs et serveur, par défaut `INFO`. |

## Vérifications

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Les tests créent leurs propres données temporaires sans contacter de plateforme.
