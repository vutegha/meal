# Trasséo

Application web pour faciliter les activités MEAL (suivi, évaluation, redevabilité et apprentissage) des organisations : déduction du cadre logique, du budget et des indicateurs à partir des documents de projet, génération des Termes de Référence de chaque activité, puis du rapport narratif à partir des éléments collectés sur le terrain.

- Cahier des charges : [docs/prompt-lancement.md](docs/prompt-lancement.md)
- Architecture : [docs/architecture.md](docs/architecture.md)
- Modèle de données : [docs/data-model.md](docs/data-model.md)
- Tickets et avancement : [docs/roadmap.md](docs/roadmap.md)

## Démarrer avec Docker

```bash
cp .env.example .env   # puis renseigner POSTGRES_PASSWORD, SECRET_KEY et BACKUP_PASSPHRASE
docker compose up --build
```

Les fichiers importés sont gardés dans le volume Docker `files`. Pour les stocker dans MinIO
(compatible S3) : `STORAGE_BACKEND=s3`, `MINIO_ROOT_PASSWORD` et, MinIO ne publiant plus
d'image sur Docker Hub, une image disponible dans `MINIO_IMAGE`, puis
`docker compose --profile s3 up --build`.

Au démarrage, le service `migrate` applique les migrations puis crée le compte `meal_api`
(`APP_DB_USER`, mot de passe `APP_DB_PASSWORD`), avec lequel l'API et le worker se connectent :
il n'est ni superutilisateur ni propriétaire des tables, et ne voit les données qu'à travers la
Row Level Security. L'API et le worker refusent de démarrer si cette protection ne s'applique
pas.

`SECRET_KEY` doit faire au moins 32 caractères aléatoires, sinon l'API refuse de démarrer :
`python -c "import secrets; print(secrets.token_urlsafe(48))"`.

L'application est servie sur https://localhost (API sous `/api/v1`). La documentation
`/api/docs` n'est ouverte qu'avec `ENVIRONMENT=development`.
Pour charger un projet de démonstration : `docker compose exec api python -m app.scripts.seed` (le mot de passe du compte `demo@wemeal.org` est affiché).

## Version de démonstration publique

Une démonstration complète tourne à côté de la version commerciale, sur sa propre base
(`meal_demo`), avec l'organisation fictive LEDINX (dix projets en préparation, en cours et
clôturés, entièrement renseignés) et le compte partagé `demo@traceo.com`, dont le mot de passe
public est à définir dans `.env` (`DEMO_PASSWORD=…`) ; il est affiché sur la page de connexion de
la démo.

```bash
docker compose --profile demo up -d --build
```

- Adresse : `http://demo.localhost` en local (avec le port du site, ex.
  `http://demo.localhost:8282`) ; en ligne, `DEMO_SITE_ADDRESS=demo.votre-domaine` dans `.env`
  et un enregistrement DNS vers le serveur. Le bouton « Essayer la démo » du site y mène
  (`DEMO_URL` pour une autre adresse).
- La base et les fichiers de la démo sont remis à zéro chaque nuit à `DEMO_RESET_HOUR` (UTC,
  3 h par défaut), ou à la demande : `docker compose --profile demo run --rm demo-reset python -m app.scripts.demo_db reset`.
- Aucun envoi réel (SMS, WhatsApp, e-mails) ; les fonctions Trasséo (IA) fonctionnent avec
  `ANTHROPIC_API_KEY`, dans la limite de `DEMO_AI_MONTHLY_BUDGET_USD` (10 USD par mois par
  défaut). Mot de passe, double authentification, suppression du compte ou de l'espace, droits
  des membres et paiements sont bloqués pour le compte partagé.

## Sauvegardes

Le service `backup` sauvegarde chaque jour, à `BACKUP_HOUR` heure UTC, la base et les fichiers
dans `BACKUP_DIR` (`./backups` par défaut). Chaque sauvegarde est chiffrée (AES-256) avec
`BACKUP_PASSPHRASE` et gardée `BACKUP_KEEP_DAYS` jours. Copiez ce dossier hors du serveur, et
gardez la phrase de passe ailleurs : sans elle, la sauvegarde est illisible.

