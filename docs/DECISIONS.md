# Décisions (ADR courts)

## D001 — 2026-12-13 — Dépôt indépendant à côté de DMS-PROD
`C:\Users\Dams\Github\ZeroLoot`, dépôt Git autonome, sans lien avec DMS-PROD ni avec les autres dépôts.

## D002 — 2026-12-13 — Orchestration : Loom via le CLI, sans MCP pour l'instant
Le daemon Loom 2.1.0 tourne, et `loom init` détecte claude-code, codex et opencode. Le MCP Loom n'est enregistré ni dans Claude ni dans Codex : `loom connect` modifierait leur configuration globale, ce qui demande l'accord de l'utilisateur. Le CLI (`loom orchestrate`, `loom review`, `loom spawn`) suffit, donc rien n'est bloqué. Pour l'étude préalable (lecture seule, fichiers distincts, sans conflit possible), on a lancé directement `codex exec` et un sous-agent Claude : c'est moins coûteux qu'un orchestrateur Loom qui planifie.

## D003 — 2026-12-13 — Mode par défaut BALANCED
2 workers (Claude Code et Codex), délégation sur un seul niveau, branche `integration` pour intégrer.

## D004 — 2026-12-13 — Socle applicatif validé
Validé par l'utilisateur, sans modification : Python 3.12 + FastAPI, SQLite (WAL) + SQLAlchemy/Alembic, React + TypeScript + Vite servi en statique par le backend. Monolithe modulaire dans un seul conteneur, ClaimGuard, récupération automatique désactivée par défaut. Détail : docs/architecture/ARCHITECTURE_DECISION.md. Phase 2 lancée par un plan Loom BALANCED (Claude orchestrateur, workers Claude et Codex).

## D005 — 2026-12-13 — Déploiement par Semaphore/Ansible dans DMS-PROD
Le déploiement vit dans DMS-PROD (`ANSIBLE/playbooks/docker/projects/zeroloot`, entrée `zeroloot` du catalogue Semaphore, cible `docker_media` → PROX-DOCKER .162, port 10030). Le playbook clone ce dépôt sur l'hôte et construit l'image. ZeroLoot ne contient aucun fichier de déploiement propre au homelab. Contrat imposé à l'image :
- `Dockerfile` à la racine du dépôt ;
- HTTP sur le port 8000 du conteneur, `GET /health` → 200, `python` disponible (healthcheck) ;
- utilisateur non root UID 10001 ;
- données dans `ZEROLOOT_DATA_DIR=/data` (volume) ;
- clé maîtresse lue depuis le fichier `ZEROLOOT_MASTER_KEY_FILE` (32 octets en base64) ;
- racine en lecture seule, écriture uniquement dans `/data` et `/tmp`.

## D006 — 2026-12-13 — Authentification locale de l'interface et service de la SPA par le backend
- **Compte unique** : un seul administrateur, créé au premier lancement depuis un écran de setup (`POST /api/v1/auth/setup`).
  - La création est sérialisée par `BEGIN IMMEDIATE`. Une fois le compte créé, la route renvoie 409.
  - Pas de compte par défaut ni de mot de passe initial dans la configuration.
  - Conséquence : tant que le setup n'est pas fait, toute personne qui atteint l'instance peut créer le compte. Ne pas exposer l'instance avant le setup.
- **Mots de passe** : hachés en argon2 (`argon2-cffi`, paramètres par défaut), 12 caractères au minimum.
  - Le login renvoie une erreur générique et vérifie un hachage factice quand l'utilisateur est inconnu.
  - Les erreurs de validation ne renvoient jamais les champs soumis.
- **Sessions côté serveur** : table `ui_sessions`, durée de 7 jours.
  - Le jeton aléatoire (`secrets.token_urlsafe(32)`) n'est stocké que sous forme de SHA-256.
  - Il est transmis dans le cookie `zeroloot_session` : `HttpOnly`, `SameSite=Strict`, `Path=/`, et `Secure` si `ZEROLOOT_COOKIE_SECURE=true`.
  - Les POST d'authentification exigent `application/json`. Avec `SameSite=Strict`, cela fait office de protection CSRF de base.
  - Les réponses `/api/*` portent `Cache-Control: no-store`.
