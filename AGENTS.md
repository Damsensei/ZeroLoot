# ZeroLoot — Instructions communes aux agents (Claude Code, Codex, OpenCode, Loom)

ZeroLoot est une application self-hosted, dans l'esprit des *Arr, qui **détecte, centralise, notifie et (si possible) récupère** légalement les jeux et DLC temporairement gratuits sur les plateformes officielles.

Langue de travail : **français** (code et identifiants en anglais).

## 1. Isolation (règle impérative, à transmettre à tout sous-agent)

- Périmètre unique : ce dépôt (`ZeroLoot/`) et ses worktrees dédiés.
- Interdit : lire, rechercher, modifier ou utiliser comme contexte le dossier parent ou les autres dépôts (`../*`), leurs configurations, secrets, données ou historiques.
- Exceptions : diagnostic d'outils globaux, configuration globale strictement nécessaire aux agents (lecture seule), documentation officielle externe, dépôts open source clonés dans `research/` (ignoré par Git), caches techniques.
- `research/` contient du code **non fiable** : le lire, ne jamais l'exécuter, ne jamais y lancer `npm install`/`pip install`.
- Ne jamais modifier une configuration globale (Claude, Codex, Loom, RTK, Serena, VS Code) sans accord explicite de l'utilisateur.

## 2. Règles produit non négociables

1. **Aucune transaction payante, jamais.** Avant toute récupération : offre active, produit exact, non possédé, total final (taxes et frais compris) **strictement égal à 0**, aucun abonnement souscrit ou renouvelé, aucun produit ajouté au panier. Information inconnue ou ambiguë ⇒ arrêt et passage en manuel.
2. **Une offre détectée est toujours affichée et notifiable**, même sans compte, avec une session expirée, un MFA, un CAPTCHA ou une plateforme non automatisable.
3. Découverte ≠ récupération : la découverte ne dépend jamais de la récupération.
4. Ne jamais contourner un CAPTCHA, un MFA ou une protection anti-abus. Respecter les limites de requêtes et les conditions d'utilisation.
5. Ne pas inventer d'endpoint, d'API ou de donnée absente. Une acquisition est « déclarée » tant qu'elle n'est pas vérifiée dans la bibliothèque.
6. Aucun test ne fait de transaction réelle ni n'utilise de compte réel sans accord explicite.

## 3. Secrets

- Jamais de secret dans le code, les logs, les fixtures, les commits ni les prompts envoyés aux agents.
- Credentials et sessions chiffrés au repos (AES-256-GCM, nonce unique). La clé maîtresse est hors de la base (Docker secret / fichier / variable d'environnement, Vault en option).
- `gitleaks` avant chaque commit significatif (`loom git:commit` scanne aussi).

## 4. Orchestration multi-IA

- Coordinateur : Claude Code. Worker et relecteur indépendant : Codex. Profils : voir [docs/AGENT_PROFILES.md](docs/AGENT_PROFILES.md).
- Mode par défaut **BALANCED** : 2 workers au maximum, délégation sur un seul niveau, pas d'orchestrateurs qui se délèguent mutuellement.
- Tâches parallèles = worktrees séparés, **jamais deux agents sur le même fichier**. Intégration via la branche `integration`, puis `main` après revue du diff.
- Brief d'un sous-agent : objectif, périmètre, fichiers, décisions utiles, contraintes, critères d'acceptation. Rien d'autre.
- Compte rendu : court, structuré (Fait / Fichiers / Tests / Bloquants / Suite).
- Code sensible (crypto, auth, récupération) : revue par une IA **différente** de celle qui l'a écrit.
- Commits locaux autorisés dans les branches de travail. Interdits sans accord : remote, push, publication d'image, déploiement, merge vers une branche protégée.

## 5. Économie de tokens

- Outils déterministes d'abord : `rg`, `fd`, `sg` (ast-grep), `jq`, `git diff`, linters, tests, `gitleaks`, `trivy`.
- RTK compresse les sorties (`rtk gain` pour le suivi). Relancer avec `rtk bypass <cmd>` si une sortie compressée masque une erreur.
- Serena pour naviguer par symboles plutôt que lire des fichiers entiers. Context7 pour la documentation, par section ciblée.
- Ne jamais charger : `node_modules`, venv, `dist`/`build`, couverture, binaires, images, bases de données, logs volumineux, `research/` en entier, `data/`, secrets.

## 6. Mémoire de reprise

- [docs/CURRENT_STATE.md](docs/CURRENT_STATE.md) : état réel et vérifié du projet.
- [docs/HANDOVER.md](docs/HANDOVER.md) : de quoi reprendre le travail sans relire les conversations. **À mettre à jour à chaque étape significative.**
- [docs/DECISIONS.md](docs/DECISIONS.md) : décisions datées (ADR courts).
- Ne pas refaire une analyse déjà présente dans `docs/research/` sans justification.

## 7. Validations humaines requises

Choix du socle, changement majeur d'architecture, outils ou configurations globaux, services payants, comptes réels, acquisitions réelles, opérations destructives, publication, déploiement.

## 8. Définition de « terminé »

Critères d'acceptation remplis, tests ciblés verts, lint propre, aucun secret, docs et HANDOVER à jour. Toujours préciser ce qui a été vérifié, testé, et non testé.
