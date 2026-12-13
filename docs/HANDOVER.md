# Handover

**Objectif actuel** : clore la phase 2 (socle applicatif) : faire tourner la CI une première fois, puis passer à la phase 3 (connecteurs de découverte).

**Terminé**
- Phases 0 et 1 : dépôt, instructions, étude, architecture. D004 (socle) et D005 (déploiement par DMS-PROD et contrat d'image) validés.
- Phase 2 intégrée (plan Loom BALANCED : Codex sur backend, Dockerfile et CI ; Claude sur frontend) :
  - Backend FastAPI : SQLite WAL, migration Alembic `0001`, `/health`, `/api/v1/system/info`, authentification locale (D006), service de la SPA.
  - Frontend React/TS/Vite : connexion, setup, Dashboard, Offres, Paramètres, Système, thème sombre/clair.
  - Dockerfile multi-étapes et CI GitHub Actions.
- Vérification d'intégration (tâche t5, refaite par la tâche t7 le 13/12/2026, même résultat) :
  - Lint, tests et build verts des deux côtés (pytest 11, Vitest 25).
  - Test de bout en bout réussi (sauf la déconnexion, toujours en échec).
  - gitleaks : historique sans fuite. Le scan du dossier ne signale que 2 faux positifs dans `.venv` (SQLAlchemy).
  - Appels API du frontend et étape frontend du Dockerfile conformes, sauf la déconnexion.
  - Détail dans docs/CURRENT_STATE.md.
- Bug de déconnexion **corrigé** (tâche t8, 13/12/2026) : le client API envoie toujours `Content-Type: application/json` et un corps JSON (`{}` par défaut) sur POST/PUT/PATCH/DELETE. En cas d'échec de la déconnexion autre que 401, l'interface affiche une erreur et l'utilisateur reste connecté. Backend inchangé. Tests Vitest ajoutés (35 au total) et test de bout en bout réel : 204, puis 401 avec l'ancien cookie.
- Revue de sécurité indépendante (Codex) : aucun point critique. Les 2 points mineurs sont corrigés (tâche t10 : nouveau hachage argon2 à la connexion si les paramètres ont changé ; `Cache-Control: no-store` aussi sur les réponses 415). Les 2 points importants (rate limiting du login, setup du premier lancement ouvert) sont suivis dans « Restant » et « Problèmes connus ».

**En cours** : rien en exécution.

**Restant**
1. Limiter les tentatives de connexion (rate limiting du login) avant toute exposition de l'instance.
2. Pousser (avec l'accord de l'utilisateur) et faire tourner la CI une première fois, dont le build Docker et le démarrage `--read-only`.
3. Phase 3 : connecteurs de découverte (offres affichées et notifiables sans compte, découverte indépendante de la récupération).
4. ClaimGuard (contrôle « total = 0 », arrêt et passage en manuel en cas de doute), puis la récupération, désactivée par défaut.
5. Chiffrement AES-256-GCM des credentials et sessions de plateforme, avec la clé lue depuis `ZEROLOOT_MASTER_KEY_FILE`.
6. Tâches VS Code : Start/Stop Dev, Run Tests, Quality Gates, Docker Build.
7. Activer Serena sur le projet ZeroLoot (le code Python existe maintenant).
8. Côté DMS-PROD : pousser le commit 133dce0 et lancer le synchroniseur Semaphore.
9. Jeton de setup optionnel pour le premier lancement (fourni par l'environnement, exigé par `/api/v1/auth/setup` s'il est configuré).

**Problèmes connus**
- ~~Bug : la déconnexion ne fonctionne pas depuis l'interface~~ — **corrigé en t8** (le frontend envoie `{}` en JSON ; le contrôle 415 du backend, voulu contre le CSRF, est conservé).
- Image Docker jamais construite en local (pas de Docker) : seule la CI la construira.
- CI jamais exécutée, car rien n'est poussé.
- La sandbox Codex n'a ni accès à PyPI ni droit de commit Git. Le `uv.lock` a été produit hors sandbox, et les commits passent par Loom. Pour planifier les tâches backend : les dépendances sont figées à l'avance, ou bien `uv lock`/`uv sync` sont lancés hors de la sandbox.
- Le scan de secrets de Loom bloque les mots de passe écrits en dur dans les tests et parcourt aussi l'historique. Générer les mots de passe de test à l'exécution (`secrets.token_urlsafe`), ne jamais les écrire.
- Le setup du premier admin reste ouvert tant que personne ne l'a fait : quiconque atteint l'instance peut créer le compte. **Ne pas exposer l'instance à Internet avant le setup.**
- Aucune limitation du nombre de tentatives de connexion pour l'instant (à prévoir avant toute exposition).
- Visibilité du dépôt GitHub non vérifiée : s'il est privé, il faut une clé de déploiement sur .162. CGU d'Epic et de GOG non lues.

**Prochaine action** : demander l'accord de l'utilisateur pour pousser et faire tourner la CI.
