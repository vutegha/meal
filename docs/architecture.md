# Architecture de We MEAL

Ce document décrit l'architecture cible de l'application et l'état actuel de sa mise en œuvre. Le cahier des charges complet est dans [prompt-lancement.md](prompt-lancement.md) ; le modèle de données dans [data-model.md](data-model.md) ; le découpage en tickets dans [roadmap.md](roadmap.md) ; les décisions dans [adr/](adr/).

## Vue d'ensemble

```
          Navigateur / PWA terrain (React + TS)
                       │  HTTPS (Caddy)
                       ▼
     ┌──────────── API FastAPI (async) ────────────┐
     │ auth · organisations · projets · cadre      │
     │ logique · budget · indicateurs · TdR ·      │
     │ exécutions · rapports · redevabilité        │
     └──────┬───────────────┬───────────────┬──────┘
            │               │               │
     PostgreSQL 16     Redis (file ARQ)   Stockage S3 (MinIO)
     + pgvector             │               photos, pièces, exports
                            ▼
                  Worker ARQ : extraction de documents,
                  indexation, appels IA (Claude),
                  génération DOCX/PDF
```

- **API** (`backend/app`) : FastAPI async, SQLAlchemy 2 async sur asyncpg, validation Pydantic v2. Préfixe `/api/v1`.
- **Worker** (`backend/app/workers`) : ARQ sur Redis. Tout travail long (IA, OCR, exports) passe par une tâche ; l'API renvoie immédiatement un identifiant de tâche et l'interface suit l'avancement.
- **Frontend** (`frontend/`) : React 19, Vite, TanStack Router et Query, Tailwind CSS, i18next (français par défaut).
- **Reverse proxy** : Caddy sert le frontend compilé et relaie `/api` vers l'API, HTTPS automatique en production.

## Organisation du backend

