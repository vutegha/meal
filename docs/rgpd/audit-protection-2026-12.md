# Audit de la protection des données (10 décembre 2026)

Serge a demandé le 10 décembre 2026 de « renforcer l'aspect de la protection des données ». Cet
audit relit le code sur `main` après l'ajout des photos dans les formulaires, des groupes répétés,
du lien pour les bailleurs et des cartes. Il corrige ce qui relève du logiciel ; ce qui dépend de
l'hébergement ou de l'organisation reste au plan d'action de l'[AIPD](analyse-d-impact.md).

## Déjà en place (vérifié)

* **Cloisonnement des espaces** par Row Level Security sur toutes les tables d'une organisation, y
  compris les nouvelles (`project_share_links`, `form_photos`, `map_boundaries`, `project_maps`).
* **Comptes** : sessions courtes (jeton de 15 minutes, renouvellement 7 jours) et révocables,
  connexions limitées, double authentification (application, code par e-mail, clé d'accès),
  obligatoire pour l'administrateur d'un espace partagé.
* **Appareils** : à la déconnexion, le cache et la file hors ligne sont vidés ; changement de
  compte sur un même téléphone sans fuite.
* **En-têtes du site** : CSP stricte, HSTS, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy` (`frontend/Caddyfile`) ; fichiers servis avec `sandbox`.
* **Photos** : réduites, métadonnées (GPS) retirées, visages floutés dans la vignette, original
  réservé et consultation journalisée.
* **Durées de conservation** des retours, SMS, sessions, journaux ; droits d'accès, de
  rectification et d'effacement ; export des réponses journalisé, colonnes personnelles en option.
* **IA** : désactivable par espace ; les rapports n'envoient que des décomptes de réponses.
* **Cartes** sans fond de carte externe, positions arrondies, valeurs masquées sous un seuil.

## Écarts trouvés et corrigés (PR de ce lot, migration 0067)

| # | Écart | Correction |
| --- | --- | --- |
| P1 | Les réponses aux questions « Donnée personnelle » (noms, téléphones, prénoms d'un ménage) s'affichaient en clair à chaque ouverture de la liste des réponses, sans trace. | Masquées par défaut (•••) ; bouton « Afficher les données personnelles », dont chaque usage est inscrit au journal des consultations (`form.personal_viewed`, gardé un an). |
| P2 | Aucune durée de conservation pour les réponses aux formulaires : les données personnelles restaient sans limite. | Réglage de l'espace « Conservation des réponses personnelles des formulaires » (mois, 0 = jamais) : chaque nuit, les réponses personnelles des réponses plus anciennes sont effacées (groupes répétés compris) et les originaux des photos avec visages supprimés ; la vignette floutée, les choix et les nombres restent pour les indicateurs. Effacement journalisé. |
| P3 | La double authentification n'était exigée que des administrateurs, alors que chefs de projet et chargés MEAL voient les retours sensibles et les données personnelles. | Réglage « Double authentification exigée pour » : administrateurs (défaut), rôles sensibles (administrateur, chef de projet, chargé MEAL) ou tous les membres. Sans elle, l'espace refuse l'accès et la bannière renvoie vers Mon compte (le code par e-mail suffit, sans application). |
| P4 | Un mot de passe de 8 caractères suffisait, même « azerty123 » ou « motdepasse1 ». | Refus des mots de passe courants, des suites et de ceux qui reprennent le nom ou l'adresse (inscription, changement, réinitialisation, mot de passe initial donné par un administrateur). Pas de règle de composition imposée, conformément à l'ANSSI et au NIST 800-63B. |

## Reste à faire hors du code

* **Chiffrement des fichiers au repos** (preuves, photos, documents) : disque chiffré (LUKS) ou
  stockage S3 avec chiffrement côté serveur ; à choisir avec l'hébergeur.
* **Copie des sauvegardes hors du serveur** (`BACKUP_COPY_CMD`) et test de restauration.
* **Hébergeur, pays et contrats (DPA)** des sous-traitants : voir [à compléter](a-completer.md).
* **Choix de la règle de double authentification** dans chaque espace (recommandé : rôles
  sensibles) et de la durée de conservation des réponses (recommandé : 24 ou 36 mois après la
  fin du projet, selon le contrat du bailleur).
* **Formation de l'équipe** : marquer « Donnée personnelle » les questions qui identifient une
  personne, préférer un code à un nom, ne pas copier de contacts hors de l'application.
