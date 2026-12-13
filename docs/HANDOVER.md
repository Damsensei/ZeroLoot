# Handover

**Objectif actuel** : obtenir la validation du socle (docs/architecture/ARCHITECTURE_DECISION.md), puis démarrer la phase 2.

**Terminé**
- Dépôt, instructions (AGENTS.md, CLAUDE.md, docs/AGENT_PROFILES.md), .gitignore, .vscode (exclusions et tâches), scripts/doctor.ps1, Loom init.
- Étude : Codex → EXISTING_PROJECTS, COMPARISON_MATRIX, LICENSE_REVIEW, SECURITY_REVIEW. Claude (sous-agent) → STORE_CAPABILITIES, ALTERNATIVES.
- Proposition : nouvelle application Python/FastAPI + SQLite/Alembic + React/TS, monolithe modulaire, ClaimGuard, récupération opt-in.

**Restant (après validation)**
1. Phase 2 via `loom orchestrate -o claude-code -w claude-code,codex -p 2 --plan-only "<objectif>"`, puis `loom orchestra:approve`.
2. Découpage proposé : Codex = backend (modèle, migrations, API) ; Claude = frontend (squelette UI). Fichiers disjoints (`src/backend/**` / `src/frontend/**`).
3. Ajouter les tâches VS Code dépendantes de la stack : Start/Stop Dev, Run Tests, Quality Gates, Performance Audit, Docker Build.
4. Activer Serena sur ZeroLoot.

**Décisions** : docs/DECISIONS.md (D001 à D004).

**Tests exécutés** : doctor.ps1 OK, tasks.json valide, gitleaks sans fuite, test des worktrees OK. Aucun test applicatif (pas de code).

**Problèmes connus** : MCP Loom non connecté (son enregistrement nécessite l'accord de l'utilisateur). Docker absent. Le sandbox Codex sous Windows bloque PowerShell, donc les clones et trivy y sont impossibles. CGU Epic et GOG non lues.

**Prochaine action** : attendre la validation de l'utilisateur sur D004.
