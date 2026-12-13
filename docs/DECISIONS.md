# Décisions (ADR courts)

## D001 — 2026-12-13 — Dépôt indépendant à côté de DMS-PROD
`C:\Users\Dams\Github\ZeroLoot`, dépôt Git autonome, sans lien avec DMS-PROD ni avec les autres dépôts.

## D002 — 2026-12-13 — Orchestration : Loom via le CLI, sans MCP pour l'instant
Le daemon Loom 2.1.0 tourne, et `loom init` détecte claude-code, codex et opencode. Le MCP Loom n'est enregistré ni dans Claude ni dans Codex : `loom connect` modifierait leur configuration globale, ce qui demande l'accord de l'utilisateur. Le CLI (`loom orchestrate`, `loom review`, `loom spawn`) suffit, donc rien n'est bloqué. Pour l'étude préalable (lecture seule, fichiers distincts, sans conflit possible), on a lancé directement `codex exec` et un sous-agent Claude : c'est moins coûteux qu'un orchestrateur Loom qui planifie.

## D003 — 2026-12-13 — Mode par défaut BALANCED
2 workers (Claude Code et Codex), délégation sur un seul niveau, branche `integration` pour intégrer.

## D004 — en attente — Choix du socle applicatif
Voir docs/architecture/ARCHITECTURE_DECISION.md. **Validation de l'utilisateur requise.**
