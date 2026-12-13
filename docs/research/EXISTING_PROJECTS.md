# Projets existants

Lecture statique des sources publiques.
Les numéros de ligne renvoient aux fichiers consultés.

## Maintenance

Relevé du 13 décembre 2026. Lecture via le connecteur GitHub et les pages publiques, PowerShell indisponible. Aucun clone, build, test, scan ni compte utilisé. Les dates UTC proviennent des commits retrouvés en tête de branche. Les pages de statistiques peuvent être en cache. Les versions des manifestes ne sont pas des dates de publication. NV = non vérifié. Chaque lien GitHub pointe vers la révision repérée, les chemins sont relatifs à sa racine.

| Projet | Commit daté | Étoiles ≈ | Issues / PR ouvertes | Dernière release visible, date NV |
|---|---|---:|---:|---|
| [Claim Game Auto](https://github.com/Smeagolworms4/claim-game-auto/tree/a07986b63) | 2026-09-03 | 3 | 0 / 0 | [v1.1.0](https://github.com/Smeagolworms4/claim-game-auto/releases), changelog plus récent |
| [vogler](https://github.com/vogler/free-games-claimer/tree/99c1f0530) | 2025-05-15 | 4 500 | 116 / 30 | [v1.8](https://github.com/vogler/free-games-claimer/releases) |
| [claabs](https://github.com/claabs/epicgames-freegames-node/tree/ed51cd04f) | 2026-12-06 | 1 900 | 27 / 0 | [v6.0.0](https://github.com/claabs/epicgames-freegames-node/releases) |
| [MercuryBot](https://github.com/5okin/MercuryBot/tree/4c6391c83) | 2026-12-10 | 21 | 0 / 0 | NV |
| [DoSpamu](https://github.com/DoSpamu/free-games-claimer/tree/3c465964d) | 2026-04-26 | 18 | 0 / 0 | NV |
| [ASFclaim](https://gitlab.com/docker_repos/asfclaim) | NV | NV | NV / NV | 2 releases affichées, dernière NV |
| [AutomatiK](https://github.com/Axyss/AutomatiK/tree/b832ac1e9) | 2026-11-21 | 12 | 0 / 7 | NV |
| [crawler](https://github.com/moonstar-x/free-games-crawler/tree/2322f553f) | 2024-12-28 | 1 | 5 / 0 | [v1.0.2](https://github.com/moonstar-x/free-games-crawler/releases) |

Les tableaux de COMPARISON_MATRIX.md complètent les fiches pour Docker, tests et licences. SECURITY_REVIEW.md distingue exposition potentielle et vulnérabilité documentée.

## 1. Claim Game Auto

Node ESM 1.2.1 (version applicative), Playwright 1.62.0, Croner, image Playwright Noble et tini (`package.json`, `Dockerfile`, `src/index.js:1-44`). Le serveur web Node gère les réglages, l’import de cookies et l’accès VNC (`src/web/server.js:16,84-112,181-199,630`). Le dernier commit traite une confirmation tardive chez Prime. Licence de réutilisation non vérifiée.

- **Extension.** `src/providers/index.js:1-19` enregistre des objets aux méthodes optionnelles isLoggedIn, list, claim, addKey. Legacy active seulement des clés. Ajouter un fournisseur exige son inscription et la prise en charge de ses particularités de connexion. Une URL Microsoft dans `src/runner.js:287` ne prouve aucune découverte Xbox.
- **Découverte.** `src/runner.js:97-146,511-517` appelle isLoggedIn avant list. Un résultat faux permet encore la liste et l’événement listed avant la demande de connexion. Une exception du contrôle de session peut empêcher la liste. detectAll réutilise runAll sans acquisition. Notification available et webhook Discord dans `src/notify.js:37-39`. La livraison systématique hors session reste NV.
- **Epic.** `src/providers/epic.js:217-244` interroge freeGamesPromotions selon pays et langue, parcourt les groupes de promotions, contrôle début inclus, fin exclue et discountPrice strictement nul. Une offre sans slug est écartée. Le parcours navigateur clique le bouton produit puis Place Order (387,407-418). Aucun rapprochement du total final avec l’offre dans ce bloc. Le parcours de déblocage comporte aussi une étape de commande (259-311). Le traiter comme sensible.
- **Steam.** `src/providers/steam.js:116-146,200-213,254-278,337-400` combine recherche de promotions, HTML et appdetails. Une remise connue inférieure à 100 % est rejetée. Un prix indéterminé peut rester dans la liste. Un subid fourni part directement vers addFreeLicense, sinon recherche du formulaire et contrôle visuel de possession. Réponse serveur et parfois relecture de page, sans preuve générale de bibliothèque. Il s’agit d’un ajout de licence gratuite, aucun débit constaté.
- **GOG et Prime.** `src/providers/gog.js:99-122,168-177,204-208` lit la bannière puis visite giveaway/claim et distingue le CAPTCHA lors de l’activation de clés. `src/providers/prime.js:19-48,88-156,277-288` parcourt Luna, clique, recherche une clé ou une confirmation, y compris dans la liste. Un badge ne démontre ni le droit permanent ni l’absence de renouvellement. Activation automatique de clés activée par défaut (`src/config.js:90-92`).
- **Comptes.** Profil persistant par fournisseur (`src/browser.js:124-140`), login interactif et intervention VNC. Plusieurs identités simultanées d’une même boutique NV. `src/config.js:81-82` et `src/web/server.js:111` autorisent l’accès sans identifiants web par défaut. `src/state.js:47,83-89,151-158` sérialise clés et réglages en JSON. Chiffrement applicatif des profils NV. Éviter de reprendre ce modèle de stockage.

## 2. vogler/free-games-claimer

Application JS 1.4.0, playwright-firefox ^1.52.0 et plugin stealth (`package.json`). Scripts par enseigne partageant config et utilitaires. Le CMD du Dockerfile enchaîne Epic, Prime et GOG. Un nouveau script demande aussi son intégration au lancement. `steam-games.js:40-49` lit une bibliothèque communautaire, acquisition Steam NV.

- `epic-games.js:29,48,102-107,140-159,259-278` ouvre un profil Firefox persistant, applique stealth, cherche le libellé Free Now puis clique Place Order hors DRYRUN. CAPTCHA signalé à l’utilisateur. Aucun contrôle numérique du total repéré. Les [PR 599](https://github.com/vogler/free-games-claimer/pull/599) et [602](https://github.com/vogler/free-games-claimer/pull/602) concernent les sélecteurs et la confirmation de compte. Elles ne prouvent pas un correctif livré.
- `gog.js:50-71,98-120` gère connexion, second facteur, bannière et URL de claim. `prime-gaming.js:47-74,122-192` traite connexion et cartes Claim/Get game. Pas de garantie de total nul identifiée.
- `src/config.js:4,23-47` lit data/config.env ou l’environnement, mots de passe et secrets OTP inclus. BROWSER_DIR permet des profils séparés par lancement. Notification Apprise, Discord indirect, livraison NV. VNC pour intervention, tableau de gestion de comptes NV. Tests présents dans test/, couverture NV.

## 3. claabs/epicgames-freegames-node

Application 6.0.0, TypeScript, Node 26, Playwright 1.64 et Axios ^1.20.0 (`package.json`, `Dockerfile`). `entrypoint.sh:26-39` organise Xvfb et Supercronic. Spécialisé Epic, adaptateurs de notification distincts (`src/notify.ts:43-44`, Discord). Aucune interface multiboutique observée.

- `src/index.ts:26-69,87-99` parcourt config.accounts, renouvelle l’autorisation appareil, valide ou restaure les cookies puis interroge les offres. La découverte suit l’authentification. Serveur de connexion et validation par l’utilisateur, console de gestion multi-enseignes NV. Traitement exact MFA/CAPTCHA NV.
- `src/puppet/free-games.ts:65-91,142-143,257-298` pagine GraphQL, contrôle périodes, prix soldé nul, possession et prérequis. `src/purchase.ts:13-18` assemble les identifiants de plusieurs offres dans un lien. Le programme journalise et envoie ce lien, la commande reste humaine. Aucun contrôle du total du panier final démontré.
- `src/common/device-auths.ts:29-56` écrit device-auths.json en clair. Une issue ouverte demande comment signaler un problème en privé, sans établir de faille. Le message du dernier commit sur les dépendances ne remplace pas un scan.

## 4. MercuryBot

Python 3.12, discord.py ~=2.7.1, requests ~=2.34.2 et Playwright ~=1.63.0 (`requirements.txt`, `Dockerfile`). `main.py:12-66` charge dynamiquement les modules de stores/ autour de Store (`stores/_store.py`) et initialise Discord, X et Bluesky. Ajout par module. `stores/epic.py:28-31` référence promotions et lien de checkout, `stores/steam.py:15-32` recherche jeux et DLC puis analyse le HTML, `stores/psplus.py:13-49` lit PlayStation Plus. Modules epic_mobile.py, gog.py et luna.py présents, fonctionnement NV. Aucun achat repéré dans le flux étudié.

## 5. DoSpamu/free-games-claimer

Surcouche Node 1.4.0. `Dockerfile:3-20` hérite de l’image tierce enhanced, copie trois modules et run.js, lance Prime, GOG, Epic et AliExpress. `run.js:52-69,84,104-128` relaie l’environnement aux scripts, compare les compteurs avant/après et peut notifier Discord avec capture. Ajouter une plateforme dépend des scripts de l’image. Ni leur version réelle, ni les prix, sessions, MFA ou acquisitions ne se déduisent du fork. noVNC testé par HTTP.

## 6. ASFclaim Dockerized

[GitLab](https://gitlab.com/docker_repos/asfclaim) affiche une création le 05/07/2022, 91 commits et MIT. La description annonce Steam via ArchiSteamFarm, jeux et DLC gratuits ou remisés à 100 %, Discord facultatif. API publique et fichiers bruts main inaccessibles, pages blob limitées à Loading. **Aucune lecture du code possible.** Toutes les propriétés techniques, y compris le contrôle du prix et la licence exacte du code embarqué, restent non vérifiées.

## 7. AutomatiK

Version 0.1.0, Python ^3.10, discord-py ^2.7.1, requests ^2.34.2 (`pyproject.toml`). `automatik/bot.py:30,60-64,130-175` charge les services, compare avec la base, distingue nouveautés et expirations puis applique les choix du serveur Discord. Repli LLM facultatif. `automatik/services/epic.py:18-36` vérifie prix initial moins remise égal à zéro et promotion présente. `steam.py:19-45` dans le même dossier analyse les résultats HTML. Ajout via ServiceLoader. [PR 35](https://github.com/Axyss/AutomatiK/pull/35) sur soupsieve, [34](https://github.com/Axyss/AutomatiK/pull/34) sur pydantic-settings. Aucun checkout vu.

## 8. moonstar-x/free-games-crawler

Python 3.12 Alpine, requests 2.32.3, pytest 8.3.1 (`Dockerfile`, `requirements.txt`, test/). `main.py` déclenche le planificateur. `pkg/crawlers/__init__.py:9-15` et `pkg/crawling/factory.py:7-15` découvrent les modules make et injectent un client HTTP. `pkg/crawlers/epicgames.py` et `steam.py` ciblent promotions Epic et recherche Steam HTML. `pkg/runner/offer_crawler.py:1-6` utilise cache et publication Redis. Discord direct et acquisition NV. Les demandes ouvertes GOG et Prime ne valent pas implémentation. Dernier commit relatif à une valeur nulle côté Epic.

