# Registre des traitements

Éditeur et exploitant de la plateforme : LED Initiatives SARL, siège à Kinshasa `[adresse]`, bureau
avenue du Port n° 12, Complexe VISSO, Goma, République démocratique du Congo (RCCM
20-B-00343, Id. Nat. 01-932-N59916D), info@ledinitiatives.com.

Rôles : pour les traitements 1 à 6 menés dans un espace, l'organisation cliente est responsable
de traitement et LED Initiatives SARL son sous-traitant (accord de traitement des données en
annexe 1 du [contrat partenaire](../juridique/contrat-partenaire.md)). Pour les comptes,
l'abonnement et la facturation, LED Initiatives SARL est responsable de traitement.

Responsable de traitement (organisation cliente qui reprend ce registre) : `[nom de l'organisation, adresse]`.
Contact pour les droits des personnes : `[e-mail ou téléphone]`, repris dans l'accusé de
réception des SMS (page *Données personnelles*).
Délégué à la protection des données : `[nom, ou « non désigné »]`.

Mesures communes à tous les traitements : chaque organisation ne voit que ses données (Row
Level Security dans PostgreSQL), connexions chiffrées (HTTPS, HSTS), mots de passe hachés,
connexions limitées, double authentification, sessions révocables, journal des actions et des
consultations, sauvegardes chiffrées (AES-256) gardées 14 jours, effacements refaits après une
restauration. Les journaux techniques et le suivi des erreurs ne contiennent ni téléphone, ni
e-mail, ni contenu saisi.

## 1. Comptes des membres de l'équipe

- **Finalité** : accès à l'application, attribution des saisies et des validations.
- **Base légale** : exécution du contrat de travail ou de bénévolat ; intérêt légitime.
- **Personnes** : salariés, bénévoles, consultants de l'organisation.
- **Données** : nom, adresse e-mail, rôle, mot de passe haché, sessions (appareil, date).
- **Destinataires** : administrateurs de l'organisation.
- **Durée** : tant que la personne est membre. Un compte supprimé est anonymisé (nom et e-mail
  effacés) ; les sessions expirées sont effacées après 30 jours.

## 2. Plaintes et retours des communautés (redevabilité)

- **Finalité** : recevoir, traiter et répondre aux plaintes, suggestions et alertes ; suivre les
  engagements de redevabilité (CHS, PSEA).
- **Base légale** : intérêt légitime ; pour les alertes graves (exploitation et abus sexuels,
  fraude), protection des intérêts vitaux des personnes.
- **Personnes** : membres des communautés, participants, tiers cités.
- **Données** : description, contact (nom, téléphone), échanges SMS ou WhatsApp, lieu,
  catégorie. Données sensibles possibles (santé, violences).
- **Destinataires** : retours sensibles visibles seulement des responsables désignés. Le contact
  est chiffré en base, absent des listes et du cache hors ligne des téléphones ; il se lit sur
  la fiche du retour, et chaque ouverture est inscrite au journal. Le numéro des échanges SMS et
  WhatsApp est lui aussi chiffré en base (empreinte HMAC pour retrouver un échange).
- **WhatsApp, canal par défaut** : une personne qui écrit sur WhatsApp donne son accord pour la
  réponse ; un accord recueilli autrement (réunion, ligne d'écoute) est noté sur la fiche
  (case « accepte d'être contactée sur WhatsApp », avec la date). « STOP » retire l'accord : les
  messages suivants partent par SMS. Hors de la fenêtre de 24 h de WhatsApp, seul un modèle
  approuvé, qui ne contient que le nom de l'organisation et la référence, invite la personne à
  répondre ; le texte de l'équipe part après sa réponse. Meta (sous-traitant) reçoit le numéro
  et le texte des messages.
- **Tri par l'IA** (si l'IA est active pour l'espace) : le texte d'un retour reçu par SMS ou
  WhatsApp, et celui d'un retour classé avec le bouton « ✨ », part vers le fournisseur d'IA
  (sous-traitant) pour proposer un type, la sensibilité et l'urgence. Numéros de téléphone et
  adresses e-mail sont masqués avant l'envoi ; le contact n'est jamais envoyé. La proposition
  est gardée sur le retour et effacée avec lui ; la catégorie n'est changée que par une personne.
- **Tendances des retours** (à la demande d'un responsable ou d'un chargé MEAL) : les retours
  **non sensibles** de la période partent vers le fournisseur d'IA (référence, mois, type, canal,
  lieu, texte masqué ou résumé neutre du tri) pour en tirer des thèmes et des leçons proposées.
  Des retours sensibles, seul leur nombre par mois et par type est transmis. Le résultat est
  gardé avec la tâche ; une leçon n'est ajoutée que par une personne.
- **Durée** : `[36]` mois après la clôture (réglable), puis anonymisation automatique ; les SMS
  qu'aucun projet ne reconnaît sont effacés après 30 jours.
- **Information** : accusé de réception par SMS avec la phrase d'information et le contact.

- **« Demander au projet »** : la question part vers le fournisseur d'IA avec des chiffres
  agrégés calculés par l'application (activités, indicateurs, budget, **nombre** de retours par
  type et par mois) et les pages de documents du projet trouvées par la recherche. Ni texte de
  plainte, ni contact, ni liste de participants. Les échanges ne sont pas conservés.