| Dossier | Rôle |
|---|---|
| `core/` | configuration (`pydantic-settings`), base de données, sécurité (mots de passe, JWT) |
| `models/` | modèles SQLAlchemy |
| `schemas/` | schémas Pydantic des entrées/sorties API (et, plus tard, des sorties IA) |
| `api/` | routes par module, dépendances d'authentification et de tenancy |
| `services/` | logique métier indépendante de HTTP (dont le journal d'audit) |
| `llm/` | client IA, prompts versionnés, sélection du modèle (étape 3) |
| `documents/` | extraction, découpage, indexation, génération DOCX/PDF (étapes 3 et 4) |
| `workers/` | configuration et tâches ARQ |

## Client API et composants du frontend
- Le schéma OpenAPI de l'API est écrit dans `frontend/openapi.json` (`uv run python -m app.scripts.openapi ../frontend/openapi.json`), puis les types TypeScript sont générés dans `src/lib/schema.gen.ts` (`npm run api:generate`). La CI échoue si l'un des deux n'est pas à jour.
- `src/lib/client.ts` expose le client typé (`openapi-fetch`) : chemins, paramètres et corps vérifiés par TypeScript, jeton et rafraîchissement gérés. Les nouveaux modules l'utilisent (formulaires de collecte : `src/lib/formsApi.ts`) ; les anciens appels passent encore par `request()`, et `src/lib/contract.ts` vérifie à la compilation que leurs types restent conformes au schéma généré.
- Les primitives d'interface suivent les conventions shadcn/ui (`components.json`, `cn`, variantes `cva`) dans `src/components/ui/` ; `src/components/ui.tsx` assemble les champs de formulaire de l'application à partir d'elles.

## Multi-tenant

Toutes les ressources métier appartiennent à une organisation et sont exposées sous `/api/v1/orgs/{org_id}/…`. La dépendance `require_membership` (dans `api/deps.py`) vérifie que l'utilisateur authentifié est membre de l'organisation et, si demandé, qu'il a l'un des rôles autorisés. Une requête sur une organisation dont l'utilisateur n'est pas membre renvoie **404** (on ne révèle pas son existence). En défense en profondeur, la Row Level Security PostgreSQL filtre chaque table métier sur l'organisation de la requête : voir [ADR 0002](adr/0002-tenancy.md).

## Authentification

- Mots de passe hachés en Argon2.
- Jeton d'accès JWT court (15 min par défaut) et jeton de rafraîchissement (7 jours), signés HS256 avec `SECRET_KEY`.
- L'inscription crée l'utilisateur **et** sa première organisation, dont il devient administrateur.
- SSO OIDC (Keycloak) prévu en option plus tard.

## Rôles

`admin`, `project_manager`, `meal_officer`, `field_agent`, `finance`, `viewer`. Tous les membres lisent les projets. Ensuite :

| Action | Rôles |
|---|---|
| Gérer l'organisation et ses membres | admin |
| Créer, modifier, supprimer un projet | admin, project_manager |
| Modifier le cadre logique et les indicateurs | admin, project_manager, meal_officer |
| Modifier le budget et saisir les dépenses | admin, project_manager, finance |
| Saisir des valeurs d'indicateurs | admin, project_manager, meal_officer, field_agent |
| Importer des documents, lancer l'IA, rédiger et soumettre des TdR | admin, project_manager, meal_officer |
| Approuver, renvoyer, rouvrir ou supprimer des TdR | admin, project_manager |
| Saisir une exécution, déposer des preuves | admin, project_manager, meal_officer, field_agent |
| Saisir les dépenses réelles d'une exécution | les mêmes, plus finance |
| Supprimer une exécution | admin, project_manager |

## IA

- L'IA propose, un humain valide : l'extraction produit une **proposition** stockée (`ai_proposals`) qu'un planificateur relit, corrige et applique en partie ou rejette. Rien n'est écrit dans le cadre logique sans validation.
- Chaque élément proposé cite un extrait du document. Le serveur vérifie que l'extrait figure bien dans le texte (normalisation des espaces, guillemets et casse) et marque les citations introuvables « à vérifier ».
- Sorties structurées (schémas Pydantic dans `schemas/ai.py`), prompts versionnés dans `llm/prompts/`, cache de prompt sur les documents.
- Chaque appel est journalisé dans `ai_calls` (modèle, jetons, coût estimé, durée, version du prompt). Un plafond mensuel par organisation, fixé par sa formule et éventuellement abaissé pour toutes par `AI_MONTHLY_BUDGET_USD`, bloque les appels au-delà.
- Les modèles sont configurables : `LLM_MODEL_EXTRACTION` (claude-opus-5-5 par défaut), `LLM_MODEL_DRAFTING`, `LLM_MODEL_LIGHT`.
- Les TdR sont rédigés par l'IA (`LLM_MODEL_DRAFTING`) à partir du cadre logique, des indicateurs, des pages de documents les plus pertinentes (recherche plein texte) et des consignes de l'utilisateur. Les informations absentes sont laissées en « [À compléter] » et listées. La section budget est toujours calculée depuis le budget du projet, jamais rédigée par le modèle.
- Le rapport narratif d'une exécution est rédigé à partir de sources numérotées : saisie et notes (S1), TdR, texte des comptes rendus et listes de présence, légendes des photos consenties (P1…). Chaque phrase factuelle renvoie à sa source ; un renvoi vers une source inexistante est remplacé par « [source introuvable] ». Les sections participants et budget sont calculées. Les valeurs d'indicateurs proposées ne sont enregistrées qu'après vérification humaine.
- Un document trop volumineux est refusé avec un message explicite plutôt que tronqué en silence.
- Les tâches longues passent par le worker ARQ ; `JOBS_INLINE=true` les exécute dans la requête (tests, développement).

## Collecte terrain hors ligne

- Le frontend est une PWA installable : l'interface est mise en cache par le service worker (Workbox) et les lectures d'API passent en « réseau d'abord, cache sinon », pour consulter les projets sans connexion. Le cache d'API est vidé à la déconnexion.
- Toute saisie d'exécution et tout dépôt de preuve passe par une file d'envoi en IndexedDB (`frontend/src/lib/outbox.ts`, Dexie). La file est envoyée au démarrage, au retour du réseau et toutes les 30 secondes.
- Chaque élément porte un `client_uuid` créé sur le téléphone. L'API renvoie l'élément existant si elle le reçoit deux fois : une réponse perdue en route ne crée pas de doublon.
- Une saisie refusée par l'API (données invalides) reste visible dans la file avec le message d'erreur, au lieu d'être renvoyée indéfiniment.
- Les photos gardent leur original (accès réservé aux membres) ; la vignette affichée est redressée et ne contient aucune métadonnée. Une photo sans consentement n'est pas reprise dans les rapports.

## Redevabilité

- Le registre des plaintes et retours applique la confidentialité côté serveur : une entrée sensible (fraude, exploitation et abus sexuels, sécurité) renvoie 404 à qui n'est ni chef de projet, ni administrateur, ni la personne qui l'a saisie, ni celle qui la traite. Les statistiques la comptent sans la détailler.
- Le contact d'une personne n'est montré qu'à ceux qui traitent les retours, et jamais pour un retour anonyme. Le journal d'audit ne garde que la référence, pas le contenu.
- Le rapport périodique ne transmet à l'IA que les retours non sensibles, sans donnée personnelle, et le nombre de cas sensibles.

## Site public, comptes et abonnements

- Le frontend sert un site public sans connexion : accueil (`/`), fonctionnalités (`/fonctionnalites`) et tarifs (`/tarifs`). Une personne connectée qui ouvre `/` va directement à son espace.
- Chaque espace est un **compte individuel** (une personne) ou une **organisation** (équipe). Le type découle de la formule, définie dans `services/billing.py` : Solo (individuel), Équipe et Institution (organisation). La formule fixe les limites (projets, membres, crédits IA par mois) et les fonctions ouvertes :

  | Fonction | Solo | Équipe | Institution |
  |---|---|---|---|
  | Projets, extraction IA, TdR, collecte hors ligne, rapports d'activité, tableau de bord, plaintes et retours, exports | oui | oui | oui |
  | Formulaires de collecte personnalisés (`forms`), rapports périodiques (`periodic_reports`) | | oui | oui |
  | Membres et rôles (`team`), modèles de documents, leçons de l'organisation, journal d'audit | | oui | oui |
  | SMS et WhatsApp avec les communautés (`messaging`) | | | oui |

  Côté API, une route se réserve à une fonction avec `dependencies=[plan_feature("forms")]` (`api/deps.py`), après le contrôle d'appartenance : un non-membre reçoit toujours 404, un membre dont la formule n'ouvre pas la fonction reçoit **402** avec le nom de la formule qui l'ouvre. Les écritures sont verrouillées, la lecture reste permise pour qu'un espace qui change de formule retrouve ses données. Côté interface, `FeatureGate` remplace la page ou la partie de page par une invitation à changer de formule, et les onglets concernés portent un cadenas.
- Les formules mensuelles et annuelles comprennent un quota de crédits IA par mois (20, 100 ou 500), décompté sur les générations réussies du mois ; un plafond interne en dollars, jamais affiché, protège en plus des appels très coûteux.
- Facturation au mois, à l'année (deux mois offerts) ou à l'usage : des crédits achetés par packs, une génération IA (extraction, TdR, rapport d'activité, rapport périodique) consommant un crédit. L'inscription ouvre un essai de 14 jours, ou 5 crédits offerts à l'usage.
- Un abonnement expiré laisse les données consultables mais bloque la création de projets, l'ajout de membres et l'IA.
- **Paiements.** Chaque paiement a un statut (`pending`, `paid`, `canceled`, `failed`, `refunded`) et un moyen (`online`, `mobile_money`, `bank_transfer`, `cash`, `other`).
  - En ligne, le prestataire encaisse tout de suite.
  - Un client peut aussi annoncer un virement ou un envoi mobile money. Le paiement reste alors en attente avec une référence `WM-…` et les coordonnées de `PAYMENT_INSTRUCTIONS`, et le client peut l'annuler. L'équipe de la plateforme le confirme depuis `/admin`, onglet Paiements, et la formule s'applique à ce moment (`billing.mark_paid`).
  - L'administration peut aussi enregistrer un paiement reçu hors de l'application, avec son montant réel et sa référence, ou rembourser un paiement. Un remboursement retire les crédits achetés mais laisse la formule, à ajuster si besoin.
  - Chaque encaissement reçoit un numéro de reçu continu (`WM-2026-000042`, séquence `payment_receipt_seq`) et un reçu PDF (`services/receipts.py`), téléchargeable par les administrateurs de l'espace et par la plateforme.
  - Chaque étape est inscrite au journal d'audit de l'espace.
- Le catalogue est public (`GET /api/v1/billing/plans`) ; l'abonnement de l'espace se lit et se paie sous `/api/v1/orgs/{org_id}/billing`. Le paiement passe par un prestataire **simulé** qui encaisse immédiatement (`PROVIDER` dans `services/billing.py`) : c'est le point à remplacer pour brancher carte bancaire ou mobile money. Les tarifs sont indicatifs et se modifient au même endroit.
- **Administration de la plateforme** (`/admin`, API `/api/v1/admin/subscriptions`) : la liste de tous les espaces avec formule, statut, échéance, usage et paiements, et la modification d'un abonnement sans paiement (formule, cycle, statut, dates, prolongation, crédits, renouvellement). Chaque changement est inscrit au journal d'audit de l'espace avec l'état avant et après. Réservée aux comptes `users.is_platform_admin`, accordé par `uv run python -m app.scripts.platform_admin <email>` (`--revoke` pour le retirer) ; les autres comptes reçoivent 404.
- `subscriptions` reste hors RLS, comme `memberships`, car `/auth/me` lit la formule de chaque organisation de l'utilisateur ; `payments` est filtrée par organisation.

## Rédaction de projets (option)

- Module vendu en option sur toutes les formules (`project_drafting`, ADR 0003) et indépendant du cycle MEAL (ADR 0004) : ses tables ne référencent aucun projet et ses routes n'écrivent pas dans le suivi.
- Un brouillon (`/api/v1/orgs/{org_id}/drafting/drafts`) est une suite de sections créées depuis un gabarit. Un texte, écrit à la main ou rédigé par l'IA (tâche `drafting_section`), est d'abord une proposition : il n'entre dans le document qu'une fois validé par un administrateur ou un chef de projet. Chaque section garde l'historique de ses versions.
- L'IA ne reçoit que la note de cadrage, le plan et les sections déjà validées. Ce qui manque est marqué `[À compléter : …]`, ce qu'elle ne peut pas établir `[À vérifier : …]`.
- Chaque rédaction par l'IA compte pour un crédit de l'option, à part des crédits de la formule, avec un plafond mensuel de dépense propre (`DRAFTING_ADDON_MONTHLY_BUDGET_USD`). Le plafond du serveur (`AI_MONTHLY_BUDGET_USD`) compte toute la dépense IA de l'espace, rédaction comprise.
- Sans l'option, les brouillons restent lisibles et supprimables ; créer, rédiger et valider répondent 402.

## Journal d'audit

Chaque écriture passe par `services/audit.py::record` dans la même transaction que la modification : organisation, auteur, action, type et identifiant de l'entité, données utiles. Consultable par les administrateurs.

## État d'avancement

| Étape | Contenu | État |
|---|---|---|
| 1 | Fondations : monorepo, Compose, auth, organisations, rôles, audit, CI | fait |
| 2 | Cadre logique manuel, budget, indicateurs | fait |
| 3 | Import de documents et extraction IA | fait (sauf OCR, voir roadmap) |
| 4 | TdR | fait (sauf modèles par organisation, voir roadmap) |
| 5 | Exécution, collecte PWA hors ligne | fait (sauf floutage automatique, voir roadmap) |
| 6 | Rapport narratif, tableau de bord | fait (sauf tests de bout en bout en CI, voir roadmap) |
| 7 | Agrégation, plaintes, leçons apprises | fait (sauf écran des leçons de l'organisation et classification IA des retours, voir roadmap) |
