# Analyse d'impact relative à la protection des données (AIPD)

Projet d'analyse, à relire, compléter et valider par LED Initiatives SARL, éditeur de la
plateforme, et par chaque organisation cliente pour ses propres projets, puis à revoir à
chaque changement important (nouveau canal de collecte, nouveau sous-traitant, nouveau pays) et
au moins une fois par an. Version : `[date]`. Validée par : `[nom, fonction]`. Avis du délégué
à la protection des données : `[avis, ou « non désigné »]`.

## 1. Pourquoi une AIPD est nécessaire

Elle est obligatoire quand un traitement remplit au moins deux des critères des autorités
européennes. Trasséo en remplit plusieurs :

- **Personnes vulnérables** : bénéficiaires de l'aide humanitaire, enfants, personnes déplacées.
- **Données sensibles** : plaintes pour exploitation et abus sexuels, violences, santé, handicap.
- **Collecte à grande échelle** : retours des communautés par SMS, WhatsApp et ligne d'écoute.
- **Usage innovant** : lecture de documents et classement des plaintes par intelligence
  artificielle.
- **Transferts hors de l'Union européenne** : prestataires d'IA et de SMS aux États-Unis et au
  Kenya ; serveur `[pays de l'hébergeur]`.

## 2. Description des traitements

Le détail (finalités, données, destinataires, durées) est dans le
[registre des traitements](registre-des-traitements.md), et les flux vers l'extérieur dans la
liste des [sous-traitants](sous-traitants.md). En résumé :

| Traitement | Données les plus sensibles | Qui y accède |
| --- | --- | --- |
| Plaintes et retours | Contact du plaignant, récit (violences, fraude, abus) | Responsables désignés pour les retours sensibles |
| Preuves des activités | Photos de personnes, listes de présence, position de la prise de vue | Équipe du projet ; originaux non floutés : responsables |
| Formulaires | Réponses des ménages, questions marquées « Donnée personnelle » | Responsables et chargés de suivi-évaluation |
| Listes de présence codées (personnes uniques) | Code pseudonymisé du participant, catégorie (femme, homme, fille, garçon), handicap ; jamais le nom | Responsables, chargés de suivi-évaluation et agents de terrain ; tableaux : nombres seulement |
| Comptes de l'équipe | E-mail, sessions, journal des actions | Administrateurs |

## 3. Nécessité et proportionnalité

- **Finalités déterminées** : redevabilité envers les communautés (CHS, PSEA) et preuves dues
  aux bailleurs. Aucune donnée n'est revendue, ni utilisée pour du profilage ou de la publicité.
- **Minimisation** : le contact d'un plaignant est facultatif ; les questions personnelles d'un
  formulaire sont exclues de la synthèse et de l'export simple ; les photos de
  personnes, contacts et réponses aux formulaires ne sont jamais envoyés à l'IA, ni les listes de
  présence, sauf celles qu'un membre charge pour préremplir une saisie (registre, section 12) ; les visages
  sont floutés dans les vignettes et les rapports ; les métadonnées des photos sont retirées.
