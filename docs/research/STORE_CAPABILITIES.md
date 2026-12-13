# Matrice des capacités des stores

> Profil : Expert API stores. Recherche du 2026-12-13.
> Règle de lecture : tout endpoint cité est attesté par une source (doc officielle ou code open source qui l'appelle) ou marqué **testé** (une seule requête GET anonyme, le 2026-12-13, réponse HTTP 200). Toute affirmation sans source porte la mention **non vérifié**.
> Hors périmètre : l'analyse détaillée du code de vogler/free-games-claimer, claim-game-auto, MercuryBot, epicgames-freegames-node, asfclaim, AutomatiK et free-games-crawler, déjà faite par une autre IA.

## Constats transverses

1. **Aucune plateforme n'offre d'API officielle de récupération (claim) destinée aux tiers.** Toute récupération automatique passe par la session web de l'utilisateur (cookies) et un navigateur ou des requêtes HTTP qui imitent le site. Les CGU de Steam (§4.C) et de GOG (clause citée de seconde main) interdisent explicitement l'automatisation.
2. **La découverte publique est solide pour Epic, Steam, GOG et itch.io** (endpoints JSON ou RSS anonymes). Ailleurs (Amazon, Ubisoft, Humble, IndieGala), elle passe par le rendu de pages HTML (Playwright dans LootScraper) : c'est fragile et ça dépend des sélecteurs.
3. **Les CAPTCHA sont documentés par l'éditeur lui-même** (Epic a une page d'aide dédiée aux CAPTCHA au moment du claim). Plusieurs projets récents les contournent avec un solveur IA ou FlareSolverr, ce que ZeroLoot s'interdit (voir ALTERNATIVES.md).
4. **Amazon Prime Gaming n'existe plus sous ce nom.** Les avantages sont intégrés à Amazon Luna depuis octobre 2025. Beaucoup d'offres Prime livrent un **code à utiliser sur une autre plateforme** (GOG, Epic, Legacy Games…), d'où le besoin d'un modèle « offre sur A, licence sur B ».
5. **Licence liée à un abonnement** pour PS Plus et pour les jeux Xbox One de l'ancien Games with Gold, contre une **licence permanente** pour Epic, GOG, Steam (gratuit à garder), itch.io et Ubisoft. Le modèle de données doit distinguer `ownership: permanent | subscription`.

---

## P1

### Epic Games Store

