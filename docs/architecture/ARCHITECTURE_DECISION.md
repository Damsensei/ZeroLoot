# Décision de socle — proposition du 13/12/2026 (en attente de validation)

Sources : [EXISTING_PROJECTS](../research/EXISTING_PROJECTS.md), [COMPARISON_MATRIX](../research/COMPARISON_MATRIX.md), [LICENSE_REVIEW](../research/LICENSE_REVIEW.md), [SECURITY_REVIEW](../research/SECURITY_REVIEW.md), [STORE_CAPABILITIES](../research/STORE_CAPABILITIES.md), [ALTERNATIVES](../research/ALTERNATIVES.md).

## 1. Ce que l'étude établit

- **Claim Game Auto** est le projet le plus proche fonctionnellement (UI web, plusieurs stores, Discord, VNC), mais **son dépôt n'a aucune licence**. Le forker ou réutiliser son code n'est pas légal. Son authentification web est facultative, et le contrôle d'un total à zéro n'y est pas démontré.
- **vogler/free-games-claimer** (AGPL-3.0) est le plus utilisé (116 issues ouvertes), mais il fonctionne par scripts DOM et n'a pas d'UI de gestion. Son fork **feldorn** (AGPL) ajoute un panneau web et une résolution manuelle des CAPTCHA via noVNC. Copyleft réseau, et architecture par scripts éloignée d'une appli *Arr.
- **claabs/epicgames-freegames-node** (MIT, actif) : multi-comptes Epic propre et notificateurs réutilisables, mais limité à Epic.
- **LootScraper** (MIT) : la meilleure référence de **découverte**, sans récupération. AutomatiK et free-games-crawler (MIT) fournissent des parseurs Epic et Steam réutilisables.
- **Aucun projet** ne garantit « total final = 0 », le cloisonnement des comptes et le chiffrement des sessions au niveau exigé.
- **Aucun store** n'offre d'API officielle de récupération. Les CGU Steam (§4.C) interdisent l'automatisation. Plusieurs projets contournent les CAPTCHA (solveurs IA, FlareSolverr, navigateurs anti-détection) : ils sont **exclus** comme modèles.
- La découverte publique fiable existe pour Epic, Steam, GOG et itch.io. Pour Prime/Luna, Ubisoft, Humble et IndieGala, elle passe par du HTML ou Playwright, ce qui est fragile.

## 2. Stratégies

| Stratégie | Verdict |
|---|---|
| Utiliser Claim Game Auto tel quel | ✗ Pas de licence, garde-fous de paiement insuffisants |
| Contribuer | ◐ Correctifs ponctuels aux projets MIT possibles plus tard |
| Forker (feldorn/vogler, AGPL) | ✗ Architecture par scripts, copyleft réseau, refonte de toute façon nécessaire |
| Réutiliser des composants MIT (LootScraper, claabs, AutomatiK, crawler) | ✓ Avec traçabilité (dépôt, SHA, licence) |
| **Nouvelle application** | ✓ **Recommandé**, avec réemploi MIT ciblé |

## 3. Architecture recommandée

**Monolithe modulaire, un seul conteneur, pas de Redis ni de microservices.**

| Couche | Choix proposé | Pourquoi |
|---|---|---|
| Backend | **Python 3.12 + FastAPI** (OpenAPI auto) | Réemploi direct des parseurs MIT Python (LootScraper, AutomatiK, crawler) ; Playwright Python ; asyncio adapté aux scans réseau |
| Base de données | **SQLite (WAL)** via SQLAlchemy et **migrations Alembic** | Zéro administration, suffit en self-hosted. PostgreSQL en option plus tard via la même couche |
| Planification | Scheduler en processus, persistant en base, avec verrous | Reprise après redémarrage sans Redis |
| Navigateur | **Playwright à la demande** (lancé pour une tâche, puis fermé) | Économie de RAM. HTTP léger en priorité |
| Frontend | **React + TypeScript + Vite**, servi en statique par le backend | Écosystème riche pour tableaux et cartes, thèmes sombre et clair |
| Secrets | AES-256-GCM, clé maîtresse via Docker secret ou fichier hors base, rotation par enveloppe (DEK chiffrées par KEK) | Exigence §13 |
| Notifications | Module Discord (webhooks), file persistante et dédupliquée | Indépendant des comptes |

L'alternative en TypeScript de bout en bout (Node + React) est viable : elle facilite la reprise de claabs (Epic multi-comptes). Python est privilégié parce que la valeur principale de ZeroLoot, la découverte, se réutilise surtout depuis du code Python.

### Modèle de connecteur

Un connecteur par plateforme, qui déclare ses capacités : `discover_public`, `discover_auth`, `login_interactive`, `validate_session`, `check_ownership`, `quote_price`, `claim`, `verify_license`, `diagnose`. Chaque connecteur est isolé : timeout, backoff, erreurs contenues. Une **offre** est séparée du **produit** et de la **plateforme de licence** (cas des codes Prime à activer sur GOG ou Epic).

### Garde-fou de paiement (non contournable)

`claim()` n'est jamais appelé directement. Il passe par un `ClaimGuard` central qui exige un `PriceQuote` complet (total TTC, devise, panier, abonnement), avec **total == 0** et tous les champs connus, et qui refuse dans tous les autres cas. Tests dédiés. Mode simulation par défaut. La récupération automatique est **désactivée par défaut** pour chaque plateforme, et l'utilisateur l'active en connaissance des CGU.

## 4. Roadmap adaptée — voir [ROADMAP.md](../ROADMAP.md)

## 5. Risques

| Risque | Impact | Mitigation |
|---|---|---|
| CGU qui interdisent l'automatisation (Steam cité, autres non vérifiées) | Suspension de compte | Récupération opt-in par plateforme, avertissement, repli manuel |
| Scrapers HTML fragiles | Offres manquées | Tests de contrat avec fixtures, diagnostics, alerte « connecteur dégradé » |
| CAPTCHA et anti-bot | Récupération impossible | Pause et intervention manuelle, jamais de contournement |
| Fuite de sessions | Compromission de comptes | Chiffrement, UI authentifiée obligatoire, pas d'exposition Internet par défaut |
| Transaction payante | Financier | ClaimGuard, simulation, tests, revue par une IA différente |
| Endpoints non officiels qui changent | Panne d'un connecteur | Isolation, versionnement des parseurs |
