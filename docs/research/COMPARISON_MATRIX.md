# Comparaison pour ZeroLoot

Relevé statique du 13 décembre 2026. [Fiches et références précises](EXISTING_PROJECTS.md), [licences](LICENSE_REVIEW.md), [risques](SECURITY_REVIEW.md). NV = non vérifié. D = découverte, R = récupération tentée, sans validation en production. Les dates sont celles des commits. Les chiffres entre parenthèses comptent issues et PR ouvertes.

| Projet | Licence, activité | Socle et extension | D | R et contrôle du zéro |
|---|---|---|---|---|
| Claim Game Auto | NV, 03/09/26 (0/0) | JS 1.2.1, Playwright, registre optionnel | Epic API, Steam API/HTML, GOG et Prime/Luna DOM | Quatre boutiques et clés, Epic zéro catalogue, Steam prix parfois inconnu, total NV |
| vogler | AGPL-3.0-only, 15/05/25 (116/30) | JS 1.4.0, Firefox, scripts séparés | Epic, GOG, Prime DOM | Clics et URL GOG, libellés, total NV |
| claabs | MIT, 06/12/26 (27/0) | TS 6.0.0, Playwright, spécifique Epic | Epic GraphQL authentifié | Zéro catalogue et possession, lien manuel |
| MercuryBot | GPLv3, 10/12/26 (0/0) | Python 3.12, Store dynamique | Epic API, Steam/DLC et PS+ HTML, modules GOG/Luna/mobile | Lien Epic, commande NV |
| DoSpamu | AGPL-3.0-only déclarée, 26/04/26 (0/0) | JS 1.4.0, image héritée | Scripts Epic/GOG/Prime lancés, méthode NV | Déléguée, total NV |
| ASFclaim | MIT affichée, dates et compteurs NV | ASF annoncé | Steam annoncé | Automatique annoncée, zéro NV |
| AutomatiK | MIT, 21/11/26 (0/7) | Python 0.1.0 applicatif, services | Epic JSON, Steam HTML | Zéro Epic calculé, aucune commande observée |
| crawler | MIT, 28/12/24 (5/0) | Python 3.12, fabrique HTTP | Epic API, Steam HTML | Publication Redis, aucune commande observée |

| Projet | Sessions, secrets, MFA/CAPTCHA | Multi-comptes boutique | Web et notifications | Tests | Docker, architectures CI | Risque notable |
|---|---|---|---|---|---|---|
| Claim Game Auto | Profils, clés JSON, intervention VNC | NV, profil par enseigne | Node et Discord | NV | Playwright, arch. NV | Auth web facultative |
| vogler | Profil, env, OTP, CAPTCHA humain, stealth | Répertoires séparés | VNC, Apprise | test/ | Jammy, x86-64 et ARM64 | Commande DOM fragile |
| claabs | Cookies, auth appareil JSON, défis NV | Oui | Serveur de connexion, Discord | Test des notificateurs, suite NV | Node 26, x86-64 et ARM64 | Autorisations persistées en clair |
| MercuryBot | Compte boutique hors flux observé, secrets bot NV | NV | UI NV, Discord/X/Bluesky | NV | Python slim, arch. NV | Confusion abonnement PS+ |
| DoSpamu | Env hérité, cookies et défis NV | NV | noVNC, Discord | NV | enhanced, sonde noVNC, arch. NV | Captures et image mutable |
| ASFclaim | NV | NV | Discord annoncé, UI NV | NV | NV | Comportement délégué NV |
| AutomatiK | Compte boutique hors flux observé, secrets bot NV | Serveurs Discord distincts, comptes NV | UI NV, Discord | NV | Python slim, x86-64 et ARM64 | Sortie LLM facultative |
| crawler | Compte boutique hors flux observé, Redis NV | NV | UI et Discord NV, Redis | test/, pytest | Alpine, x86-64 et ARM64 | CVE-2024-47081 |

Aucun des sept Dockerfile GitHub examinés ne déclare USER. UID effectif NV. Seul DoSpamu déclare HEALTHCHECK dans son Dockerfile. Les cibles proviennent de `.github/workflows/` puis respectivement `docker.yml:67`, `docker-build.yml:70`, `docker-publish.yml:18-44` et `callable-build.yml:76`. Disponibilité réelle des images NV. Aucun test exécuté.

## Cinq stratégies

| Stratégie | Bénéfice | Coût et décision |
|---|---|---|
| Utiliser tel quel | Claim Game Auto fournit déjà web et VNC | Garantie de zéro et séparation des comptes insuffisamment démontrées. Écarter pour les acquisitions. |
| Contribuer | Corriger les parseurs mutualise la maintenance | Utile pour des correctifs isolés. La politique de sécurité et le calendrier restent externes. |
| Forker | Interface existante chez Claim Game Auto, multi-comptes chez claabs | Droits NV pour le premier, spécialisation Epic du second. Refonte nécessaire du stockage et de la découverte. Déconseillé. |
| Réutiliser des composants | Parseurs MIT et modèles d’adaptateurs testables séparément | Sélectionner après contrôle des droits et dépendances. Écarter les profils et secrets existants. |
| Nouvelle application | Maîtrise des règles de paiement, de visibilité et de cloisonnement | Plus de travail initial. Option recommandée avec réemploi MIT ciblé. |

**Socle proposé à validation humaine.** Commencer par découverte publique Epic et Steam, stockage des offres, UI et file de notifications Discord indépendante des comptes. Distinguer DLC, abonnements, essais et licences permanentes. Garder les liens officiels manuels. Ajouter ensuite des connecteurs de récupération isolés par compte uniquement si toutes les preuves de gratuité sont disponibles. Xbox et Ubisoft restent à étudier. Aucun choix de framework arrêté.