```bash
docker compose run --rm backup now     # une sauvegarde tout de suite
docker compose run --rm backup list    # les sauvegardes présentes
# Restauration (remplace la base et les fichiers)
docker compose stop api worker
docker compose run --rm --entrypoint /ops/restore.sh backup wemeal-AAAAMMJJ-HHMMSS.tar.gpg
docker compose start api worker
# Refaire les effacements RGPD faits depuis la sauvegarde (indispensable)
docker compose run --rm api python -m app.scripts.replay_erasures
```

Si `SECRET_KEY` a changé depuis cette sauvegarde, lancer ensuite
`docker compose exec api python -m app.scripts.rotate_secret_key` avec l'ancienne clé : sinon le
contact des plaignants restauré reste illisible.

Les effacements demandés (demande d'une personne, compte supprimé, espace fermé) sont inscrits,
par identifiant seulement, dans un registre gardé hors de la base et des sauvegardes (volume
`erasures`). La dernière commande les refait : sans elle, une sauvegarde plus ancienne ferait
réapparaître des personnes effacées. Pour copier chaque sauvegarde hors du serveur,
`BACKUP_COPY_CMD` reçoit le chemin du fichier chiffré.

Testez une restauration au moins une fois par trimestre.

## Exploitation et performance

- **Processus** : l'API tourne en `API_WORKERS` processus (2 par cœur conseillé) ; tous les
  services redémarrent seuls après une panne ou un redémarrage du serveur, avec une limite de
  mémoire chacun (`*_MEM_LIMIT`).
- **PostgreSQL** : réglages mémoire dans `.env` (`PG_*`, pour 4 Go par défaut). Les requêtes de
  plus de `PG_SLOW_QUERY_MS` ms sont journalisées sans leurs paramètres, et
  `pg_stat_statements` donne le temps passé par requête :
  `docker compose exec db psql -U meal -c "SELECT calls, round(mean_exec_time) AS ms, left(query, 80) FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 10"`.
- **Journaux** : une ligne JSON par requête (route, statut, durée, identifiant `X-Request-ID`),
  sans paramètres d'adresse ; téléphones et e-mails sont masqués. Requêtes de plus d'une seconde
  en avertissement.
- **Mesures** : `/metrics` (format Prometheus : nombre et durée des requêtes par route), joignable
  seulement depuis le réseau Docker.
- **Erreurs** : `SENTRY_DSN` (Sentry ou GlitchTip auto-hébergé) ; ni corps de requête, ni
  utilisateur, ni variables locales ne sont envoyés.
- **Redis** : mot de passe avec `REDIS_PASSWORD`, jamais exposé hors du réseau Docker.
- **Listes longues** (activités réalisées, plaintes) : paginées par 50 côté serveur, avec
  recherche. Les preuves de plus de 2 Mo partent par morceaux de 512 Ko et reprennent après une
  coupure.

## Données personnelles (RGPD)

Registre des traitements, sous-traitants et procédure en cas de violation de données :
[docs/rgpd](docs/rgpd/README.md). Contrôle de santé : `GET /health/ready` (base et Redis).

- **Réglages par espace** (page *Données personnelles*, administrateurs) : IA activable ou non,
  accusé de réception des SMS avec la phrase d'information, durée de conservation des retours
  clôturés (36 mois par défaut), contact pour exercer ses droits.
- **Purge nocturne** (tâche du `worker`, 3 h UTC) : retours clôturés au-delà de la durée choisie
  anonymisés, SMS non rattachés effacés après 30 jours, liens de réinitialisation et sessions
  expirés après 30 jours, journal des consultations après 365 jours. À la main :
  `docker compose exec api python -m app.scripts.purge`.
- **Photos** : la date et la position sont lues puis retirées du fichier gardé, avec le reste
  des métadonnées (appareil, auteur, logiciel). Pour les photos déposées avant :
  `docker compose exec api python -m app.scripts.strip_metadata`.
- **Demande d'une personne** : recherche par nom, numéro ou e-mail, copie JSON et effacement
  motivé, tracé dans le journal sans les termes recherchés.
- **Suppression et fermeture** : chacun peut supprimer son compte (*Mon compte*), qui est alors
  anonymisé ; un administrateur peut fermer l'espace (page *Données personnelles*), ce qui
  efface ses données et ses fichiers. Supprimer un projet efface aussi ses fichiers.
- **Comptes** : sessions révocables, double authentification (conseillée aux administrateurs),
  mot de passe oublié par e-mail si `SMTP_HOST` est renseigné, sinon lien remis par un
  administrateur.
- **Contact des plaignants chiffré** avec une clé tirée de `SECRET_KEY`. Pour changer
  `SECRET_KEY` sans le perdre : mettre la nouvelle valeur dans `.env`, `docker compose up -d`,
  puis `docker compose exec api python -m app.scripts.rotate_secret_key` (l'ancienne clé est
  demandée au clavier). Chacun doit ensuite se reconnecter.

## Développement local

Prérequis : Python 3.11+ avec [uv](https://docs.astral.sh/uv/), Node 22, PostgreSQL 16 et Redis.

```bash
# API
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.scripts.seed           # données de démonstration (affiche le mot de passe)
uv run uvicorn app.main:app --reload       # http://localhost:8000/api/docs

# Worker
uv run arq app.workers.settings.WorkerSettings

# Interface
cd ../frontend
npm install
npm run dev                                # http://localhost:5173
```

Variables utiles côté API : `DATABASE_URL` (par défaut `postgresql+asyncpg://meal:meal@localhost:5432/meal`), `REDIS_URL`, `SECRET_KEY`. En développement, l'API peut se connecter avec le propriétaire des tables (un avertissement le rappelle au démarrage) ; en production, `DATABASE_URL` désigne le compte créé par `python -m app.scripts.db_login` et `MIGRATION_DATABASE_URL` le propriétaire, pour les migrations.

## Fonctions d'IA

À la création d'un projet, les documents joints (proposition, cadre logique, budget, chronogramme) sont analysés d'office : l'API Claude en extrait la fiche du projet, le cadre logique, les indicateurs, le budget et le chronogramme des activités, validés par l'utilisateur avant enregistrement. Renseignez `ANTHROPIC_API_KEY` dans `.env` ; sans clé, le reste de l'application fonctionne et l'extraction renvoie une erreur explicite. Le plafond de dépense mensuel de chaque organisation dépend de sa formule (voir ci-dessous) ; `AI_MONTHLY_BUDGET_USD` ajoute un plafond commun à toutes (0 par défaut : celui de la formule seulement).

Pour mesurer la qualité du prompt d'extraction (appel réel, quelques centimes) :

```bash
cd backend && uv run python -m app.llm.evals.run
```

## WhatsApp (canal par défaut), SMS et e-mail

WhatsApp est le canal de messagerie par défaut : pour écrire aux personnes qui font un retour (registre des plaintes et retours) et pour les alertes urgentes des utilisateurs qui ont donné leur numéro et leur accord dans *Mon compte*. Si WhatsApp n'est pas possible (pas d'accord de la personne, hors de la fenêtre de 24 h sans modèle approuvé, échec), le message part par SMS, puis, pour les alertes, par e-mail. Le canal par défaut, les replis et les modèles WhatsApp se règlent dans **Back-office › Messagerie**, qui montre aussi l'état de la configuration, vérifie le numéro auprès de Meta et envoie des messages d'essai.

- **WhatsApp** (`WHATSAPP_PROVIDER=auto` par défaut) : WhatsApp Cloud API de Meta dès que `WHATSAPP_TOKEN` et `WHATSAPP_PHONE_NUMBER_ID` sont renseignés, avec `WHATSAPP_APP_SECRET` (signature des notifications) et `WHATSAPP_VERIFY_TOKEN`. URL de rappel à déclarer chez Meta : `https://<domaine>/api/v1/whatsapp/webhook` (champ `messages` : messages reçus et accusés remis/lu/échec). Pas à pas complet, tunnel pour le poste local et modèles à faire approuver : [docs/messagerie/guide-whatsapp-meta.md](docs/messagerie/guide-whatsapp-meta.md). `twilio` (`TWILIO_WHATSAPP_SENDER`) et `simulated` restent possibles ; les anciens noms `META_*` sont encore lus.
- **SMS** (`SMS_PROVIDER`) : `simulated` (par défaut, aucun SMS ne part et un bouton simule la réponse), `twilio` (`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `SMS_SENDER`) ou `africastalking` (`AFRICASTALKING_USERNAME`, `AFRICASTALKING_API_KEY`, `SMS_SENDER` facultatif). Réception : `https://<domaine>/api/v1/sms/inbound/<SMS_WEBHOOK_TOKEN>`.
- **E-mail** : `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` ; essai avec `docker compose exec api python -m app.scripts.test_email vous@exemple.org`. Voir [docs/messagerie/e-mails-smtp.md](docs/messagerie/e-mails-smtp.md).

Un message reçu d'un numéro à qui l'équipe a écrit depuis moins de 30 jours rejoint l'échange du retour concerné ; un message qui commence par le code d'un projet (ex. « RES-NK-01 Le point d'eau est en panne ») crée un nouveau retour dans ce projet, à qualifier. Écrire sur WhatsApp vaut accord pour la réponse ; « STOP » le retire. Hors des 24 h qui suivent le dernier message de la personne, le modèle de relance l'invite à répondre et le texte de l'équipe part dès sa réponse. Les numéros des échanges sont chiffrés en base.

## Formules et administration des abonnements

Trois formules, définies dans `backend/app/services/billing.py` (tarifs indicatifs) : **Solo** (compte individuel), **Équipe** et **Institution** (organisations). Équipe ajoute les formulaires de collecte personnalisés, les rapports périodiques, les membres et rôles, les modèles, les leçons de l'organisation et le journal d'audit ; Institution ajoute les SMS et WhatsApp avec les communautés. L'API refuse avec 402 ce que la formule n'ouvre pas, l'interface affiche à la place une invitation à changer de formule. Le détail est dans `docs/architecture.md`.

L'équipe qui exploite la plateforme gère les abonnements et les paiements de tous les espaces sur `/admin`.
- Elle confirme les virements et envois mobile money annoncés par les clients.
- Elle enregistre un paiement reçu hors de l'application, ou rembourse un paiement.
- Elle ajuste une formule, une échéance ou des crédits.

Chaque paiement encaissé reçoit un reçu PDF numéroté, et chaque changement est inscrit au journal de l'espace. Les coordonnées de paiement affichées aux clients se règlent avec `PAYMENT_INSTRUCTIONS`. Pour y donner accès à un compte existant :

```bash
cd backend
uv run python -m app.scripts.platform_admin personne@exemple.org            # --revoke pour retirer
```

Pour un compte dédié à l'administration, sans organisation, créez-le avec `--create` : le mot de passe initial est demandé à la saisie (ou lu sur l'entrée standard), jamais passé dans la commande, et doit être changé à la première connexion. En production, le back-office exige ensuite d'activer la double authentification depuis la page Compte du back-office.

```bash
cd backend
uv run python -m app.scripts.platform_admin admin@exemple.org --create --name "Administration"
# Avec Docker : docker compose exec api python -m app.scripts.platform_admin admin@exemple.org --create
```

## Tests et qualité

```bash
cd backend && uv run ruff check . && uv run mypy app && uv run pytest   # base meal_test requise
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
cd frontend && npm run e2e   # parcours complet dans Chromium ; base meal_e2e requise, lance API (faux modèle IA) et Vite
```
