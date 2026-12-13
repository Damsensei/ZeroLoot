# Revue SecOps

13 décembre 2026. [Périmètre et révisions](EXISTING_PROJECTS.md). Lecture statique de sept dépôts GitHub. ASFclaim non vérifié. Aucun code tiers exécuté, aucun compte ni transaction. Sans clone, Trivy, lockfiles, inspection d’images ou test dynamique, les versions résolues, vulnérabilités transitives et conditions de déploiement restent non vérifiées. Les risques ci-dessous ne démontrent aucun débit réel.

## Paiement et attribution

| Parcours | Contrôle établi | Limite pour ZeroLoot |
|---|---|---|
| Claim Game Auto Epic | `src/providers/epic.js:235-240` période et prix soldé nul | Clic de commande 407-418 sans relecture du total taxes et frais inclus. Bloquer aussi les reprises de session qui peuvent atteindre la commande. |
| Claim Game Auto Steam | `src/providers/steam.js:254-278` remise, ajout de licence 337-400 | Prix absent conservé 266-267, branche package directe 120. Garder l’offre visible, interdire l’action ambiguë. |
| Claim Game Auto GOG et Prime | `src/providers/gog.js:204-208` URL dédiée, `prime.js:88-156` clé ou confirmation visuelle | Vérification du total, de l’abonnement et de la bibliothèque NV. Une clé est un secret et ne prouve pas l’activation. |
| vogler | `epic-games.js:141,259-278` libellé et mode simulation, `gog.js:114`, `prime-gaming.js:164-192` | Simulation facultative. Pas de preuve monétaire finale dans les chemins examinés. |
| claabs | `src/puppet/free-games.ts:257-298` possession et prix, `src/index.ts:66-69` envoi du lien | Plusieurs offres possibles dans `src/purchase.ts:13-18`. Validation humaine. Ne pas automatiser ce panier. |
| MercuryBot, AutomatiK, crawler | `stores/epic.py:28-31`, `automatik/services/epic.py:34-36`, `pkg/runner/offer_crawler.py` | Détection ou lien. Le contrôle transactionnel ne s’applique pas au flux lu. |
| DoSpamu et ASFclaim | `run.js:84` délègue à des scripts externes, sources GitLab inaccessibles | Prix final et protections NV. Aucun feu vert par héritage. |

**Condition de passage.** Juste avant toute action, exiger une offre active, le bon compte, le produit et l’édition exacts, la non-possession confirmée, aucun ajout au panier, aucun abonnement ou renouvellement et un total final explicite de zéro, taxes et frais compris. Refuser toute valeur absente, périmée ou contradictoire. En cas de doute, garder la fiche et sa notification, proposer le lien officiel et arrêter. Après action, distinguer déclaration et confirmation en bibliothèque. Après une réponse incertaine, vérifier avant toute répétition.

## Secrets, sessions et accès

- **Priorité haute, Claim Game Auto.** Accès web permis si les deux réglages sont vides (`src/config.js:81-82`, `src/web/server.js:90-112`). L’exposition dépend du réseau. Les codes sont conservés comme clés et valeurs JSON (`src/state.js:47,89`). Les profils persistent par boutique (`src/browser.js:124-140`). Les liens d’activation peuvent contenir le code (`src/runner.js:285-287`). Exclure URL complètes, captures et clés des journaux et messages.
- **vogler.** `src/config.js:4,27-46` accepte mots de passe et secrets OTP en variables ou fichier en clair. Les stocker ensemble réduit l’indépendance des facteurs. `epic-games.js:48,102-104,273-278` associe stealth et intervention humaine. Ne pas reprendre les techniques de dissimulation. Suspendre sur défi et respecter les limites de la plateforme.
- **claabs.** `src/common/device-auths.ts:29-56` écrit des autorisations JSON lisibles. `src/index.ts:68` journalise le lien de checkout. Traiter ces données comme sensibles. La présence d’un jeton exploitable dans ce lien est non vérifiée.
- **DoSpamu.** `run.js:84,126-128` transmet l’environnement et prévoit des captures en notification d’erreur. Une capture peut révéler identité et codes. Désactiver l’envoi par défaut.
- **Autres collecteurs.** Vérifier les droits des bots Discord, limiter les données transmises au repli LLM d’AutomatiK (`automatik/bot.py:143-146`) et isoler Redis pour le crawler. Aucun constat de fuite établi. Secrets ASFclaim NV.

Pour ZeroLoot, imposer authentification de l’administration et des sessions interactives, TLS, expiration et cloisonnement par compte. Chiffrer identifiants, cookies, clés d’activation et jetons au repos avec AES-256-GCM et nonce unique par clé et écriture. Conserver la clé maîtresse hors base. Inclure sauvegardes et profils navigateur dans la politique de protection.

## Dépendances et Docker

- `moonstar-x/free-games-crawler/requirements.txt:14` fixe requests 2.32.3, affecté par [CVE-2024-47081](https://github.com/advisories/GHSA-9hjg-9r4m-mvj7), divulgation possible d’identifiants .netrc dans certaines conditions. Correctif en 2.32.4 pour cet avis. Présence de .netrc et exposition effective NV. Revalider la version choisie avant tout réemploi.
- Autres projets, CVE non vérifiées. Les plages de versions et messages de commit ne permettent pas de conclure. Pour DoSpamu, le tag enhanced de `Dockerfile:3` ne fixe pas le contenu. Exiger une provenance vérifiable, un digest et un inventaire des composants.
- Voir [matrice Docker](COMPARISON_MATRIX.md). L’absence de USER explicite ne prouve pas l’UID exécuté. Tester le démarrage sans privilèges, isoler le navigateur, limiter volumes et accès réseau, vérifier la fraîcheur de la dernière collecte. La sonde de DoSpamu (`Dockerfile:14-15`) teste noVNC, indépendamment du succès des scripts.

## Tests à exiger sur fixtures synthétiques

1. Session absente, MFA, CAPTCHA ou erreur de connexion. L’offre publique reste affichée et notifiable, aucune commande.
2. Total manquant, taxe positive, produit différent, possession inconnue, promotion expirée, abonnement ou panier modifié. Zéro appel de récupération.
3. Deux comptes sur la même plateforme. Aucune lecture croisée de cookies, statuts ou secrets.
4. Retour ambigu puis redémarrage. Aucune répétition avant rapprochement avec la bibliothèque. Vérifier aussi la rédaction des logs et des notifications.

Ces cas sont proposés, non exécutés.

