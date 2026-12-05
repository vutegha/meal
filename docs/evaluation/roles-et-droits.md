# Évaluation des rôles et des droits d'accès de Trasséo

*Évaluation du 5 décembre 2026, sur `main` après la PR #82 (commit `8dd9cfb`), en tenant compte de la PR #83 en cours. Demandée par Serge.*

## Suivi des décisions (5 décembre 2026, PR « archivage, connexion et démo »)

* **E3 / R3, traités.** Un projet ne se supprime plus (règle de Serge) : `DELETE /projects/{id}` n'existe plus. L'administrateur ou le chef de projet l'**archive** et peut le **désarchiver**. Un projet archivé est en lecture seule (409 sur toute écriture), sort de la liste, des rappels, de « Ma journée », de l'attribution automatique et des e-mails de planning. Ces gestes sont journalisés.
* **E2 / R2, remplacés.** Serge veut une démo **complète, avec tous les accès**. Tout y est ouvert, sauf ce qui priverait les visiteurs suivants du compte partagé (mot de passe, double authentification, suppression du compte, fermeture de l'espace, rôle et accès du compte de démonstration lui-même) et le back-office. Les e-mails, SMS et WhatsApp y restent simulés, l'IA plafonnée, la base remise à zéro chaque nuit. La Rédaction de projets y est ouverte même sans prix.
* **Connexion, vérifiée.** La réinitialisation par e-mail **ouvrait une session sans double authentification** : c'est corrigé, la personne repasse par la connexion avec son code. Il y a maintenant un e-mail « votre mot de passe a été modifié », la fermeture d'une seule session dans Mon compte, une liste des sessions sans les sessions expirées et un temps de réponse identique que l'adresse existe ou non. Les gestes changement et réinitialisation du mot de passe, fermeture de session et « déconnecter partout » sont journalisés (une partie de E8). Le reste a été vérifié sans changement : liens à usage unique, hachés et valables 24 h ; rotation des jetons avec détection de rejeu ; sessions fermées à chaque changement de mot de passe ; limites d'essais par adresse et par IP ; cookie OAuth `HttpOnly`, `SameSite=Lax`, `Secure` en https ; politique de sécurité du contenu (CSP) stricte.
* **Lot 2 (« applique les recommandations », Serge).** R1 : l'archive des preuves ne contient les originaux avec visages que pour les responsables et l'auteur de la photo ; les autres reçoivent la version floutée, et le journal compte les originaux exportés. R4 : l'API suit le menu. Le tableau de bord de l'organisation est fermé à l'agent de terrain ; la liste des plaintes est réservée à l'admin, au chef de projet, au chargé MEAL et à l'agent ; les formulaires à ces mêmes rôles ; les documents du projet aux rôles qui planifient ; le contenu d'un TdR à l'admin, au chef de projet, au chargé MEAL et à la finance ; les leçons à l'admin, au chef de projet, au chargé MEAL et au lecteur ; le détail des dépenses à l'admin, au chef de projet, à la finance et au lecteur. Les lignes du budget restent choisissables, sans montants, pour le chargé MEAL et l'agent. L'export du projet est fermé à l'agent et n'a pas d'onglet Budget pour le chargé MEAL. Le tableau de bord du projet garde ses chiffres de synthèse pour tous. R5 : pas de limite par personne ; chaque formule comprend un nombre d'appels courts à l'assistant par mois pour tout l'espace (Solo 100, Équipe 500, Institution 2 000), en plus des crédits de génération et du plafond en dollars. R8 : modifier la fiche d'autrui demande la double authentification de l'administrateur. R11 : la charge d'une personne n'est visible que d'elle-même, de l'administrateur et du chef de projet.
* **Lot 3.** R6 : journal de sécurité de chaque compte (`account_events`, 180 jours) avec connexions (méthode, adresse IP, appareil), essais refusés sur un compte existant (mot de passe, code 2FA), mot de passe changé ou réinitialisé, sessions fermées, 2FA activée ou retirée. Les connexions des super admins y figurent. Chacun le voit dans Mon compte (« Activité de sécurité »), le super admin depuis Comptes (« Activité »). R7 : le back-office inscrit au journal de la plateforme les consultations de la fiche d'un espace, de la liste des comptes et de l'activité d'un compte (une fois par quart d'heure). R12 : la Vue d'ensemble du back-office signale un serveur qui ne tourne pas en `production` (2FA non exigée) et la version de démonstration.
* **Lot 4.** R9 : réglage « Limiter l'accès aux projets de leur équipe » (Organisation > Réglages, désactivé par défaut). Activé, l'agent de terrain, le lecteur et la finance ne voient que les projets dont l'équipe les compte, et le chef de projet ne modifie que ceux-là ; un projet sans équipe reste ouvert à tous ; l'administrateur et le chargé MEAL gardent tout l'espace. Un projet hors équipe répond « introuvable » en lecture et « refusé » en écriture, et disparaît des listes et du tableau de bord de l'organisation. R10 : rôle **Support** au back-office (`platform_admin <e-mail> --create --support`) : il consulte tout, ferme les sessions d'un compte et traite les demandes, mais ne change ni formule, ni prix, ni paiement, ni réglage de la plateforme, ne suspend aucun espace ni compte et ne retire la double authentification de personne. Les comptes existants gardent le rôle « admin ».

