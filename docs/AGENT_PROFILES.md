# Profils d'agents

Ces profils sont des **rôles à endosser à la demande**, pas une équipe lancée en permanence. Pour en utiliser un, préfixer le brief par « Profil : <nom> » et y joindre le périmètre.

| Profil | Moteur préféré | Responsabilité | Livrable type |
|---|---|---|---|
| Orchestrateur | Claude | Plan, graphe de tâches, arbitrage, intégration | Plan et état du board |
| Product Owner | Claude | Besoins, priorisation, critères d'acceptation | User stories |
| Architecte | Claude | Architecture, ADR, évolutivité | ADR dans DECISIONS.md |
| Expert open source | Codex | Analyse du code des projets existants, licences | docs/research/* |
| Backend | Codex | API, services, logique métier | Code et tests |
| Frontend | Claude ou Codex | Interface Web | Code et tests |
| Expert API stores | Claude | Connecteurs, matrice des capacités | Connecteur et fixtures |
| Base de données | Codex | Schéma, migrations, index | Migrations |
| DevOps | Codex | Docker, CI, Ansible/Semaphore | Dockerfile, workflows |
| SecOps | Celui qui n'a **pas** écrit le code | Secrets, crypto, auth, garde-fous de paiement | Rapport et tests |
| Performance | Codex | Mesures CPU/RAM/latence (k6, Lighthouse) | Mesures avant/après |
| QA | Codex | Tests fonctionnels, non-régression | Tests |
| UX/UI et accessibilité | Claude | Ergonomie, responsive, a11y | Revue et maquettes |
| Graphiste | Claude | Identité visuelle | Logo et palette |
| Code Reviewer | IA différente de l'auteur | Revue indépendante | Constats priorisés |
| Utilisateur standard / avancé / geek | Claude | Recette par persona | Retours |
| Documentation | Claude | Guides utilisateur et technique | docs/* |

## Profils d'exécution

| Mode | Workers | Usage |
|---|---|---|
| ECO | 1, sans sous-agent | Corrections simples, tests ciblés |
| **BALANCED** (défaut) | 2 (Claude + Codex) | Développement courant, revue croisée ciblée |
| EXPERT | 4 au maximum | Architecture, audits sécurité et performance |

Délégation sur un seul niveau. 3 tentatives de correction automatique au maximum, puis on documente et on escalade.