## 3. Preuves des activités (photos, listes de présence, comptes rendus)

- **Finalité** : justifier les activités auprès des bailleurs, suivre les indicateurs.
- **Base légale** : intérêt légitime et obligations contractuelles envers les bailleurs ;
  consentement pour les photos de personnes identifiables.
- **Personnes** : participants, enfants (avec l'accord d'un tuteur), équipe.
- **Données** : photos (visages floutés dans les vignettes et les rapports), listes de
  présence, mode de recueil du consentement (oral, écrit, tuteur, communauté), date et position
  de la prise de vue (gardées en base, retirées du fichier).
- **Destinataires** : équipe du projet ; originaux non floutés réservés aux responsables, et
  chaque ouverture est journalisée. Les listes de présence ne sont pas envoyées à l'IA,
  sauf celles qu'un membre charge pour préremplir une saisie (section 12).
- **Durée** : durée du projet plus `[5]` ans (obligations des bailleurs), puis suppression du
  projet, qui efface aussi ses fichiers.

## 4. Formulaires de collecte (enquêtes, suivi post-distribution)

- **Finalité** : mesurer les résultats et la satisfaction.
- **Base légale** : intérêt légitime ; consentement du répondant à l'enquête.
- **Personnes** : ménages et participants enquêtés.
- **Données** : réponses ; les questions marquées « Donnée personnelle » (nom, téléphone,
  santé…) sont absentes de la synthèse et de l'export simple.
- **Destinataires** : responsables et chargés de suivi-évaluation ; tout export est journalisé.
- **Durée** : `[durée du projet plus 2 ans]`.
- **Conception avec l'IA** : le bouton « Proposer avec l'IA » n'envoie que la demande de la
  personne, le titre du projet, ses indicateurs et les TdR de l'activité choisie ; aucune réponse
  d'enquête. La proposition invite à collecter le moins possible de données personnelles et marque
  ces questions ; elle n'est enregistrée qu'après relecture.

## 5. Journal des actions et des consultations

- **Finalité** : sécurité, traçabilité, preuve en cas de contestation.
- **Base légale** : intérêt légitime, obligation de sécurité.
- **Données** : qui a fait ou consulté quoi, quand ; jamais le contenu consulté ni les termes
  d'une recherche de personne.
- **Durée** : consultations 365 jours ; actions tant que l'espace existe.

## 6. Rédaction de projets (option)

- **Finalité** : préparer des notes conceptuelles et des propositions de projet avec un agent IA.
- **Base légale** : intérêt légitime (recherche de financements de l'organisation).
- **Personnes** : membres de l'équipe qui rédigent ; aucune donnée de bénéficiaire n'est
  attendue dans un brouillon.
- **Données** : fiche du projet, idée de départ, textes des sections et leurs versions, auteur
  de chaque version. Les textes envoyés au fournisseur d'IA sont ceux du brouillon seulement
  (voir sous-traitants) ; le module ne lit ni plainte, ni contact, ni pièce.
- **Destinataires** : membres de l'espace, sauf agents de terrain.
- **Durée** : tant que le brouillon existe ; suppression par un administrateur ou un chef de
  projet. Après retrait de l'option, les brouillons restent consultables jusqu'à suppression.

## 7. Demandes de services de conseil (site public)

- **Finalité** : répondre aux demandes de devis ou d'information sur les services de conseil de
  l'éditeur (dispositif MEAL, rédaction de projets, évaluations, études d'impact,
  accompagnement au changement, formation).
- **Base légale** : mesures précontractuelles à la demande de la personne ; case de
  consentement obligatoire sur le formulaire.
- **Personnes** : visiteurs du site, sans compte.
- **Données** : nom, organisation, e-mail, téléphone et pays (facultatifs), service demandé,
  message, langue de la page.
- **Destinataires** : équipe de la plateforme (back-office, page *Demandes de services*) ; copie
  par e-mail à l'adresse SERVICES_CONTACT_EMAIL si SMTP est configuré.
- **Durée** : trois ans après la demande (purge nocturne) ; effacement plus tôt depuis le
  back-office, à la demande de la personne.

## 8. Notifications et rappels

- **Finalité** : prévenir les membres de l'équipe de ce qui attend une action (retour en retard
  ou sensible, activité sans TdR ou sans exécution, valeur d'indicateur ou rapport à rendre,
  document à valider).