- **SPA servie par le backend** : FastAPI sert le build Vite depuis `ZEROLOOT_STATIC_DIR`.
  - Le fichier demandé est servi s'il existe sous la racine (contrôle anti-traversée), sinon `index.html` en repli pour le routage côté client.
  - `/api/*` et `/health` ne passent jamais par ce repli (404 JSON).
  - Un seul conteneur, une seule origine : pas de CORS.
- Raisons : simplicité en self-hosted (une instance, un administrateur), aucun secret par défaut, déploiement mono-conteneur conforme à D004 et D005. Le multi-utilisateur et le SSO ou un proxy d'authentification restent possibles plus tard.

## D007 — 2026-12-13 — Découverte : planificateur en processus, modèle d'offres et connecteurs publics
- **Planificateur** (`zeroloot/scheduler.py`) : en processus, dans la boucle asyncio de l'application. Chaque connecteur s'exécute hors de la boucle (`asyncio.to_thread`).
  - Intervalle `ZEROLOOT_SCAN_INTERVAL_HOURS` : 6 h par défaut, `0` = désactivé (tests, CI), sinon entre 0,25 et 8760 h. Toute autre valeur fait échouer le démarrage.
  - Verrou en mémoire : un seul scan à la fois. `POST /api/v1/scans` renvoie 202 `{"status":"started"}`, ou 409 si un scan est en cours. Corps JSON exigé (415 sinon, comme les POST d'authentification).
  - Scan au démarrage (`trigger=startup`) si aucun scan n'existe ou si le dernier date de plus d'un intervalle. Ensuite `scheduled` ; `manual` depuis l'API.
  - Au démarrage, les exécutions restées `running` sont closes en `error` (« Scan interrompu »).
  - Erreurs isolées par connecteur : un connecteur en échec n'empêche ni les autres ni l'affichage des offres déjà connues.
- **Modèle d'offres** (migration Alembic `0002`) :
  - `offers` : `kind` (`game`|`dlc`), `ownership` (`permanent`|`subscription`), `license_platform` (plateforme de la licence, distincte de celle de l'offre ; par défaut la même), `url` officielle, `image_url`, `starts_at`, `ends_at`, `first_seen_at`, `last_seen_at`. Dates en UTC.
  - Statut **calculé à la lecture**, jamais stocké : `upcoming` si `starts_at` est futur ; `expired` si `ends_at` est passé ; sans date de fin, `expired` si l'offre est absente du dernier scan réussi de sa plateforme ; sinon `active`.
  - Déduplication par `(plateforme, external_id)` (upsert) ; aucune offre n'est supprimée (historique conservé).
  - `scan_runs` : connecteur, déclencheur, début, fin, statut (`running`|`ok`|`degraded`|`error`), nombre d'offres, message court (300 caractères au plus, sans secret ; pour une exception inattendue, seul le type est journalisé).
  - `platforms` : état du connecteur (`unknown`|`ok`|`degraded`|`error`), dernier scan, dernier succès, dernier message.
- **Connecteurs** (`zeroloot/connectors/`) : bibliothèque standard uniquement (`urllib.request`, `json`, `html.parser`), User-Agent `ZeroLoot/<version> (+self-hosted)`, délai de 15 s, réponse limitée à 5 Mo, une seule nouvelle tentative (après 2 s) sur erreur réseau ou 5xx.
  - HTTP 403/429 ou page de défi anti-bot / CAPTCHA détectée → `ConnectorDegraded` (statut `degraded`), sans nouvelle tentative.
  - Epic : `freeGamesPromotions` (**testé**, `country=FR`). Seules les promotions avec `discountPercentage` = 0 (prix final nul chez Epic) sont retenues ; DLC selon `offerType`.
  - Steam : `search/results/?maxprice=free&specials=1&json=1` (**testé** ; l'ajout de `category1=998|21` n'a **pas** été testé sur Steam), puis `api/appdetails?…&filters=price_overview` (**testé**). Offre retenue seulement si remise 100 %, prix final 0 et prix initial > 0 (exclut free-to-play permanents, week-ends gratuits, objets de la boutique de points). 25 fiches au plus par scan, 1,5 s entre deux appels. Steam ne fournit pas de date de fin.
  - GOG : bannière `giveaway-banner` de la page d'accueil (attestée par LootScraper, rendu HTML) ; date de fin lue dans le compte à rebours s'il existe.
  - Aucun endpoint hors de docs/research/STORE_CAPABILITIES.md.
- Raisons : un seul conteneur sans service supplémentaire (ni Celery/Redis ni APScheduler), aucune nouvelle dépendance Python (sandbox sans PyPI), tests entièrement hors ligne sur fixtures, règle produit « une offre détectée est toujours affichée » (la découverte ne dépend d'aucun compte).
- Limites : verrou et planificateur valables pour **un seul processus** uvicorn (pas de multi-workers). Connecteurs **non validés contre les vrais stores** (fixtures synthétiques).

## D008 — 2026-12-14 — Chiffrement en enveloppe et notifications Discord
- **Chiffrement en enveloppe** (`zeroloot/crypto.py`, bibliothèque `cryptography`, déjà présente) :
  - KEK = clé maîtresse de 32 octets, en base64 dans le fichier `ZEROLOOT_MASTER_KEY_FILE` (hors base). Relue à chaque usage, jamais journalisée (`SecretBox` masque sa représentation).
  - Une **DEK aléatoire de 32 octets par secret**, chiffrée par la KEK ; le secret est chiffré par la DEK. AES-256-GCM pour les deux, **nonce aléatoire de 12 octets** à chaque chiffrement (deux nonces distincts par enveloppe).
  - Données associées (AAD) = `zeroloot:v1` + usage + identifiant (ex. `notification_channel.webhook` + id du canal) : une enveloppe recopiée sur un autre canal ou pour un autre usage ne se déchiffre pas. Les identifiants de canal ne sont jamais réutilisés (`AUTOINCREMENT`).
  - Format texte versionné : `v1.<nonce KEK>.<DEK chiffrée>.<nonce données>.<données chiffrées>` (base64url sans remplissage, décodage strict).
  - Erreurs sans fuite : `CryptoUnavailable` (clé absente ou invalide), `DecryptionError` sans chaînage ni clair.
  - **Sans clé valide** : `encryption_available=false` dans `/system/info` et `/notifications/settings` ; création d'un canal, changement d'URL, « Tester » et « Envoyer les offres en cours » → **503** avec un message clair, que l'UI affiche. La découverte, l'affichage des offres et la mise en file des notifications continuent ; les envois restent en attente (« Clé maîtresse indisponible », nouvel essai toutes les 5 min, sans compter de tentative).
  - Rotation de la KEK **non prévue** pour l'instant : changer de clé rend les webhooks illisibles, il faut les ressaisir.
- **Notifications Discord** :
  - Canaux (`notification_channels`, migration `0003` avec downgrade) : nom, webhook chiffré + indice masqué (`…/api/webhooks/1234…/••••`), activé, préférences par événement (nouvelles offres, J-3, J-1, H-6, résumé hebdomadaire), filtres plateforme et type. URL validée strictement (`https://discord.com|discordapp.com/api/webhooks/<id de 17 à 20 chiffres>/<jeton>`). L'API ne renvoie **jamais** l'URL.
  - **Outbox persistante** (`notifications`) : type (`new_offer`, `reminder_3d|1d|6h`, `weekly_summary`, `current_offers`, `test`), offre, **clé de déduplication UNIQUE par canal**, contenu figé (instantané de l'offre), statut `pending|sending|sent|failed` (`sending` exposé comme `pending`), tentatives, prochain essai, erreur tirée d'une **liste fermée** de messages (jamais de texte externe ni d'URL). Historique purgé après 90 jours, sauf les clés qui dédupliquent encore une offre existante.
  - **Worker en processus** (`zeroloot/notifier.py`) dans la boucle asyncio, toutes les `ZEROLOOT_NOTIFY_INTERVAL_SECONDS` (60 s par défaut, `0` = boucle désactivée) ; envoi aussi juste après chaque scan et après « Tester » ou « Envoyer les offres en cours ». Un seul consommateur (verrou + réservation `sending`, récupérée au démarrage). Même limite que D007 : un seul processus uvicorn.
  - Client (`zeroloot/discord.py`) : `urllib` (bibliothèque standard) dans un thread, délai de 10 s, redirections refusées, `allowed_mentions` vide. **429** : `retry_after` du corps JSON ou `Retry-After`, canal mis en pause ; `X-RateLimit-Remaining=0` + `X-RateLimit-Reset-After` respectés entre deux messages. Nouvel essai après **max(backoff exponentiel de 30 s à 1 h, retry_after)**, **5 tentatives** au plus, puis `failed`. 400/401/403/404 = échec définitif (webhook supprimé ou refusé).
  - Embeds en français : titre, plateforme, type, date de fin (fuseau `TZ`) + horodatage relatif Discord, lien officiel, image. **Regroupement ≤ 10 embeds** (et ≤ 6000 caractères) par message ; un message accepté n'est jamais renvoyé (progression mémorisée message par message).
- **Règles** :
  - **Anti-inondation** : une `new_offer` n'est créée que pour une offre dont `first_seen_at` est **postérieur à la création du canal**. Les offres déjà en cours ne partent que sur action explicite (« Envoyer les offres en cours » = **un seul** message récapitulatif).
  - Une offre détectée reste notifiable quel que soit l'état du connecteur : seuls comptent sa période et sa présence au dernier scan réussi de sa plateforme.
  - **Rappels** calculés toutes les 15 min pour les offres actives avec `ends_at` : fenêtres J-3 (24 à 72 h), J-1 (6 à 24 h), H-6 (0 à 6 h), une seule fois chacune par date de fin ; annulés si l'offre a disparu ou si sa date de fin a changé.
  - **Résumé hebdomadaire** au jour et à l'heure réglés (`PUT /notifications/settings`, lundi 9 h par défaut), dans le fuseau `TZ` (défaut `Europe/Paris`, repli sur UTC si la base des fuseaux est absente), **dédupliqué par semaine ISO**, envoyé même vide.
  - « Tester » et « Envoyer les offres en cours » partent même si le canal est désactivé ; le reste exige un canal activé.
- Raisons : aucune dépendance nouvelle, aucun service externe (ni Redis ni file de messages), reprise après redémarrage, pas de doublon côté ZeroLoot, secrets jamais exposés, respect des limites de Discord.
- Limites : **rien n'a été validé contre un vrai Discord** (tests et smoke test sur faux serveur local) ; un message peut être dupliqué si Discord l'accepte mais que la réponse se perd (aucune idempotence côté webhook).

## D009 — 2026-12-14 — Comptes de plateforme et possession Steam par l'API Web officielle (phase 5 partielle)
- **Comptes** (`platform_accounts`, migration `0004` avec downgrade, `AUTOINCREMENT`) : plateforme (`steam` seulement), libellé, identifiant public (SteamID64), secret chiffré, activé, dernier contrôle, état `ok|error|unknown`, message court tiré d'une **liste fermée**.
  - Secret (clé Web API Steam) chiffré par `SecretBox` de D008, usage `platform_account`, identifiant = id du compte (AAD). Jamais renvoyé par l'API : seul un indice masqué (`key_hint` = `••••` + 4 derniers caractères) l'est ; le SteamID est aussi masqué dans les réponses.
  - Sans clé maîtresse valide : création d'un compte ou changement de clé → **503** avec un message clair (`ZEROLOOT_MASTER_KEY_FILE`). Découverte et affichage inchangés.
  - Saisie : SteamID64 (`7656119` + 10 chiffres) ou `https://steamcommunity.com/profiles/<steamid64>`. **Pas de résolution de vanity URL** (`/id/<nom>` refusée, 422). Clé : 32 caractères hexadécimaux. Un libellé qui ressemble à une clé ou à un SteamID est refusé (il serait affiché en clair).
- **Client** (`zeroloot/steam_api.py`, `urllib` de la bibliothèque standard) : `GET https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/` avec `key`, `steamid`, `include_appinfo=0`, `include_played_free_games=1` uniquement.
  - **Pas d'`appids_filter`** : une réponse filtrée vide serait indiscernable d'une bibliothèque privée ; on lit la bibliothèque complète (≤ 8 Mo, lecture par blocs, durée totale ≤ 3 × délai de 10 s).
  - Redirections refusées ; réponse acceptée seulement depuis `https://api.steampowered.com`. 401/403 → clé refusée (état `error`, message générique) ; 429 → `error` ; réponse vide ou sans `games` → bibliothèque privée ou vide. Aucune clé, aucun SteamID, aucune réponse brute dans les journaux, erreurs ou réponses de l'API (l'exception, qui peut contenir l'URL, n'est jamais propagée).
- **Règles de possession** (table `ownership`, UNIQUE `(account_id, offer_id)`, statuts effacés à la suppression du compte — explicitement et par `ON DELETE CASCADE`) :
  - `owned` si l'appid de l'offre figure dans la bibliothèque ;
  - `not_owned` **seulement** si la bibliothèque est lisible, l'appid absent **et** l'offre est un jeu (`kind == game`) ;
  - `unknown` sinon : bibliothèque privée ou vide, **DLC (toujours inconnus : GetOwnedGames ne liste pas les DLC)**, identifiant non numérique. Jamais `not_owned` par défaut.
  - Un compte en erreur garde ses statuts précédents. Changer de SteamID efface les statuts du compte.
- **Vérification** : après chaque scan, **avant** les notifications (un échec n'empêche ni la découverte ni les annonces), et à la demande (`POST /api/v1/accounts/{id}/check` → 202, 409 si le compte est désactivé). Offres Steam actives ou à venir uniquement. Un seul passage à la fois (verrou en processus).
- **Notifications** : réglage `notify_skip_owned` (activé par défaut, `GET|PUT /api/v1/accounts/settings`) : une offre possédée par **tous** les comptes activés de sa plateforme n'est ni annoncée ni rappelée. Le filtre est réévalué à chaque scan : si le réglage est désactivé (ou qu'un compte ne possède plus l'offre), une offre écartée et jamais mise en file est annoncée au scan suivant, une seule fois. La détection et l'affichage ne changent pas.
- **API des offres** : champ `account_ownership` (liste `{account_id, account_label, status, checked_at}` par compte activé, vide sans compte), **distinct** de `offers.ownership` (`permanent|subscription`, type de licence).
- **Hors périmètre** (à venir) : connexion interactive, sessions et cookies de store, MFA, récupération (claim), Epic et GOG (aucune API officielle de possession), Playwright.
- Raisons : seule source officielle et documentée de possession Steam, aucune dépendance nouvelle, aucun secret exposé, règle produit « une offre détectée est toujours affichée » préservée, prudence (inconnu plutôt que faux négatif).
- Limites : **rien n'a été validé contre la vraie API Steam** (tests et smoke test contre un faux serveur local) ; une clé Web API personnelle est requise ; pas de rotation de la clé maîtresse.

## D010 — 2026-12-14 — Connecteur itch.io (découverte publique, flux RSS officiel)
- Source : `https://itch.io/games/on-sale.xml`, flux RSS documenté par itch.io (vérifié le 14/12/2026).
- Une offre est retenue si `discountpercent` vaut 100 sur un jeu payant (`price` nul, `fullPrice` non nul). Les jeux gratuits en permanence et les remises partielles sont exclus. La date de fin vient de `saleends`.
- Liens acceptés uniquement en `https://itch.io` ou `https://*.itch.io`. L'identifiant externe est `auteur.itch.io/jeu`.
- Limite connue : le flux ne liste qu'une partie des soldes (environ 36 entrées, dont 18 à 100 % le 14/12/2026). La découverte itch.io est donc partielle.
- Parsing XML en bibliothèque standard (`xml.etree`) : réponse plafonnée par `base.read`. Expat récent protège contre l'expansion d'entités.

## D011 — 2026-12-22 — Marquage manuel des offres (« Je l'ai déjà » / « Ignorer »)
- Contexte : sans clé Web API, Steam ne permet plus de lire une bibliothèque de façon anonyme (vérifié le 22/12/2026 : `/profiles/<id>/games?xml=1` et la page HTML redirigent vers la connexion, `dynamicstore/userdata` renvoie une liste vide sans cookie de session). Epic, GOG et itch.io n'ont aucune API de possession.
- Décision : l'utilisateur marque une offre `owned` (déjà possédée) ou `ignored`, sur toutes les plateformes, sans compte ni identifiant. Table `offer_marks` (migration `0005`, clé = `offer_id`, `ON DELETE CASCADE`, contrainte CHECK), jamais touchée par les scans.
- Une offre marquée n'est plus annoncée ni rappelée, quel que soit le réglage `notify_skip_owned`. L'envoi manuel « offres en cours » reste inchangé.
- API : champ `mark` (`owned`|`ignored`|`null`) dans `GET /api/v1/offers` ; `PUT /api/v1/offers/{id}/mark` avec `{"mark": …}` (`null` retire), 404 si l'offre est inconnue, corps JSON obligatoire (415 sinon).
- Écarté : l'import du cookie de session Steam (`steamLoginSecure`). Il équivaut à un compte connecté et tombe dans le périmètre « sessions » de la phase 5, à valider explicitement.

