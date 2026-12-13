# Alternatives open source (hors projets déjà analysés)

> Recherche du 2026-12-13 : recherche web et API publique GitHub (`/repos`, `/search/repositories`, filtre `pushed:>2026-06-01`). « Dernière activité » = `pushed_at` GitHub, relevé le 2026-12-13. Les caractéristiques viennent des README ; elles n'ont pas été vérifiées dans le code.
> Exclus (déjà analysés ailleurs) : claim-game-auto, vogler/free-games-claimer, DoSpamu/free-games-claimer, MercuryBot, epicgames-freegames-node, asfclaim, AutomatiK, free-games-crawler.

## Projets retenus

| # | Projet | Licence | Dernière activité | Stack | Plateformes | UI | Intérêt pour ZeroLoot |
|---|---|---|---|---|---|---|---|
| 1 | [eikowagenknecht/lootscraper](https://github.com/eikowagenknecht/lootscraper) | MIT | 2026-12-07 | TypeScript, Playwright, Docker | Steam (jeux, loot, boutique de points), Epic PC et mobile, Amazon/Luna, GOG, Humble, Fab, Ubisoft, Apple/Google (par agrégateurs) ; itch.io désactivé | Pages HTML statiques, RSS, bots Telegram et Discord | **Référence de découverte** : un scraper par source, avec tests de contrat (`*.contract.test.ts`) et planification par source. Aucune récupération. Licence MIT réutilisable. |
| 2 | [feldorn/free-games-claimer](https://github.com/feldorn/free-games-claimer) | AGPL-3.0 | 2026-12-12 | JavaScript, Playwright, noVNC, Docker multi-arch (ghcr) | Récupération : Epic, Prime, GOG, Steam, Fab. Notification seule : Ubisoft, Humble, Fanatical, IndieGala, PS Plus, Xbox/Game Pass | **Panneau web** :7080 (Sessions, Planning, Stats, Logs, Discoveries, Alertes, Réglages), mot de passe bcrypt optionnel | Fork de vogler le plus complet. Il valide le modèle « pause sur CAPTCHA, notification push, résolution manuelle dans noVNC », le partage récupération/notification et Apprise. Un seul compte par conteneur. AGPL : s'inspirer sans copier. |
| 3 | [Ankitkalauni/free-games-claimer](https://github.com/Ankitkalauni/free-games-claimer) | AGPL-3.0 | 2026-10-25 | Fork de feldorn | Idem feldorn | noVNC intégré au panneau | Variante mineure (affichage virtuel, images ghcr). Peu d'intérêt propre, 0 étoile. |
| 4 | [P-Adamiec/Free-Games-Claimer-Remaster](https://github.com/P-Adamiec/Free-Games-Claimer-Remaster) | AGPL-3.0 | 2026-11-30 | Python, nodriver (Chrome patché), SQLAlchemy/SQLite, noVNC, Docker | Steam, Epic (plus mobile), Prime, GOG, Microsoft Store, Ubisoft, Legacy Games, Fab/Unity (option) ; GamerPower pour Fanatical, itch.io, IndieGala | noVNC seulement, pas de tableau de bord | Le plus large en plateformes, avec historique en base, TOTP et codes de secours. **Point d'attention** : Chrome patché anti-détection et empreintes browserforge, une logique d'évasion contraire aux principes de ZeroLoot. |
| 5 | [spin311/epic-free-games-claim](https://github.com/spin311/epic-free-games-claim) | GPL-3.0 | 2026-12-13 | TypeScript, extension MV3 (Chrome) / MV2 (Firefox) | Epic (plus mobile), Steam, GOG, IndieGala, Prime | Popup d'extension | **Modèle alternatif** : récupère dans le navigateur réel de l'utilisateur, avec ses sessions, sans stocker d'identifiants côté serveur. Piste pour un mode « compagnon navigateur » de ZeroLoot. 1,5k étoiles. |
| 6 | [TheLovinator1/discord-free-game-notifier](https://github.com/TheLovinator1/discord-free-game-notifier) | GPL-3.0 | 2026-12-12 | Python (uv), Docker | Steam, Epic, GOG, Ubisoft (PC, Android, iOS) | Aucune (webhooks Discord) | Exemple simple de notification Discord, avec un webhook par store et des filtres plateforme/store. Sources (officielles ou agrégateurs) non précisées. |
| 7 | [Smart123s/ItchClaim](https://github.com/Smart123s/ItchClaim) | MIT | 2026-11-22 | Python, Docker (ghcr) | itch.io | Site statique et flux JSON des soldes à 0 $ | Seul outil dédié à itch.io : il parcourt les pages `itch.io/s/<id>` et ne stocke que la session (pas le mot de passe). **Point d'attention** : FlareSolverr pour franchir Cloudflare, un contournement interdit pour ZeroLoot. |
| 8 | [Mouchoir/Universal-Claimer](https://github.com/Mouchoir/Universal-Claimer) | MIT | 2026-10-07 | TypeScript, portail Next.js | Epic, Prime, Twitch Prime, Microsoft Rewards | Portail web | Rare projet avec une vraie UI web et un webhook (Discord, Telegram, ntfy), mais confidentiel (1 étoile) et mono-utilisateur. À surveiller seulement. |

## Écartés volontairement (contournement de CAPTCHA)

Ces projets sont actifs mais **résolvent automatiquement les hCaptcha** par IA, ce que les règles de ZeroLoot interdisent. Ils ne doivent servir ni de modèle ni de dépendance :
- [QIN2DIM/epic-awesome-gamer](https://github.com/QIN2DIM/epic-awesome-gamer) (GPL-3.0, 2026-11-17, 1,1k étoiles)
- [Magerko/Epic-Claimer](https://github.com/Magerko/Epic-Claimer) (GPL-3.0, 2026-12-10, « AI hCaptcha solver, multi-account »)
- [Ronchy2000/epic-freebies-helper](https://github.com/Ronchy2000/epic-freebies-helper) (GPL-3.0, 2026-12-09, « GLM-powered captcha solving »)

## Constats

- **Aucun projet ne combine** une UI web *Arr, le multi-comptes natif, le multi-plateformes et une découverte indépendante de la récupération. feldorn s'en approche le plus, mais avec un compte par conteneur et un couplage fort au navigateur.
- **LootScraper (MIT)** est la meilleure base de connaissance pour la découverte. Les projets dérivés de vogler (AGPL) ont une licence contaminante si on reprend leur code.
- La tendance 2026 va vers les solveurs de CAPTCHA par IA et les navigateurs anti-détection. ZeroLoot se différencie par une conformité explicite : repli manuel et notification.
