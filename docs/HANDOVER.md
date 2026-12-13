# Handover

**Objectif actuel** : phase 2 (socle applicatif), via un plan Loom BALANCED à relire puis approuver.

**Terminé**
- Phases 0 et 1 (dépôt, instructions, étude, proposition d'architecture).
- D004 validé : FastAPI + SQLite/Alembic + React/TS, monolithe modulaire.
- D005 : déploiement géré par DMS-PROD (projet Ansible `zeroloot`, Semaphore, PROX-DOCKER .162:10030). Le contrat d'image est dans docs/DECISIONS.md.

**En cours**
- `loom orchestrate -o claude-code -w claude-code,codex -p 2 --plan-only` lancé pour la phase 2. Relire le plan (`loom open`), puis `loom orchestra:approve`.
- Découpage prévu : Codex → `src/backend/**`, Dockerfile, CI ; Claude → `src/frontend/**`. Fichiers disjoints, intégration dans `integration`.

**Restant**
1. Après la phase 2 : tâches VS Code liées à la stack (Start/Stop Dev, Run Tests, Quality Gates, Docker Build).
2. Activer Serena sur ZeroLoot dès le premier code Python.
3. Côté DMS-PROD : pousser le commit 133dce0 et lancer le synchroniseur Semaphore.

**Problèmes connus** : pas de Docker en local (le build se fait sur l'hôte et dans la CI). MCP Loom non connecté. Visibilité du dépôt GitHub non vérifiée : s'il est privé, il faut une clé de déploiement sur .162. CGU Epic et GOG non lues.

**Prochaine action** : relire et approuver le plan Loom de la phase 2.