- **Base légale** : intérêt légitime (organisation du travail) ; respect des délais de réponse
  aux plaignants.
- **Personnes** : membres de l'équipe destinataires.
- **Données** : références seulement (code du projet, référence du retour, intitulé de
  l'activité ou de l'indicateur, dates). Jamais le texte d'un retour ni le contact d'un
  plaignant. Un retour sensible n'est signalé qu'aux responsables et à la personne attribuée.
- **Destinataires** : la personne concernée ; e-mail (alertes, résumé du lundi) si elle l'a
  accepté dans *Mon compte* et si SMTP est configuré.
- **Durée** : 90 jours après lecture, un an au plus (purge nocturne).

## 9. Suivi des engagements des membres

- **Finalité** : organiser le travail et repérer qui a besoin d'appui (activités confiées
  terminées à temps ou en retard, valeurs d'indicateur saisies, retours attribués traités dans
  le délai, productions). Pas de sanction, pas de note globale, pas de classement, aucune
  décision automatique.
- **Base légale** : intérêt légitime de l'organisation (pilotage des projets), après
  information des membres.
- **Personnes** : membres de l'espace.
- **Données** : compteurs calculés à la lecture à partir des données des projets, sur 30 à
  365 jours ; rien n'est stocké en plus.
- **Destinataires** : la personne elle-même ; l'administrateur et le chef de projet pour les
  membres de leurs équipes. Chaque consultation de la fiche d'autrui est inscrite au journal
  (`commitments.viewed`).
- **Durée** : sans objet (aucune donnée propre) ; l'administrateur peut couper le suivi dans
  *Données personnelles*.
- **Information** : `[note d'information aux membres de l'équipe, à diffuser avant activation]`.

## 10. Discussion de groupe de l'organisation

- **Finalité** : échanges de travail entre les membres d'un espace, dans une conversation commune.
- **Base légale** : intérêt légitime de l'organisation (coordination des équipes).
- **Personnes** : membres de l'espace ; toute personne qu'un message citerait. L'écran rappelle de
  ne pas y écrire le nom ni le contact d'un plaignant ou d'un bénéficiaire.
- **Données** : auteur, date et texte des messages ; pour chaque membre, date du dernier message lu
  (sert à compter ses non lus, jamais montrée aux autres).
- **Destinataires** : les membres actifs de l'espace. Un membre cité avec « @ » reçoit une alerte
  qui dit qui l'a cité, sans le texte du message. Rien n'est transmis aux fournisseurs d'IA.
- **Durée** : 12 mois (réglable dans *Données personnelles*, 0 = jamais), puis suppression chaque
  nuit. L'auteur et l'administrateur suppriment un message à tout moment ; le retrait par un
  administrateur est inscrit au journal, sans le texte.
- **Droits** : les messages figurent dans « Demande d'une personne » (copie et effacement).

## 11. Enregistrements audio des activités

- **Finalité** : garder la trace d'une réunion, d'un atelier ou d'un entretien lié à une activité,
  le transcrire et en tirer, sur demande, une analyse reprise dans les rapports.
- **Base légale** : consentement des personnes enregistrées, confirmé par la personne qui dépose
  l'enregistrement (case obligatoire) ; intérêt légitime de l'organisation pour le suivi.
- **Personnes** : participants aux activités, membres de l'équipe.
- **Données** : la voix (fichier audio), la transcription horodatée, sa correction éventuelle,
  l'analyse proposée, l'auteur et la date du dépôt.
- **Destinataires** : les membres qui voient le projet. La transcription se fait sur le serveur de
  Trasséo (Whisper) : l'audio n'est jamais envoyé à un fournisseur d'IA. Seul le texte de la
  transcription, numéros de téléphone et adresses e-mail masqués, est envoyé au fournisseur d'IA
  quand un membre demande l'analyse ; la consigne interdit de citer des noms dans l'analyse.
- **Pièces audio d'une exécution** : elles sont transcrites sur le serveur quand le rapport narratif
  est demandé, seulement si le consentement des personnes enregistrées est indiqué. Le texte, sans
  numéros ni adresses e-mail, est transmis à l'assistant avec les autres sources du rapport.
- **Durée** : l'audio peut être effacé dès que le compte rendu est validé (proposé par défaut au
  moment de valider) ; la transcription et le compte rendu sont gardés le temps du projet. Les
  sauvegardes chiffrées contiennent l'audio effacé jusqu'à leur rotation. Dans l'application
  mobile, un enregistrement pas encore envoyé est chiffré sur le téléphone, puis effacé une fois
  reçu par le serveur. La personne qui a déposé l'enregistrement, ou un responsable, le supprime avec sa transcription et son analyse à tout moment (inscrit au journal).