## 1. En bref

Le socle est solide. Chaque route d'un espace client vérifie l'appartenance à l'organisation : un non-membre reçoit 404 et un rôle insuffisant reçoit 403. Le cloisonnement entre organisations est en plus garanti par la base (RLS). Le back-office répond 404 à toute personne qui n'est pas super admin et, en production, il exige la double authentification. Un super admin ne peut pas être membre d'une organisation (PR #54). Le rôle est relu à chaque requête, donc un changement de rôle ou une suspension prend effet tout de suite.

Les écarts trouvés sont de trois sortes :

1. **Une vraie fuite de données personnelles** : l'archive des pièces justificatives d'un rapport mensuel (`evidence.zip`) livre les photos originales, visages non floutés, à tous les membres. Or la même photo est refusée au lecteur ou à l'agent de terrain quand il l'ouvre une par une.
2. **L'écran cache plus que le serveur ne bloque.** Le budget, le tableau de bord, les TdR, les formulaires et l'export Excel complet du projet (budget compris) sont lisibles par l'API pour tous les rôles, même là où le menu les cache.
3. **Des rôles trop larges** : un chef de projet peut supprimer définitivement n'importe quel projet de l'organisation, avec ses preuves et ses fichiers. Dans la démo publique, le visiteur est administrateur et peut inviter n'importe quelle adresse e-mail, configurer la messagerie ou écrire à un numéro de téléphone.

## 2. Méthode

* Lecture de la matrice de l'écran (`frontend/src/lib/access.ts`), des gardes du routeur (`frontend/src/router.tsx`) et des 282 routes de l'API : `require_membership`, `OrgAdmin`, `PlatformAdmin` et les contrôles faits à l'intérieur des routes (`feedback.can_*`, `FACE_ROLES`, auteur ou responsable).
* Recherche des routes qui modifient des données sans inscrire au journal.
* Une sonde automatique sur une base de test, non versionnée : un espace avec un projet complet (indicateur, exécution, compte rendu, photos avec et sans consentement), un membre par rôle, puis les mêmes appels faits avec chaque rôle. Les résultats sont au § 5.
* Lecture de `DemoGuardMiddleware`, qui protège la démo publique.

## 3. Les rôles

| Espace | Rôle | Pour qui |
|---|---|---|
| Back-office | **Super admin** (`is_platform_admin`) | Équipe LED Initiatives. Créé seulement en ligne de commande (`platform_admin --create`). Ne peut être membre d'aucun espace. |
| Espace client | **Administrateur** (`admin`) | Gère l'espace : équipe, rôles, messagerie, réglages, abonnement, données personnelles, journal. |
| | **Chef de projet** (`project_manager`) | Pilote les projets : création, équipe, validation, budget. |
| | **Chargé MEAL** (`meal_officer`) | Planifie et suit : cadre logique, indicateurs, formulaires, rapports, plaintes. |
| | **Finance** (`finance`) | Budget et dépenses. |
| | **Agent de terrain** (`field_agent`) | Saisies : exécutions, valeurs, formulaires, plaintes, preuves. |
| | **Lecteur** (`viewer`) | Consultation. |

## 4. Matrice des droits

Légende : **M** consulter et modifier, **S** saisir sans toucher à la planification, **L** lire, **—** refusé. Quand l'écran cache une page que l'API laisse lire, la case indique « (L API) ».