- **Découverte publique** : `GET https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=en-US&country=US&allowCountries=US`, endpoint non documenté officiellement mais utilisé par [LootScraper `epicApi.ts`](https://github.com/eikowagenknecht/lootscraper/blob/main/src/services/scraper/implementations/epicApi.ts). **Testé** avec `country=FR` : JSON `data.Catalog.searchStore.elements[]` avec les blocs `promotions`. Une alternative existe en GraphQL (`https://store.epicgames.com/graphql`, ancienne implémentation de LootScraper, requêtes dans [SD4RK/epicstore_api](https://github.com/SD4RK/epicstore_api)). Les jeux mobiles gratuits de la semaine (Android partout, iOS dans l'UE) sont scrapés séparément par LootScraper (`epicmobile/`) ([news Epic](https://store.epicgames.com/news/residual-is-free-this-week-on-the-epic-games-store-for-mobile)).
- **Découverte authentifiée** : rien de nécessaire, la découverte publique suffit.
- **Authentification** : pas d'OAuth public pour les opérations de boutique. Les outils communautaires utilisent le code d'autorisation de la page de connexion Epic ou l'import de session du launcher ([Legendary](https://github.com/derrod/legendary), GPL-3.0 : `auth --code`, `--sid`, `--import`). MFA possible sur le compte.
- **Possession** : `legendary list` liste la bibliothèque (API launcher, non documentée). **Non vérifié** : couverture des DLC.
- **Récupération auto** : par navigateur (flux de commande à 0 €). Epic publie une page d'aide « I can't complete purchases or claim free games because of a CAPTCHA error » ([Epic Help](https://www.epicgames.com/help/c-202300000001639/c-202300000001736/i-can-t-complete-purchases-or-claim-free-games-because-of-a-captcha-error-a202300000017583), titre seul, page 403 pour un client automatisé). Le wiki de Revadike/epicgames-freebies-claimer avertit que l'automatisation peut être vue comme un abus et mener à une suspension ([wiki](https://github-wiki-see.page/m/Revadike/epicgames-freebies-claimer/wiki/Automatically-collect-freebies-with-Github-Actions)).
- **CGU** : texte officiel inaccessible (legal.epicgames.com redirige vers une connexion, epicgames.com/tos renvoie 403). Une clause interdisant les bots pour automatiser l'usage des produits est citée par un tiers ([ConductAtlas](https://conductatlas.com/platform/epic-games/epic-games-terms-of-service/provision/CA-P-023161/no-bot-software-or-automated-gameplay-use/)) : **non vérifié** sur le texte officiel.
- **Licence** : permanente une fois récupérée (« free to keep », **non vérifié** dans les CGU).
- **Verdict** : Découverte **Oui** · Récupération auto **Risquée** (CAPTCHA) · Priorité MVP **1** (découverte et notification ; récupération assistée avec repli manuel).

### Steam

- **Découverte publique** :
  - Recherche boutique `https://store.steampowered.com/search/?maxprice=free&category1=<type>&specials=1`, puis page `https://store.steampowered.com/app/<appid>` pour la date de fin ([LootScraper `steam/base.ts`](https://github.com/eikowagenknecht/lootscraper/blob/main/src/services/scraper/implementations/steam/base.ts), rendu HTML).
  - Variante JSON `https://store.steampowered.com/search/results/?maxprice=free&specials=1&json=1` : **testé** (200, `items[]`), non documentée.
  - `https://store.steampowered.com/api/appdetails?appids=<id>&filters=price_overview` : **testé** (200), non documenté officiellement.
  - Filtrer les faux positifs : free-to-play, week-ends gratuits, objets de la boutique de points.
- **Découverte authentifiée** : rien de nécessaire.
- **Authentification** : Steam Web API par clé ([Steamworks IPlayerService](https://partner.steamgames.com/doc/webapi/IPlayerService)). Récupérer une licence demande une session Steam (cookies web ou client SteamKit2). Steam Guard (MFA) est fréquent.
- **Possession** : `GET .../IPlayerService/GetOwnedGames/v1/` (`key`, `steamid`, `include_appinfo`, `include_played_free_games`, `appids_filter`), uniquement si la bibliothèque est visible par le demandeur ([doc Steamworks](https://partner.steamgames.com/doc/webapi/IPlayerService) ; la doc indique l'hôte `partner.steam-api.com` ; l'hôte public `api.steampowered.com` est **non vérifié** dans la doc consultée).
- **Récupération auto** : en HTTP par `POST https://store.steampowered.com/freelicense/addfreelicense/<subID>` avec une session ([ArchiSteamFarm `ArchiWebHandler.cs` l.1540](https://github.com/JustArchiNET/ArchiSteamFarm/blob/main/ArchiSteamFarm/Steam/Integration/ArchiWebHandler.cs), Apache-2.0) ; commande `addlicense` « free games only » ([wiki ASF](https://github.com/JustArchiNET/ArchiSteamFarm/wiki/Commands)). Pas de CAPTCHA connu sur ce flux (**non vérifié**).
- **CGU** : [Steam Subscriber Agreement §4.C](https://store.steampowered.com/subscriber_agreement/) : « You may not use any form of scripts, bots, macros, or other non-human-controlled systems ("Automation") to interact with Content and Services on Steam in any manner… ». §4.D : sanctions possibles sans préavis. §2.A : « licensed, not sold ».
- **Licence** : permanente pour les promotions gratuites à garder (§3.G « free Subscription »), révocable selon le §2.A.
- **Verdict** : Découverte **Oui** · Récupération auto **Risquée** (techniquement simple, contractuellement interdite) · Priorité MVP **1** (découverte et vérification de possession ; récupération désactivée par défaut et soumise à l'accord explicite de l'utilisateur).

### GOG

- **Découverte publique** :
  - Cadeaux : bannière `giveaway-banner` de `https://www.gog.com/#giveaway` (rendu HTML, [LootScraper `gog/games.ts`](https://github.com/eikowagenknecht/lootscraper/blob/main/src/services/scraper/implementations/gog/games.ts)).
  - Catalogue : `https://catalog.gog.com/v1/catalog`, non documenté par GOG, documenté par la communauté ([fil GOG « unofficial API documentation »](https://www.gog.com/forum/general/unofficial_gog_api_documentation), [Yepoleb/gogapidocs](https://github.com/Yepoleb/gogapidocs)). **Testé** `?price=between:0,0` : 200, 1012 produits, majoritairement gratuits en permanence. Le filtre exact « remise de 100 % temporaire » est **non vérifié**.
  - Ancien endpoint `https://www.gog.com/games/ajax/filtered?price=free` : **testé**, renvoie 0 résultat (probablement abandonné).
  - Gratuits partenaires : `https://www.gog.com/partner/free_games` (LootScraper `gog/alwaysfree.ts`).
- **Authentification** : OAuth2 du client Galaxy, `https://auth.gog.com/auth` puis `https://auth.gog.com/token` (`authorization_code` / `refresh_token`) ([gogapidocs auth](https://gogapidocs.readthedocs.io/en/latest/auth.html)). C'est un client_id du client officiel, pas une API ouverte aux tiers. 2FA par e-mail ou codes de secours (feldorn gère les codes de secours GOG).
- **Possession** : `GET https://embed.gog.com/user/data/games` renvoie `owned[]` ([gogapidocs account](https://gogapidocs.readthedocs.io/en/latest/account.html)).
- **Récupération auto** : par navigateur, clic sur la bannière de cadeau (feldorn, spin311). CAPTCHA : **non vérifié**.
- **CGU** : citation de seconde main : « Do not create, use, make available and/or distribute cheats, exploits, automation software, robots, bots, mods, hacks, spiders… » ([forum GOG](https://www.gog.com/forum/general/does_the_user_agreement_intentionally_disallow_modding)) ; texte de référence sur [support.gog.com/hc/articles/212632089](https://support.gog.com/hc/articles/212632089), **non vérifié** dans le texte en vigueur (révision du 17/02/2024).
- **Licence** : permanente, sans DRM.
- **Verdict** : Découverte **Oui** (cadeaux par HTML, catalogue par JSON) · Récupération auto **Risquée** · Priorité MVP **1**.

### Amazon Prime Gaming / Luna

- **Contexte** : Prime Gaming est intégré à Amazon Luna depuis octobre 2025 ; les jeux PC mensuels continuent ([Engadget](https://www.engadget.com/gaming/amazon-luna-will-offer-controller-free-party-games-in-an-attempt-to-woo-prime-subscribers-130004416.html), [FAQ Amazon Luna](https://www.amazongamestudios.com/en-us/news/articles/new-luna-faq)).
- **Découverte publique** : `https://luna.amazon.com/claims/home`, rendu HTML et filtre `offer-filter-button-Game` ([LootScraper `amazon/base.ts`](https://github.com/eikowagenknecht/lootscraper/blob/main/src/services/scraper/implementations/amazon/base.ts)). Ancienne API GraphQL `https://gaming.amazon.com/graphql` avec en-tête `csrf-token` ([SuperSonicHub1/prime-gaming-graphql](https://github.com/SuperSonicHub1/prime-gaming-graphql), 2021, probablement obsolète : **non vérifié**).
- **Authentification** : compte Amazon par cookies de session, MFA fréquent. Abonnement Prime actif obligatoire pour récupérer ([doc Amazon fraud & abuse](https://developer.amazon.com/docs/primegaming/integrations/fraud-abuse.html)).
- **Possession** : pas d'endpoint attesté. La licence finale vit souvent sur une autre plateforme (code GOG, Epic, Legacy Games, Amazon Games app).
- **Récupération auto** : par navigateur (feldorn, P-Adamiec). Le code obtenu doit ensuite être utilisé sur la plateforme cible, qui peut demander son propre CAPTCHA.
- **CGU** : clause sur l'automatisation non trouvée ([Luna Terms of Use](https://digprjsurvey.amazon.com/csad/help/node/G5FYRVVJK7KFGQQN), **non vérifié**).
- **Licence** : jeux obtenus permanents (**non vérifié**) ; jeux cloud Luna liés à l'abonnement.
- **Verdict** : Découverte **Partielle** (HTML authentifié ou semi-public, fragile) · Récupération auto **Risquée** · Priorité MVP **2**.

### PlayStation Store / PS Plus

- **Découverte publique** : pas d'API officielle. API GraphQL de la boutique `https://web.np.playstation.com/api/graphql/v1/` avec requêtes persistées (hash sha256 capturé dans le navigateur, qui change avec les mises à jour) ([mrt1m/playstation-store-api](https://github.com/mrt1m/playstation-store-api), MIT ; [psn-api](https://github.com/achievements-app/psn-api)). L'annonce mensuelle se fait sur le PlayStation Blog (flux RSS **non vérifié**).
- **Authentification** : compte PSN par cookies ou NPSSO (psn-api), MFA possible.
- **Possession** : bibliothèque via les API PSN non officielles (psn-api) : **non vérifié** pour les jeux PS Plus.
- **Récupération auto** : ajout à la bibliothèque sur le site web ; aucun outil open source fiable identifié. **Non**.
- **Licence** : liée à l'abonnement PS Plus actif.
- **Verdict** : Découverte **Partielle** · Récupération auto **Non** · Priorité MVP **3** (notification seule).

### Microsoft Store / Xbox

- **Contexte** : Games with Gold a pris fin le 1er septembre 2023 ; Game Pass Core (catalogue tournant) l'a remplacé ; les jeux Xbox One déjà récupérés restent liés à l'abonnement, les jeux Xbox 360 sont conservés ([Windows Central](https://www.windowscentral.com/gaming/as-xbox-games-with-gold-comes-to-an-end-these-are-your-final-free-games), [Engadget](https://www.engadget.com/xbox-game-pass-core-replaces-live-gold-on-september-14th-143904124.html)). Les promotions gratuites à garder sur le Microsoft Store sont ponctuelles.
- **Découverte publique** : `displaycatalog.mp.microsoft.com/v7.0/products` répond (**testé**, 200) mais aucune source open source ne l'atteste dans cette recherche : **non vérifié**. L'endpoint Game Pass `catalog.gamepass.com/sigls` n'est attesté par aucune source trouvée.
- **Authentification** : compte Microsoft (OAuth MSA / Xbox Live), MFA.
- **Récupération auto** : P-Adamiec la revendique pour le Microsoft Store (navigateur) ; mécanisme **non vérifié**.
- **Licence** : Microsoft Store gratuit à garder permanent ; Game Pass lié à l'abonnement.
- **Verdict** : Découverte **Partielle** · Récupération auto **Risquée** · Priorité MVP **3**.

### Ubisoft Connect

- **Découverte publique** : bannière `c-focus-banner` de `https://store.ubi.com/us/` (rendu HTML, [LootScraper `ubisoft.ts`](https://github.com/eikowagenknecht/lootscraper/blob/main/src/services/scraper/implementations/ubisoft.ts)). Les annonces paraissent sur news.ubisoft.com, par exemple For Honor offert jusqu'au 28/09/2026, à garder ([Ubisoft News](https://news.ubisoft.com/en-us/article/1ITnePLUz8zbDcsxDsb0mB/ubisoft-40th-anniversary-sale-for-pc-for-honor-giveaway-assassins-creed-black-flag-resynced-has-first-sale)).
- **Authentification** : compte Ubisoft (session), 2FA possible. API ubiservices : **non vérifié**.
- **Possession** : **non vérifié**.
- **Récupération auto** : par navigateur (P-Adamiec) ; feldorn se limite à la notification.
- **Licence** : permanente pour les cadeaux (« keep it permanently » dans l'annonce For Honor).
- **Verdict** : Découverte **Partielle** · Récupération auto **Risquée** · Priorité MVP **2** (notification).

## P2

### EA App
- Découverte : aucun endpoint public attesté. Les jeux EA gratuits arrivent surtout par Prime/Luna ou Epic (**non vérifié**). Authentification : compte EA, MFA. Récupération : aucun outil identifié.
- **Verdict** : Découverte **Non** (à traiter en indirect) · Récupération **Non** · Priorité **hors MVP**.

### Humble Bundle
- Découverte : `https://www.humblebundle.com/store/search?sort=discount&filter=onsale`, rendu HTML ([LootScraper `humble.ts`](https://github.com/eikowagenknecht/lootscraper/blob/main/src/services/scraper/implementations/humble.ts)). `.../store/api/search` **testé** : 403 (protection côté serveur, ne pas insister). Humble Choice dépend d'un abonnement.
- Récupération : les jeux gratuits demandent un compte et produisent souvent une clé Steam (**non vérifié**). feldorn se limite à la notification.
- **Verdict** : Découverte **Partielle** · Récupération **Non** · Priorité **2** (notification).

### Fanatical
- Pas de page officielle de jeux gratuits ([issue vogler #238](https://github.com/vogler/free-games-claimer/issues/238)) ; les cadeaux accompagnent des soldes, une inscription à la newsletter ou une liaison avec Steam ([blog Fanatical](https://www.fanatical.com/en/blog/what-free-games-can-you-get-fanatical-winter-sale)).
- **Verdict** : Découverte **Non** (directe) · Récupération **Non** · Priorité **hors MVP**.

### itch.io
- Découverte publique : toute page de navigation suivie de `.xml` donne un flux RSS ([doc itch.io API overview](https://itch.io/docs/api/overview), [annonce RSS](https://itch.io/updates/rss-feeds-for-browsing-games)). `https://itch.io/games/on-sale.xml` **testé** (200, items) ; `https://itch.io/feed/sales.xml` **testé** (200, vide). Le flux « on sale » ne liste qu'une partie des soldes : ItchClaim parcourt plutôt les pages `itch.io/s/<id>` ([ItchClaim](https://github.com/Smart123s/ItchClaim)).
- Authentification : **API officielle** par clé ou OAuth à scopes ([itch.io server-side API](https://itch.io/docs/api/serverside)).
- Possession : `GET https://api.itch.io/profile/owned-keys` (scope `profile:owned`, paginé) : officiel.
- Récupération : par le web ; ItchClaim franchit la protection Cloudflare au login avec FlareSolverr (contournement, interdit pour ZeroLoot).
- Licence : permanente (clé de téléchargement).
- **Verdict** : Découverte **Oui** · Récupération **Risquée** · Priorité **2** (seule plateforme avec une vérification de possession officielle).

### IndieGala
- Découverte : `freebies.indiegala.com`, compte requis pour récupérer ; CAPTCHA signalé en 2018 ([fil WeMod](https://community.wemod.com/t/free-games-indiegala-mega-thread/175853)), **non vérifié** aujourd'hui. Récupération par extension navigateur dans spin311.
- **Verdict** : Découverte **Partielle** · Récupération **Risquée** · Priorité **3**.

### Battle.net
- Aucun programme de jeux gratuits à garder ni d'API boutique identifiés (**non vérifié**).
- **Verdict** : Découverte **Non** · Récupération **Non** · **Hors MVP**.

### Nintendo eShop
- Pas de promotions gratuites à garder connues. Wrappers non officiels de prix ([nintendo-switch-eshop](https://lmmfranco.github.io/nintendo-switch-eshop/docs/Welcome)) ; endpoints internes non documentés.
- **Verdict** : Découverte **Partielle** (prix) · Récupération **Non** · **Hors MVP**.

## P3

### Google Play
- Pas d'API publique de catalogue pour les consommateurs (**non vérifié**). LootScraper passe par l'agrégateur AppAgg (`appAgg.ts`).
- **Verdict** : Découverte **Non** (directe) · Récupération **Non** · **Hors MVP**.

### Apple App Store
- API officielle iTunes Search et Lookup : `https://itunes.apple.com/search`, `https://itunes.apple.com/lookup?id=<id>&country=<cc>`, champs de prix, environ 20 appels par minute ([doc Apple](https://performance-partners.apple.com/search-api)) ; **testé**. Elle permet de vérifier le prix d'une application connue mais ne liste pas les promotions (LootScraper utilise l'agrégateur AppRaven).
- **Verdict** : Découverte **Partielle** (vérification seulement) · Récupération **Non** · **Hors MVP**.

---

## Tableau récapitulatif

| Plateforme | Découverte publique | Méthode | Auth (MFA) | Possession vérifiable | Récup. auto | CGU anti-automatisation | Licence | Priorité |
|---|---|---|---|---|---|---|---|---|
| Epic | Oui | JSON `freeGamesPromotions` | Code d'autorisation / session (MFA) | Oui (non officiel) | Risquée (CAPTCHA) | Probable, non vérifié | Permanente | **MVP 1** |
| Steam | Oui | HTML et JSON de la boutique | Clé Web API ; session (Steam Guard) | **Oui (officiel, clé)** | Risquée (§4.C) | **Oui, cité** | Permanente | **MVP 1** |
| GOG | Oui | HTML (cadeaux) et JSON (catalogue) | OAuth Galaxy (2FA) | Oui (non officiel) | Risquée | Oui (seconde main) | Permanente | **MVP 1** |
| Prime/Luna | Partielle | HTML | Cookies Amazon (MFA) + Prime | Non (licence ailleurs) | Risquée | Non vérifié | Permanente (codes) | MVP 2 |
| Ubisoft | Partielle | HTML | Session (2FA) | Non vérifié | Risquée | Non vérifié | Permanente | MVP 2 |
| itch.io | Oui | RSS officiel | **Clé / OAuth officiels** | **Oui (officiel)** | Risquée (Cloudflare) | Non vérifié | Permanente | MVP 2 |
| Humble | Partielle | HTML (API en 403) | Session | Non vérifié | Non | Non vérifié | Clé (souvent Steam) | MVP 2 (notif.) |
| PlayStation | Partielle | GraphQL non officiel | NPSSO/cookies (MFA) | Non vérifié | Non | Non vérifié | Abonnement | 3 (notif.) |
| Microsoft/Xbox | Partielle | Non vérifié | MSA (MFA) | Non vérifié | Risquée | Non vérifié | Mixte | 3 |
| IndieGala | Partielle | HTML | Session | Non | Risquée (CAPTCHA ?) | Non vérifié | Clé | 3 |
| EA App | Non | — | — | — | Non | — | — | Hors MVP |
| Fanatical | Non | — | — | — | Non | — | Clé Steam | Hors MVP |
| Battle.net | Non | — | — | — | Non | — | — | Hors MVP |
| Nintendo | Partielle (prix) | Wrappers non officiels | — | — | Non | — | — | Hors MVP |
| Google Play | Non | — | — | — | Non | — | — | Hors MVP |
| Apple | Partielle | API iTunes officielle | — | — | Non | — | — | Hors MVP |

## Inconnues à vérifier

1. Texte officiel des CGU Epic (clause sur les bots et l'automatisation), à lire avec un navigateur humain.
2. Texte en vigueur de l'accord utilisateur GOG (version du 17/02/2024), clause « automation software ».
3. Clauses d'automatisation des conditions Amazon Luna/Prime, Ubisoft, PlayStation et Microsoft.
4. Filtre `catalog.gog.com` qui isole une remise **temporaire** de 100 % (paramètres `discounted`/`price` à confirmer sur gogapidocs).
5. Hôte public de `GetOwnedGames` (`api.steampowered.com`) et présence des licences gratuites récupérées dans la réponse.
6. Fréquence et déclencheurs du CAPTCHA Epic au claim (comptes neufs, IP de datacenter, VPN ?).
7. Existence d'une source structurée pour PS Plus (RSS du PlayStation Blog) et pour les cadeaux Ubisoft (alternative au HTML).
8. Validité actuelle de l'API GraphQL `gaming.amazon.com` après la migration vers Luna.
9. Limites de requêtes des endpoints publics (Epic, Steam, GOG), non documentées : prévoir un backoff prudent et du cache.
10. Résultat du 403 de l'API Humble : protection anti-bot à respecter, pas à contourner.
