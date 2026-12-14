# ZeroLoot

Application self-hosted, dans l'esprit des *Arr, pour ne manquer aucun jeu ou DLC temporairement gratuit sur les plateformes officielles : découverte, catalogue, notifications Discord et, lorsque c'est possible et autorisé, récupération automatique **sans jamais effectuer de transaction payante**.

> Statut : découverte (Epic, Steam, GOG), notifications Discord et possession Steam intégrées et testées hors ligne ; aucune validation encore contre les vrais services. Voir [docs/ROADMAP.md](docs/ROADMAP.md).

## Comptes Steam (vérification de possession)

ZeroLoot peut indiquer si une offre Steam est déjà dans votre bibliothèque (badge Possédé / Non possédé / Inconnu) et ne pas annoncer une offre que vous possédez déjà. Il utilise uniquement l'API Web officielle de Steam (`IPlayerService/GetOwnedGames`) : aucune connexion à votre compte, aucun mot de passe.

1. Définir `ZEROLOOT_MASTER_KEY_FILE` (fichier contenant 32 octets aléatoires en base64, hors de la base) : sans lui, aucun compte ne peut être enregistré.
2. Obtenir une clé Web API sur <https://steamcommunity.com/dev/apikey>. **Gardez-la secrète** : elle est chiffrée au repos et n'est jamais réaffichée.
3. Dans **Paramètres → Comptes**, saisir un libellé, votre SteamID64 (17 chiffres) ou l'URL `https://steamcommunity.com/profiles/<SteamID64>` (les URL personnalisées `/id/…` ne sont pas prises en charge) et la clé.

Limites : une bibliothèque privée donne « Inconnu » ; la possession des DLC n'est pas fournie par cette API (toujours « Inconnu »). La détection et l'affichage des offres ne dépendent jamais d'un compte.

- Contributeurs et agents IA : [AGENTS.md](AGENTS.md)
- État et reprise : [docs/CURRENT_STATE.md](docs/CURRENT_STATE.md), [docs/HANDOVER.md](docs/HANDOVER.md)
- Architecture proposée : [docs/architecture/ARCHITECTURE_DECISION.md](docs/architecture/ARCHITECTURE_DECISION.md)