- **Personnes uniques** : la liste de présence codée ne contient qu'un code remis par
  l'organisation (numéro de carte), sa catégorie et le handicap ; le serveur refuse les espaces,
  donc un nom et un prénom. La correspondance code ↔ personne reste hors de Trasséo (registre
  papier ou outil de l'organisation, à protéger). Les tableaux de bord n'affichent que des
  nombres, masqués sous 5 dans une vue restreinte. Le code reste une donnée personnelle
  (pseudonymisée) : il est effacé avec l'activité ou en modifiant la liste.
- **Carte des lieux** : positions arrondies à environ 1 km, nombre d'activités ou de réponses
  seulement, sans fond de carte externe (aucune position envoyée à un service tiers).
- **Lien de consultation pour un bailleur** : lecture seule de l'ITT (nombres agrégés), des
  rapports approuvés et, si coché, du budget ; aucune plainte, réponse, liste de présence ni
  donnée d'équipe. Créé par un administrateur ou un chef de projet, limité dans le temps,
  retirable, chaque consultation journalisée ; le rapport partagé doit lui-même respecter la
  minimisation (photos floutées et consenties).
- **Photos des formulaires et groupes répétés** : la photo est réduite, débarrassée de ses
  métadonnées (position GPS de l'appareil comprise) et les visages détectés sont floutés dans la
  vignette ; l'original avec visages n'est ouvert qu'aux rôles autorisés ou à l'agent qui l'a
  prise, chaque ouverture étant journalisée. Une case « les personnes visibles ont donné leur
  accord » est enregistrée avec la photo. Les fichiers sont effacés avec la réponse, le
  formulaire ou à la demande d'effacement. Les groupes répétés (membres d'un ménage) peuvent
  contenir des prénoms : marquer ces questions « Donnée personnelle » et préférer un code.
- **Cartes multicouches** : dessinées dans Trasséo sans fond de carte externe (aucune position
  envoyée à un service tiers). Réservées à l'administrateur, au chef de projet et au chargé
  MEAL ; positions des points arrondies à environ 100 m ou 1 km (au choix, 1 km pour des
  ménages) ; une zone sous le seuil de réponses choisi n'affiche pas sa valeur ; les points ne
  montrent que la catégorie, la zone et la date (jamais le nom ni les autres réponses). Les
  réponses rejetées sont exclues.
- **Durées limitées** : retours clôturés anonymisés après `[36]` mois, réponses personnelles des
  formulaires effacées après `[24]` mois (réglage de l'espace), SMS non rattachés effacés après
  30 jours, journal des consultations après 365 jours, purge automatique chaque nuit.
- **Réponses personnelles masquées** : dans la liste des réponses, les questions « Donnée
  personnelle » sont masquées par défaut ; les afficher est journalisé. Double authentification
  exigible par l'espace pour les rôles qui voient des données sensibles ; mots de passe courants
  refusés. Détail : [audit du 10 décembre 2026](audit-protection-2026-12.md).
- **Information des personnes** : accusé de réception par SMS avec la phrase d'information et
  le contact pour exercer ses droits ; consentement recueilli et tracé pour les photos.
  `[Affiches, messages radio ou séances communautaires prévus : à décrire]`.
- **Droits** : accès, rectification et effacement depuis la page *Données personnelles*,
  réponse sous un mois ; les effacements survivent à la restauration d'une sauvegarde.
- **Suivi des engagements des membres** : compteurs bruts (à temps, en retard), ni note ni
  classement ; visible par la personne et ses responsables seulement, consultations tracées,
  désactivable par l'administrateur. Les membres sont informés avant activation.
- **Sous-traitants** : contrat (DPA) et clauses contractuelles types pour chaque prestataire
  hors UE (voir [à compléter](a-completer.md)) ; chaque service externe peut être coupé.

## 4. Risques pour les personnes

Gravité et vraisemblance : 1 négligeable, 2 limitée, 3 importante, 4 maximale. Le risque
résiduel est évalué avec les mesures en place.

### Accès illégitime aux données

- **Impacts** : représailles contre un plaignant (abus sexuels, fraude d'un agent), stigmatisation,
  localisation de personnes menacées, exclusion de l'aide.
- **Sources** : agent ou partenaire malveillant, compte volé ou téléphone perdu, serveur ou
  sauvegarde compromis, prestataire, réquisition par une autorité.
- **Mesures** : cloisonnement des organisations dans la base (Row Level Security) ; rôles, et
  retours sensibles réservés aux responsables désignés ; contact chiffré en base, absent des
  listes et du cache hors ligne des téléphones ; double authentification, sessions révocables,
  connexions limitées ; journal des consultations (fiche d'un retour, originaux de photos,
  exports) ; HTTPS et HSTS ; sauvegardes chiffrées ; journaux et suivi des erreurs sans
  données personnelles ; changement de `SECRET_KEY` sans perte (`rotate_secret_key`) ;
  jetons d'accès API en lecture seule, sans aucune donnée personnelle (questions personnelles,
  photos, plaintes, noms et positions exactes exclus), révocables et journalisés.
- **Gravité** 4, **vraisemblance résiduelle** 2 : risque **à surveiller**. Il dépend surtout de
  l'hébergement (pays, accès physique) et de la discipline de l'équipe (double authentification
  des responsables, téléphones verrouillés).

### Modification non désirée des données

- **Impacts** : plainte classée à tort ou close sans réponse, preuve altérée, rapport faux
  envoyé à un bailleur.
- **Sources** : erreur de saisie, compte compromis, classement erroné par l'IA.
- **Mesures** : journal des actions ; la suggestion de l'IA est relue par une personne et une
  catégorie sensible reste toujours sensible ; validation des rapports ; délais de réponse
  suivis (3 jours pour un retour sensible).
- **Gravité** 3, **vraisemblance résiduelle** 1 : risque **acceptable**.

### Disparition des données

- **Impacts** : plainte perdue sans réponse, preuves dues au bailleur manquantes.
- **Sources** : panne ou perte du serveur, rançongiciel, suppression par erreur.
- **Mesures** : sauvegarde chiffrée chaque nuit gardée 14 jours, copie hors du serveur
  (`BACKUP_COPY_CMD`), test de restauration trimestriel, redémarrage automatique des services,
  envoi des preuves repris après une coupure.
- **Gravité** 3, **vraisemblance résiduelle** 2 : risque **acceptable** si la copie hors du
  serveur est configurée et la restauration testée ; **à traiter** sinon.

## 5. Plan d'action

| Action | Responsable | Échéance |
| --- | --- | --- |
| Choisir l'hébergeur et son pays ; si hors UE, documenter le transfert | `[nom]` | Avant la mise en service |
| Signer les DPA des sous-traitants actifs (voir [à compléter](a-completer.md)) | `[nom]` | Avant la mise en service |
| Choisir « Administrateurs, chefs de projet et chargés MEAL » dans *Données personnelles > Double authentification exigée pour* | Administrateur | Avant la mise en service |
| Fixer la conservation des réponses personnelles des formulaires (*Données personnelles*) | Administrateur | Avant la mise en service |
| Chiffrer le disque ou le stockage des fichiers (preuves, photos) | Exploitant | Avant la mise en service |
| Configurer `BACKUP_COPY_CMD` et tester une restauration | Exploitant | Avant la mise en service, puis chaque trimestre |
| Décider si l'IA est utilisée, espace par espace (page *Données personnelles*) | Administrateurs | Avant la mise en service |
| Former l'équipe : téléphones verrouillés, ne pas copier de contacts hors de l'application | `[nom]` | `[date]` |
| Informer les communautés (canaux, langue, droits) | `[nom]` | `[date]` |

## 6. Conclusion

`[À compléter par l'organisation : le traitement peut être mis en œuvre / doit être revu.]`
Si un risque élevé subsiste après ces mesures, l'autorité de contrôle
`[CNIL, APD… selon le pays du responsable]` doit être consultée avant la mise en service.
