# ZeroLoot — frontend

Interface web de ZeroLoot : React 19 + TypeScript + Vite, routage `react-router`, aucun framework UI (CSS maison avec variables, thèmes clair et sombre).
En production, le backend FastAPI sert le contenu de `dist/` à la racine `/`, avec repli SPA vers `index.html`.

## Prérequis

- Node 22 (voir `.nvmrc`, minimum 22.22) et npm.

## Commandes

```bash
npm ci              # installation reproductible (package-lock.json)
npm run dev         # serveur de développement Vite (http://localhost:5173)
npm run lint        # ESLint, aucun avertissement toléré
npm run typecheck   # tsc -b
npm run test        # vitest (jsdom, fetch simulé, aucun backend requis)
npm run build       # tsc -b && vite build -> dist/
```

## Proxy de développement

`npm run dev` redirige `/api` et `/health` vers le backend sur `http://127.0.0.1:8000`.
Lancer le backend en parallèle (voir `src/backend/`). Toutes les URL du client sont relatives.

## Contrat d'API utilisé

Appels `fetch` avec `credentials: 'same-origin'`, corps JSON (`Content-Type: application/json`).

| Méthode | Chemin | Réponse |
|---|---|---|
| GET | `/api/v1/auth/status` | `{setup_required, authenticated, username}` |
| POST | `/api/v1/auth/setup` `{username, password}` | 200 `{username}` + cookie ; 409 déjà configuré ; 422 mot de passe < 12 caractères |
| POST | `/api/v1/auth/login` `{username, password}` | 200 `{username}` ; 401 échec |
| POST | `/api/v1/auth/logout` | 204 |
| GET | `/api/v1/system/info` (authentifié) | infos système ; 401 si non connecté |

Le cookie de session est `HttpOnly` : le JavaScript ne le lit jamais. Toute réponse 401 d'un appel authentifié renvoie à l'écran de connexion.
Les erreurs sont levées sous forme d'`ApiError` (`status`, `message`, message tiré du champ `detail` de FastAPI quand il existe ; `status` 0 si le serveur est injoignable).

## Organisation

```
src/
  api/       client typé (ApiError, request, api.*) et types du contrat
  auth/      AuthProvider, AuthGate (premier lancement / connexion / application), formulaires
  theme/     préférence clair / sombre / système, stockée dans localStorage (clé zeroloot.theme), attribut data-theme sur <html>
  layout/    en-tête, navigation, déconnexion
  pages/     Tableau de bord, Offres, Paramètres, Système
  test/      configuration vitest et utilitaires (mock de fetch)
```