## 12. Lecture des documents de preuve par Trasséo

- **Finalité** : proposer la saisie d'une exécution et des valeurs d'indicateurs à partir des
  documents déposés comme preuves, à la demande de la personne qui saisit.
- **Base légale** : intérêt légitime de l'organisation pour le suivi de ses activités.
- **Personnes** : participants cités dans les documents (listes de présence, comptes rendus),
  membres de l'équipe.
- **Données** : le texte des documents et l'image des pages scannées ou photographiées, qui peuvent
  contenir des noms et des signatures ; la proposition obtenue, avec les passages cités.
- **Destinataires** : le fournisseur d'IA reçoit le texte, numéros de téléphone et adresses e-mail
  masqués, et l'image des pages scannées, où rien n'est masqué. L'écran invite à ne pas déposer de
  document confidentiel ou médical ; la consigne interdit de citer des noms dans la proposition.
- **Durée** : la copie envoyée à l'analyse est effacée dès la fin de la lecture. La proposition reste
  dans l'historique des tâches ; les documents joints comme preuves suivent la durée du projet.

La synthèse orale du déroulement d'une activité est un enregistrement audio de l'activité
(section 11), sans analyse automatique. À la demande de la personne, son texte ou ses notes,
numéros de téléphone et adresses e-mail masqués, sont envoyés au fournisseur d'IA pour proposer un
rapport de déroulement sans noms de personnes ; ces notes restent dans l'historique des tâches.

## Exercice des droits

Accès, rectification, effacement : page *Données personnelles*, « Demande d'une personne »
(recherche par nom, numéro ou e-mail, copie JSON, effacement motivé). Réponse sous un mois.

## Alertes des utilisateurs sur WhatsApp ou par SMS

- **Finalité** : prévenir sans attendre un utilisateur d'une alerte (retour sensible, délai de
  réponse dépassé).
- **Base légale** : consentement (case cochée par la personne dans Mon compte, date gardée),
  retirable à tout moment en décochant la case.
- **Données** : numéro de téléphone (chiffré en base), texte de l'alerte (références : code du
  projet, référence du retour, dates ; jamais le texte d'une plainte ni un contact).
- **Destinataires** : Meta (WhatsApp) ou le prestataire SMS ; repli par e-mail.
- **Durée** : le numéro est gardé tant que le compte existe ; effacé à la suppression du compte.


## Avis d'experts publiés sur le site public

- **Finalité** : montrer sur l'accueil l'avis de praticiens sur l'application (nom, fonction,
  organisation, citation, photo facultative).
- **Base légale** : consentement écrit de la personne, à garder par l'éditeur ; le back-office
  refuse de publier un avis sans la case « accord écrit » cochée.
- **Personnes** : experts qui ont accepté de donner leur avis.
- **Données** : nom, fonction, organisation, citation en français et en anglais, photo
  (réencodée en PNG, sans métadonnées).
- **Destinataires** : tout visiteur du site public, une fois l'avis publié.
- **Durée** : jusqu'au retrait de l'accord ; l'avis est alors supprimé dans *Back-office >
  Site public* (suppression définitive, photo comprise).

## Application mobile des agents (Trasséo Agent)

- **Finalité** : saisir sur le terrain sans réseau et être prévenu d'une tâche, d'un rappel, d'un
  commentaire ou d'un message.
- **Base légale** : la même que pour les données saisies ; consentement pour les notifications
  (demandées par le téléphone, à couper dans *Moi*).
- **Données sur le téléphone** : saisies en attente et projets téléchargés, chiffrés avec une clé
  gardée dans le coffre du téléphone ; ni plainte reçue, ni photo déjà envoyée. Une plainte saisie
  sans réseau disparaît du téléphone dès qu'elle est envoyée.
- **Données sur le serveur** : adresse d'envoi du téléphone, liée à sa session.
- **Destinataires** : Google (Android) ou Apple (iPhone) pour les notifications, sans aucun texte
  écrit par une personne.
- **Durée** : sur le téléphone, 30 jours au plus pour les données lues, tout est effacé à la
  déconnexion ; la session se ferme après 30 jours sans usage. Téléphone perdu : un administrateur
  ferme l'application à distance dans *Organisation > Équipe*, et l'adresse d'envoi ne sert plus.

## Signalements dans la discussion de groupe

- **Finalité** : retirer les propos blessants ou les données personnelles ; ne plus voir les
  messages d'un collègue.
- **Base légale** : intérêt légitime (sécurité des membres).
- **Données** : message signalé, motif, personne qui signale ; personnes bloquées par un membre.
- **Destinataires** : les administrateurs voient le message et le motif, pas qui l'a signalé. Une
  personne bloquée n'en est pas informée.
- **Durée** : jusqu'à la décision de l'administrateur, ou l'effacement du message.
