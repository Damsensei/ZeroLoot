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
| ZEROLOOT_MASTER_KEY_FILE | Facultatif, fichier contenant 32 octets encodés en base64 (clé maîtresse du chiffrement en enveloppe des webhooks Discord). Absent, illisible ou invalide : `master_key_configured=false`, `encryption_available=false`, création ou test d'un canal refusés (503) ; la découverte et l'affichage des offres continuent, les notifications restent en attente. |
| ZEROLOOT_NOTIFY_INTERVAL_SECONDS | Période du worker de notifications en secondes, `60` par défaut. `0` désactive la boucle périodique (rappels, résumé hebdomadaire, nouveaux essais) ; les envois après un scan et les envois manuels restent actifs. Sinon entre 5 et 3600. Une valeur invalide empêche le démarrage. |
| TZ | Fuseau IANA du résumé hebdomadaire et des dates des messages, `Europe/Paris` par défaut. Introuvable : repli sur UTC avec un avertissement. |
| ZEROLOOT_COOKIE_SECURE | `false` par défaut. Activer avec `true` sous HTTPS. |
| ZEROLOOT_LOG_LEVEL | Niveau des journaux applicatifs et serveur, par défaut `INFO`. |
| ZEROLOOT_SCAN_INTERVAL_HOURS | Intervalle des scans de découverte en heures, `6` par défaut. `0` désactive le planificateur (scan manuel par `POST /api/v1/scans` seulement) ; sinon entre 0,25 et 8760. Une valeur invalide empêche le démarrage. Sauf à `0`, un scan des stores réels part au démarrage si le dernier date de plus d'un intervalle. |

Pour travailler en local sans contacter Epic, Steam ni GOG :
`ZEROLOOT_SCAN_INTERVAL_HOURS=0 uv run uvicorn zeroloot.main:app --reload`.
Le smoke test hors ligne de la phase 3 se lance depuis la racine du dépôt :
`uv run --project src/backend python scripts/smoke_phase3.py`.

## Vérifications

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Les tests créent leurs propres données temporaires sans contacter de plateforme.
