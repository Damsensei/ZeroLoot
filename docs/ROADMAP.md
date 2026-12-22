# Roadmap (ajustée après l'étude du 13/12/2026)

| Phase | Contenu | État |
|---|---|---|
| 0 — Initialisation | Dépôt, Loom, instructions, mémoire, VS Code | ✅ |
| 1 — Étude et socle | 6 rapports dans docs/research, proposition d'architecture | ✅ validé (D004) |
| 2 — Socle applicatif | FastAPI, SQLite + Alembic, auth UI, squelette React (Dashboard, Offers, Settings, System), Dockerfile non-root et healthcheck (contrat D005), CI, tests initiaux | ✅ intégrée |
| 3 — Découverte MVP | Connecteurs **Epic, Steam, GOG** (public), catalogue, déduplication, historique, filtres, liens officiels, planification toutes les 6 h | ✅ intégrée hors ligne (D007) ; ⏳ validation contre les vrais stores |
| 4 — Notifications | Webhooks Discord chiffrés (enveloppe AES-256-GCM), outbox persistante, anti-inondation, rappels J-3/J-1/H-6, résumé hebdomadaire, déduplication | ✅ intégrée hors ligne (D008) ; ⏳ validation contre un vrai Discord |
| 5 — Comptes | UI comptes, chiffrement des credentials (réutilise D008), sessions, MFA interactif, vérification de possession (Steam officielle d'abord) | 🟡 partielle (D009) : comptes Steam + possession par l'API Web officielle ✅ intégrés hors ligne ; ⏳ validation contre la vraie API Steam, sessions/cookies, MFA interactif, Epic/GOG |
| 6 — Récupération | ClaimGuard, simulation, opt-in par plateforme, vérification de licence, repli manuel | ⏳ |
| 7 — Extension | itch.io, Prime/Luna, Ubisoft, Humble/IndieGala (notification), PS Plus/Xbox (notification), DLC, calendrier, bibliothèque | 🔄 itch.io fait (D010) ; marquage manuel des offres (D011) |
| 8 — Industrialisation | Sécurité, performance (k6, Lighthouse), multi-arch, Ansible/Semaphore, sauvegarde et restauration | ⏳ |
| 9 — Stabilisation | Revues croisées, recette par persona, version stable | ⏳ |

Le MVP utile tient dans les phases 2 à 4 : découvrir, afficher et notifier, sans aucun compte.
