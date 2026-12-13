# État actuel — 13/12/2026

- Phase 0 terminée. Phase 1 terminée, **en attente de validation du socle** (D004).
- Aucun code applicatif. Branches : `main`, `integration` (même commit).
- Outils vérifiés : git, node 26, npm, python 3.14, uv, claude 2.1.346, codex 0.177.4, loom 2.1.0 (daemon actif), rtk 1.3.0, rg, fd, jq, ast-grep, gh, glab, gitleaks, trivy, k6, opencode.
- Absents : docker, semgrep, ollama (à installer avant la phase 2 pour Docker, avec accord).
- Loom : projet `ZeroLoot` (523826ce57a9) avec claude-code, codex et opencode. MCP Loom non enregistré (non bloquant, D002).
- RTK : hook `rtk hook claude` présent. `rtk verify` → 136/151 tests de filtres OK (échecs dus aux CRLF de Windows).
- Serena : pas encore activé sur ZeroLoot (en attente du premier code Python).
- Worktrees : création et suppression testées, isolation OK.
- Codex (sandbox Windows) n'a pas pu cloner ni lancer trivy : son analyse s'est faite par l'API et la lecture GitHub. ASFclaim n'a pas été analysé (sources inaccessibles).