### 4.1 Espace client : l'organisation

| Élément | Admin | Chef de projet | Chargé MEAL | Finance | Agent terrain | Lecteur |
|---|---|---|---|---|---|---|
| Profil de l'organisation | M | L | L | L | L | L |
| Logo, réglages (langue, rappels) | M | — | — | — | — | — |
| Équipe : liste des membres | M | L | — (L API) | — (L API) | — (L API) | — (L API) |
| E-mails des membres | L | — | — | — | — | — |
| Ajouter, importer, changer un rôle, suspendre, retirer | M | — | — | — | — | — |
| Lien de réinitialisation du mot de passe d'un membre | M (seulement s'il n'est dans aucun autre espace) | — | — | — | — | — |
| Fiche d'une personne : compétences | M (et la personne elle-même) | L | L | L | L | L |
| Fiche d'une personne : fonction et lieu d'affectation | M (PR #83) | L | L | L | L | L |
| Modèles de documents (TdR, rapports) | M | M | M (PR #83) | — | — | — |
| Messagerie de l'espace (SMTP, OAuth) | M | — | — | — | — | — |
| Abonnement, paiements, factures | M | — | — | — | — | — |
| Données personnelles (registre, effacement) | M | — | — | — | — | — |
| Journal d'audit et export CSV | L | — | — | — | — | — |
| Consommation de l'IA | L | — | — | — | — | — |
| Ma journée | M | M | M | M | M | M |
| Suivi des engagements | tous | ses équipes | soi | soi | soi | soi |
| Tableau de bord de l'organisation | L | L | L | L | — (L API) | L |
| Synthèse du tableau de bord par Trasséo (appel payant) | oui | oui | oui | oui | oui (API) | oui |
| Leçons apprises (bibliothèque) | M | M | M | — (L API) | — (L API) | L |
| Rédaction de projets | M + valide | M + valide | M | L | — | L |

### 4.2 Espace client : un projet

| Onglet ou action | Admin | Chef de projet | Chargé MEAL | Finance | Agent terrain | Lecteur |
|---|---|---|---|---|---|---|
| Créer, modifier un projet, son équipe | M | M (tous les projets) | — | — | — | — |
| **Supprimer un projet** (définitif, fichiers compris) | oui | **oui, tous les projets** | — | — | — | — |
| Cadre logique, chronogramme | M | M | M | L | L | L |
| Avancement de sa propre activité | oui | oui | oui | si responsable | si responsable | si responsable |
| Budget, taux de change, dépenses | M | M | — (L API) | M | — (L API) | L |
| Indicateurs | M | M | M | — (L API) | S | L |
| TdR | M + approuve | M + approuve | M | L | — (L API) | — (L API) |
| Exécutions | M | M | M | S (dépenses) | S | L |
| Supprimer une exécution, un rapport, une soumission | oui | oui | — | — | — | — |
| Formulaires | M | M | M | — (L API) | S | — (L API) |
| Réponses aux formulaires (export) | L | L | L | — | — | — |
| Rapports, rapport mensuel | M | M | M | L | — (L API) | L |
| Plaintes et retours : liste (non sensibles, sans contact) | M | M | M | — (L API) | S | — (L API) |
| Plaintes sensibles et contacts | oui | oui | contact oui, sensibles si attribuées | si auteur ou attribué | si auteur ou attribué | si auteur ou attribué |
| Écrire au plaignant (WhatsApp, SMS) | oui | oui | oui (non sensibles) | si attribué | si attribué | si attribué |
| Photo originale avec visages (une par une) | oui | oui | oui | auteur seulement | auteur seulement | auteur seulement |
| **Archive des preuves du rapport mensuel** | oui | oui | oui | **oui, originaux compris** | **oui, originaux compris** | **oui, originaux compris** |
| Export Excel, Word, PDF du projet (budget compris) | oui | oui | oui | oui | **oui (budget compris)** | oui |
| Documents du projet, IA | M | M | M | — (L API) | — (L API) | — (L API) |

Aucune règle ne limite un membre aux projets dont il fait partie. L'« équipe du projet » sert aux rappels et à l'attribution automatique, pas aux droits. Tout membre voit donc tous les projets de l'espace.

### 4.3 Back-office (super admin)

| Domaine | Droit | Journal de la plateforme |
|---|---|---|
| Abonnements, paiements (confirmer, rembourser, enregistrer), reçus, exports CSV | M | oui |
| Organisations : fiche, suspendre, réactiver | M | oui |
| Comptes : désactiver, réactiver, déconnecter, retirer la double authentification | M (code 2FA redemandé pour désactiver et retirer la 2FA) | oui |
| Factures (émetteur, réglages par client, logos) | M | oui |
| Messagerie de la plateforme (WhatsApp, SMS, e-mail) | M | oui (sauf « vérifier ») |
| Demandes de services, site public (références, avis) | M | oui |
| Contenu des projets des clients | **aucun accès** (bonne séparation) | sans objet |
| Consultation d'une fiche client ou de la liste des comptes | L | **non** |
| Connexion du super admin | sans objet | **non** (il n'a pas d'espace où l'inscrire) |

Il n'y a qu'un seul niveau de super admin : chaque membre de l'équipe peut tout faire, y compris rembourser et retirer la double authentification d'un autre super admin.

## 5. Ce que la sonde a montré

Tous les appels ont été faits par l'API, avec un membre de chaque rôle.

| Appel | Chef de projet | Chargé MEAL | Finance | Lecteur | Agent terrain |
|---|---|---|---|---|---|
| Lignes et synthèse du budget | 200 | 200 | 200 | 200 | 200 |
| Export Excel du projet (onglets Cadre logique, **Budget**, Indicateurs) | 200 | 200 | 200 | 200 | 200 |
| Tableau de bord, TdR, plaintes, formulaires, leçons | 200 | 200 | 200 | 200 | 200 |
| Synthèse du tableau de bord par Trasséo (POST) | 200 | 200 | 200 | 200 | 200 |
| Liste des membres | 200, sans e-mail | 200, sans e-mail | 200, sans e-mail | 200, sans e-mail | 200, sans e-mail |
| Réglages, abonnement, journal | 403 | 403 | 403 | 403 | 403 |

* Photo avec visages : le lecteur reçoit **403** sur l'original. Il reçoit pourtant **200** sur `evidence.zip`, et l'archive contient `seance.jpg`, c'est-à-dire l'original non flouté.
* Le chef de projet supprime le projet créé par l'administrateur : **204**.
* Démo : `POST /members`, `/members/{id}/suspend`, `/members/import`, `/mail-settings/test`, `/feedback/{id}/sms`, `PATCH /profile`, `/settings`, `/mail-settings` et `PUT /logo` **ne sont pas bloqués**.

## 6. Écarts constatés

### Priorité 1 : à corriger vite

**E1. Archive des preuves : photos non floutées accessibles à tous les membres.**
`GET …/periodic-reports/{id}/evidence.zip` (`AnyMember`) met dans l'archive `storage_key`, l'original, de toutes les photos consenties. Le contrôle `FACE_ROLES` de `GET …/evidence/{id}/file` est ainsi contourné par l'agent de terrain, la finance ou le lecteur. Le consentement à la diffusion ne vaut pas accord pour montrer les visages en clair à tout le personnel. C'est un écart de minimisation au sens du RGPD (art. 5.1.c et 25) et de la politique de floutage que Trasséo affiche.

**E2. Démo publique : le visiteur anonyme est administrateur d'un espace Institution.**
Le garde-fou bloque mot de passe, 2FA, rôles, effacement et paiements. Il laisse pourtant passer :
* l'ajout et l'import de membres, qui **envoient une invitation par e-mail à n'importe quelle adresse** depuis Trasséo (risque de spam et de réputation du domaine), ainsi que la suspension ;
* la messagerie de l'espace (SMTP, OAuth, e-mail de test) : un visiteur peut y laisser ses identifiants, que le visiteur suivant verra sous forme de « mot de passe enregistré », ou s'en servir pour envoyer des e-mails ;
* les messages WhatsApp ou SMS aux plaignants, avec `to` libre : **envoi vers n'importe quel numéro** si la messagerie de la démo est branchée ;
* le profil, le logo et les réglages de l'espace (défiguration jusqu'à la remise à zéro de la nuit) ;
* les appels à l'IA, sans plafond propre à la démo.

**E3. Le chef de projet supprime définitivement n'importe quel projet.**
`DELETE /projects/{id}` (`ProjectAdmin`) efface la base et les fichiers (`delete_prefix`), sans corbeille, sans double authentification et sans limite aux projets du chef de projet. Une erreur ou un compte compromis peut détruire des années de preuves. Le journal garde la trace, mais pas les données.

### Priorité 2 : l'écran et le serveur ne disent pas la même chose

**E4. Lectures ouvertes par l'API alors que l'écran les cache.** Ces données sont lisibles par tous les membres (`AnyMember`) :
* le budget et les dépenses (cachés à l'agent de terrain et au chargé MEAL) ;
* l'**export Excel, Word et PDF du projet**, qui contient le budget ;
* le tableau de bord (caché à l'agent de terrain), les TdR (cachés à l'agent et au lecteur), les formulaires (cachés à la finance et au lecteur) ;
* les plaintes non sensibles, description comprise mais sans contact (cachées à la finance et au lecteur) ;
* les documents du projet et les résultats de l'IA, la liste des membres et les leçons.
L'en-tête de `access.ts` dit que l'API reste le garde-fou. Sur ces points, c'est donc le serveur qui fait foi, et il est plus permissif que ce que l'écran laisse croire.

**E5. Pas de cloisonnement par projet.** Un agent ou un lecteur affecté à un seul projet voit tous les projets de l'organisation : budgets, plaintes non sensibles, rapports. Un chef de projet modifie tous les projets. Pour une ONG qui a plusieurs bailleurs, c'est souvent un problème de confidentialité entre bailleurs.

**E6. Actions coûteuses ouvertes à tous.** `POST /dashboard/summary` (synthèse par Trasséo) est ouvert au lecteur et à l'agent de terrain. `classify` (tri des plaintes) est ouvert à l'agent de terrain. Le budget mensuel de l'IA est partagé : un lecteur peut l'épuiser.

### Priorité 3 : journal et traçabilité

**E7. Connexions du super admin non journalisées.** `audit.login` n'écrit que dans le journal des organisations de la personne. Le super admin n'en a aucune, donc ses connexions n'apparaissent nulle part. Les **échecs de connexion** ne sont journalisés pour personne (il n'y a qu'une limite de fréquence).

**E8. Gestes non journalisés** : changement et réinitialisation de mot de passe, « se déconnecter partout », modification de « Mon compte » (dont le téléphone des alertes), envoi d'un e-mail de code, consultation d'une fiche client ou de la liste des comptes par le super admin, `messaging/check`, et le lancement manuel des rappels (`notifications/run`).

**E9. Les modifications de fiche par l'administrateur ne demandent pas la double authentification.** `PATCH /people/{id}` passe par `AnyMember`, pas par `OrgAdmin`. L'administrateur peut donc modifier la fiche d'autrui sans 2FA, alors que toutes ses autres actions d'administration l'exigent.

### Priorité 4 : rôles et RGPD

**E10. Un seul niveau de super admin.** Il n'y a pas de rôle « support » (lecture et comptes) séparé de « finance » (paiements et remboursements). Un super admin peut retirer la 2FA d'un autre super admin. Rien ne retire automatiquement les droits d'un super admin parti.

**E11. La fiche d'une personne montre sa charge de travail à tous** (activités ouvertes, nombre d'activités terminées). Cela contourne en partie le réglage « suivi des engagements », qui réserve ces informations à la personne, à l'administrateur et au chef de projet.

**E12. Le mot de passe initial choisi par l'administrateur** (`initial_password`) est connu de l'administrateur jusqu'au premier changement. C'est voulu et le changement est forcé, mais l'invitation par lien est préférable et devrait rester le choix par défaut à l'écran.

**E13. La double authentification d'un administrateur n'est exigée qu'en production et qu'à partir de deux membres.** C'est cohérent. Sur l'installation de Serge, `ENVIRONMENT` vaut `production` par défaut (docker-compose), mais il faut vérifier que le `.env` ne le remplace pas.

### Déjà en cours (PR #83, fil « Améliorer le back-office et l'espace client »)

* Modèles de TdR et de rapports : modifiables par l'administrateur, le chef de projet et le chargé MEAL (règle de Serge du 5 décembre). L'écran et l'API sont alignés : avant, le chargé MEAL recevait 403.
* Fiche d'une personne : la fonction et le lieu d'affectation sont réservés à l'administrateur. La personne garde la main sur ses compétences.
* Le reste des onglets Organisation était déjà réservé à l'administrateur avec double authentification, ce que la sonde confirme (403 pour tous les autres rôles).

## 7. Ce qui est bien fait

* Le cloisonnement entre organisations est assuré deux fois, par le code (404) et par la base (RLS).
* Les e-mails des membres ne sont visibles que de l'administrateur et de la personne elle-même.
* Les plaintes sensibles et les contacts des plaignants sont réservés aux personnes désignées, et chaque ouverture est journalisée.
* Les photos avec visages sont floutées sur la vignette. L'original est réservé aux responsables, et chaque ouverture est journalisée (hors archive, voir E1).
* L'organisation garde toujours au moins un administrateur actif. Un administrateur ne peut pas se suspendre lui-même.
* Le lien de réinitialisation donné par l'administrateur est refusé si la personne a des droits dans un autre espace, ce qui empêche une prise de compte d'un espace à l'autre.
* Les gestes du back-office sont inscrits dans un journal de plateforme séparé. Les gestes sensibles redemandent le code 2FA.
* Le super admin n'a aucun accès au contenu des projets des clients.

## 8. Recommandations par ordre de priorité

| # | Recommandation | Écart | Effort |
|---|---|---|---|
| R1 | `evidence.zip` : pour les rôles hors `FACE_ROLES`, mettre la version floutée (ou exclure les photos avec visages) et journaliser l'export avec le nombre d'originaux inclus. | E1 | petit |
| R2 | Démo : bloquer l'ajout, l'import et la suspension de membres, toute la messagerie de l'espace (`mail-settings/*`), les envois WhatsApp et SMS (simulation seulement), le profil, le logo et les réglages. Y plafonner l'IA (budget propre, faible). | E2 | petit |
| R3 | Suppression d'un projet : réservée à l'administrateur, avec double authentification et saisie du code du projet. Mieux encore : corbeille de 30 jours (`deleted_at`), puis purge par la tâche de rétention. Le chef de projet peut seulement **clôturer** ou archiver. | E3 | moyen |
| R4 | Aligner l'API sur `access.ts`. Nouvelles dépendances `BudgetReader` (admin, chef de projet, finance, lecteur), `TorReader`, `FormReader` et `DashboardReader`. Export du projet : onglet Budget seulement pour qui lit le budget. Un test automatique parcourt la matrice et vérifie 403 là où l'écran cache. | E4 | moyen |
| R5 | Synthèse du tableau de bord et tri des plaintes par Trasséo : réservés aux rôles qui planifient, avec un plafond par personne et par jour. | E6 | petit |
| R6 | Journal de sécurité des comptes (table `account_events`, sans organisation) : connexions réussies et échouées, changement et réinitialisation de mot de passe, « déconnecter partout », changement de téléphone. Visible par la personne dans Mon compte et par le super admin. | E7, E8 | moyen |
| R7 | Journaliser la consultation d'une fiche client et de la liste des comptes dans le back-office (une fois par 15 minutes, comme `record_access`). | E8 | petit |
| R8 | Fiche d'autrui : exiger la double authentification de l'administrateur, comme pour les autres gestes d'administration. | E9 | petit |
| R9 | Option « Accès limité aux projets de l'équipe », par espace. Quand elle est activée, l'agent, le lecteur et la finance ne voient que les projets où ils figurent dans l'équipe, et le chef de projet ne modifie que les siens. Désactivée par défaut pour ne rien casser. | E5 | grand |
| R10 | Back-office : deux niveaux, « Super admin » (tout) et « Support » (lecture, comptes, demandes, sans paiements ni remboursements ni 2FA d'autrui). Revue trimestrielle de la liste des super admins. | E10 | moyen |
| R11 | Fiche d'une personne : n'afficher la charge (activités ouvertes, nombre terminé) qu'à qui peut voir ses engagements. | E11 | petit |
| R12 | Vérifier `ENVIRONMENT=production` dans le `.env` du serveur, et l'afficher dans le back-office (Vue d'ensemble). | E13 | petit |

R1, R2 et R3 touchent aux données personnelles ou à des pertes définitives : ce sont les trois à faire d'abord. R4 et R5 se font ensemble en un lot. R9 demande une décision de Serge, parce qu'elle change ce que voient les équipes.
