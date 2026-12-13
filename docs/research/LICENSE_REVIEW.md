# Licences et réemploi

État documentaire du 13 décembre 2026, [révisions et dépôts](EXISTING_PROJECTS.md). Analyse technique préliminaire. Avant diffusion, vérifier le texte à la révision retenue, les en-têtes par fichier, la provenance, les dépendances, les images et les ressources visuelles. Les conditions des boutiques restent indépendantes des licences du code.

| Projet | Preuve et portée | Usage envisagé |
|---|---|---|
| Claim Game Auto | Aucun LICENSE visible à la racine ni licence identifiée dans package.json | Ne pas intégrer, modifier pour redistribution ou distribuer un fork sans autorisation. Réimplémenter indépendamment les idées du registre. |
| vogler | package.json:11 AGPL-3.0-only, LICENSE signalé AGPLv3 | Fork sous AGPLv3 possible avec obligations ci-dessous. Éviter la copie dans un cœur permissif. |
| claabs | package.json:76 et LICENSE indiquent MIT | Étudier filtres GraphQL et notificateurs. Préserver les mentions. |
| MercuryBot | LICENSE identifié GPL-3.0 par GitHub, option « ou ultérieure » NV | Fork libre sous conditions GPL. Reprendre le principe de modules dynamiques indépendamment si cœur permissif. |
| DoSpamu | package.json:11 AGPL-3.0-only, Dockerfile:3 image tierce | Vérifier les droits sur la surcouche et les sources correspondantes de l’image séparément. |
| ASFclaim | [GitLab](https://gitlab.com/docker_repos/asfclaim) indique MIT, texte NV | Suspendre le réemploi jusqu’à lecture. Vérifier ASF et les composants embarqués séparément. |
| AutomatiK | LICENSE identifié MIT par GitHub | Parseurs de services candidats, sous réserve de notices. |
| crawler | LICENSE identifié MIT par GitHub | Fabrique et modèle de collecte candidats, actualiser les dépendances. |

## Conséquences pour une application libre

- [MIT](https://opensource.org/license/MIT) autorise adaptation, fork et redistribution, y compris au sein d’une application copyleft. Conserver copyright et texte de permission dans les copies ou parties substantielles. Archiver la licence complète avec la révision.
- [GPLv3](https://opensource.org/license/gpl-3.0), notamment §§ 4 à 6. Pour diffuser une œuvre dérivée couverte, conserver les avis, signaler et dater les modifications, fournir la licence et, pour les binaires ou images, rendre le code source correspondant disponible selon une modalité autorisée. L’ensemble dérivé doit respecter la GPL. Le simple usage privé ou l’accès réseau seul ne déclenche généralement pas la remise du source.
- [AGPLv3](https://opensource.org/license/agpl-3.0), § 13. En plus des obligations de diffusion, une version modifiée permettant l’interaction réseau doit offrir visiblement aux utilisateurs distants l’accès gratuit à son source correspondant. Cela peut concerner une instance auto-hébergée. Les clauses de combinaison GPLv3/AGPLv3 permettent certaines combinaisons avec obligation réseau sur la combinaison. Elles ne permettent pas de tout relicencier sous MIT.
- Une agrégation d’œuvres indépendantes peut conserver plusieurs licences. Séparer des processus ou conteneurs ne tranche pas à lui seul la qualification d’œuvre dérivée. Documenter les interfaces et faire valider les cas ambigus avant publication.

**Décision proposée.** Garder le choix de licence de ZeroLoot ouvert. Enregistrer pour chaque extrait retenu dépôt, SHA, fichier, auteurs, licence et modifications. Aucun code tiers importé dans ces livrables.

