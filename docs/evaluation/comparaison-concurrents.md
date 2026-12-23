# Trasséo face à ActivityInfo, TolaData, LogAlto et DevResults

*Étude comparative du 10 décembre 2026, sur `main` après la PR #111 (commit `f840345`). Demandée par Serge : « compare Trasséo à ActivityInfo, TolaData, LogAlto ou DevResults ». Rapport seulement : aucune modification de code ; les améliorations proposées attendent son « go ».*

## Suivi des décisions

* **10 décembre 2026, « applique ces recommandations » de Serge** : les recommandations sont appliquées une par une, chacune dans sa PR.
* **C1 appliquée** : onglet Rapports > « Partager avec le bailleur ou un partenaire » (administrateur, chef de projet). Le lien (30, 90, 180 ou 365 jours) ouvre sans compte `/partage/<jeton>` : fiche du projet, ITT par mois, trimestre ou année avec export Excel, rapports périodiques approuvés en PDF et, si coché, budget par activité. Jamais de plaintes, de réponses ni de données personnelles. Jeton montré une seule fois (empreinte seule en base), lien retirable, consultations comptées et inscrites au journal, essais de jetons limités par adresse IP, page non indexée. Migration 0064. Les données de la démonstration ventilent désormais les indicateurs comme une vraie saisie (total + femmes / hommes).
* **C2 appliquée** : deux nouveaux types de question. **Groupe répété** (membres d'un ménage, articles d'un kit…) : jusqu'à 30 questions par entrée, nombre d'entrées minimum et maximum, conditions entre questions de l'entrée, une feuille Excel par groupe à l'export (une ligne par entrée), synthèse du nombre total d'entrées. **Photo** : prise avec l'appareil ou choisie, réduite et nettoyée de ses métadonnées sur le téléphone, envoyée avant la réponse (aussi depuis la file hors ligne), visages floutés dans la vignette, accord des personnes visibles enregistré, original réservé aux rôles autorisés. L'import XLSForm/Kobo reprend désormais `begin_repeat` et les questions `image`. Migration 0065.
* **10 décembre 2026, demande de Serge : carte multicouche « type Deneb / Power BI » alimentée directement par les données collectées.** Onglet **Cartes** du projet : limites des zones importées une fois par l'organisation (GeoJSON en WGS 84, par exemple COD-AB de HDX ; simplifiées à l'import), couche de **zones colorées** par une valeur calculée sur les réponses d'un formulaire (nombre de réponses, somme ou moyenne d'une question chiffrée, pourcentage d'une réponse ; rattachement par la position, une question GPS ou une question qui donne le nom de la zone, accents ignorés ; 2 à 7 classes calculées ou seuils fixés), jusqu'à 4 **couches de points** colorés et formés selon une question à choix, **filtres** (période, jusqu'à 4 questions à choix, clic sur une zone), légende cliquable, info-bulles, zoom et déplacement, tableau des zones, image PNG. Aucun fond de carte externe ; positions arrondies (100 m ou 1 km), valeur masquée sous un seuil de réponses. La démonstration montre « Sites d'accueil : risque d'expulsion et état des sites » (projet PRO-UV-07, contours fictifs). Migration 0066.
* **10 décembre 2026, « renforcer la protection des données »** : audit dans [`docs/rgpd/audit-protection-2026-12.md`](../rgpd/audit-protection-2026-12.md). Corrigé : réponses personnelles masquées par défaut (affichage journalisé), durée de conservation des réponses personnelles des formulaires, double authentification exigible pour les rôles sensibles ou tous les membres, mots de passe courants refusés. Migration 0067. Restent hors code : chiffrement des fichiers au repos, copie des sauvegardes, hébergeur et contrats.
* **C5 appliquée** : Organisation > **Accès API** (formule Institution, choix de Serge du 10 décembre 2026). L'administrateur crée des jetons de lecture (`trs_…`, montrés une fois, empreinte seule gardée, durée, projets couverts, réponses incluses ou non, retrait à tout moment, usage journalisé). Tables JSON au format attendu par Power BI (`{"value": [...]}`) ou CSV pour Excel : projets, indicateurs, ITT par période en format long, valeurs ventilées, formulaires, réponses. Les données personnelles ne sortent jamais par ces flux : questions personnelles, photos, plaintes, noms et positions exactes restent exclus. Guide : [`docs/api/power-bi.md`](../api/power-bi.md). Migration 0068. Réservé à la formule Institution (demande de Serge, 10 décembre 2026).
* **C6 appliquée** : onglet Indicateurs du projet > **« Choisir dans la bibliothèque »**. On y trouve 42 indicateurs standards répartis en 11 secteurs : Sphère 2018 avec ses seuils de référence, ODD, Norme humanitaire fondamentale, PAM (SCA, rCSI) et indicateurs d'usage courant des clusters. On peut chercher sans accents et filtrer par secteur ; les intitulés existent en français et en anglais. « Utiliser » remplit le formulaire d'ajout : code commun, unité, calcul de l'atteint, sens attendu, désagrégations, définition et seuil. Chaque indicateur affiche le nombre de projets qui le suivent déjà. « Garder dans la bibliothèque » ajoute un indicateur du projet à la bibliothèque de l'organisation, que le chef de projet, le chargé MEAL ou l'administrateur peut aussi compléter. Le code commun prépare l'agrégation du portefeuille (C8). Migration 0069.
* **C8 appliquée** : tableau de bord de l'organisation > **Indicateurs communs**. Un même code commun suivi dans des unités différentes s'additionne après conversion (tonnes, kilogrammes et grammes ; litres et mètres cubes ; mètres et kilomètres ; mètres carrés et hectares) ; les monnaies ne sont pas converties. Les indicateurs en pourcentage sont recalculés sur l'ensemble des numérateurs et dénominateurs, avec une cible moyenne. Les ventilations (sexe, âge, province…) sont additionnées d'un projet à l'autre, sans tenir compte des majuscules ni des accents. « Comparer les projets » montre la cible, le réalisé, le taux et l'état de chaque projet ; l'export Excel reprend cette comparaison. La démonstration relie « Enseignants formés » dans deux projets sous EDU-ENSEIGN. Pas de migration.
* **C7 appliquée** : tableau de bord de l'organisation > **« Tableau 5W (clusters) »** et **« Export IATI »**. Le 5W compte une ligne par projet, activité, lieu et mois. On y trouve l'organisation, les partenaires, le bailleur et le secteur, déduit des indicateurs repris de la bibliothèque. S'y ajoutent les zones et le lieu, la position arrondie à environ 1 km, les séances et les personnes par catégorie, additionnées : aucune ligne ne décrit une personne. L'IATI 2.03 donne, par projet : identifiant, organisations, statut, dates, pays, budget découpé par année civile, dépenses en une transaction par mois, ainsi que les résultats et indicateurs (base, cibles, réalisés par période). L'identifiant IATI de l'organisation est demandé au moment de l'export. Chaque export est inscrit au journal. Pas de migration.
* **C3 et C14** : page publique « Sécurité et hébergement » (`/securite`), PR #124 **en attente de la validation de Serge** (texte public) et de quatre valeurs : hébergeur et pays, disponibilité visée, délai de restauration, fournisseur SMTP. L'option « sans IA » (C14) existait déjà (Organisation > Données personnelles) ; la page l'annonce.
* **C11 appliquée** (PR #125) : chaque question d'un formulaire peut être traduite (libellé, aide, choix) en français, anglais, swahili, lingala ou portugais, via le bouton **« Traductions »**. À la saisie, l'enquêteur choisit la langue du questionnaire. Les réponses gardent les choix d'origine, si bien que synthèse, exports, indicateurs et cartes ne changent pas. L'import XLSForm/Kobo reprend les colonnes `label::Langue`. Les écrans des agents de terrain (connexion, Ma journée, Mes saisies, saisie) existent en swahili, lingala et portugais ; le reste s'affiche en français (en anglais pour le portugais). Traductions à faire relire par des locuteurs. Pas de migration.
* **C10 appliquée** : serveur MCP en lecture seule à l'adresse `/api/v1/mcp`, ouvert avec un jeton « Accès API » (formule Institution). Il propose six outils : projets, indicateurs, ITT par période, valeurs saisies, formulaires et, si le jeton les inclut, réponses anonymisées. Les règles de protection sont celles de Power BI. L'encadré « Connecter un assistant IA (MCP) » de la page Accès API donne l'adresse et la configuration pour Claude Code et Claude Desktop. Guide : `docs/api/mcp.md`. Pas de migration.
* **C12 appliquée pour la connexion unique** (formule Institution) : l'onglet Organisation > **« Connexion unique »** permet de déclarer l'annuaire de l'organisation en OpenID Connect (Microsoft Entra ID, Google Workspace, Okta, Keycloak…), avec émetteur, identifiant et secret chiffré, et les domaines de messagerie couverts. Chaque domaine est prouvé par un enregistrement DNS TXT `_trasseo.<domaine>` ; les messageries publiques sont refusées et un domaine ne sert qu'à un seul espace. Sur la page de connexion, « Continuer avec l'annuaire de mon organisation » mène à l'annuaire, qui renvoie une adresse vérifiée. La personne entre si elle est membre de l'espace ; sinon, en option, son compte est créé avec un rôle choisi. Autre option : imposer l'annuaire, ce qui refuse le mot de passe aux membres de ces domaines, sauf aux administrateurs qui le gardent en secours. Migration 0070. **Instance dédiée** : pas de code. C'est une offre (déploiement Docker propre au client), dont le texte commercial et le prix restent à valider par Serge.
* **C9 prêt, en attente du compte marchand** : paiement mobile money en ligne par pawaPay (API v2), pour M-Pesa, Airtel Money et Orange Money en RDC. Dans Abonnement > Mobile money, on choisit l'opérateur et le numéro ; la demande arrive sur le téléphone et la page se met à jour à la confirmation. L'état n'est jamais lu dans la notification reçue : Trasséo le redemande à pawaPay avant d'encaisser. Ce paiement reste inactif tant que `PAWAPAY_API_TOKEN` est vide ; d'ici là, le mobile money continue d'être annoncé puis confirmé à la main. Le choix du prestataire a été demandé à Serge (pawaPay recommandé). Il faudra ensuite ouvrir le compte marchand, puis déclarer l'adresse de notification `/api/v1/billing/pawapay/callback`. Pas de migration.
* **C9, prestataire choisi : FlexPay (RDC)** (décision de Serge, 10 décembre 2026) : FlexPay devient le prestataire par défaut (`MOBILE_MONEY_PROVIDER=flexpay`, `FLEXPAY_TOKEN`, `FLEXPAY_MERCHANT`) ; pawaPay reste disponible. Paiement demandé par `paymentService` (type 1, mobile money), état toujours redemandé à FlexPay (`/check/{orderNumber}`) à la notification `<PUBLIC_URL>/api/v1/billing/flexpay/callback` comme à la vérification. Adresses de l'API à confirmer avec FlexPay à l'ouverture du compte marchand ; jamais actif sur la démonstration.
* **C13 prêt, en attente du compte Google Play** : application Android « Trasséo » (paquet `com.ledinitiatives.trasseo`), une Trusted Web Activity qui ouvre l'application web en plein écran depuis une icône du téléphone : mêmes formulaires hors connexion, photos et GPS, et chaque mise à jour du site arrive sans republier l'application. `android/twa-manifest.json` la décrit ; GitHub > Actions > Android construit à la demande le `.aab` pour Google Play et un `.apk` d'essai, signés avec la clé gardée dans les secrets du dépôt. L'API sert `/.well-known/assetlinks.json` à partir de `ANDROID_PACKAGE` et `ANDROID_SHA256_FINGERPRINTS`. Reste à LED Initiatives : compte Play Console (25 $), clé de signature, fiche Play ; étapes dans `docs/android/guide.md`. Au passage, `docker-compose.yml` transmet maintenant `PAWAPAY_API_TOKEN` à l'API (oublié dans C9 ; jamais à la démonstration).
* **C13 remplacée** (décision de Serge, 23 décembre 2026) : une vraie application mobile des agents, « Trasséo Agent », pour Android et iPhone, prend la place de l'application Android qui ouvrait le site. Guide de publication : `docs/mobile/guide.md`.
* **C4 outillée, en attente des pilotes** : Back-office > Site public > « Études de cas » (organisation, logo, défi, ce qu'elle a fait avec Trasséo, 4 résultats chiffrés avant / après, citation, en français et en anglais), publiables seulement avec l'accord écrit de l'organisation. Page `/etudes-de-cas`, lien du pied de page et « Lire leur étude de cas » sous les logos de l'accueil, visibles seulement dès la première étude publiée. Côté client, Organisation > Abonnement > « Bilan d'utilisation » (administrateur) : chiffres mesurés dans l'espace sur 3 à 24 mois (valeurs saisies, réponses, rapports approuvés, délai médian fin de période → approbation ou envoi au bailleur, plaintes répondues et délai de réponse), à copier ; rien n'est transmis sans l'organisation. Protocole d'entretien avant / après et modèle d'accord écrit : `docs/marketing/etudes-de-cas/protocole-mesure.md`. Migration 0071. Reste : recruter les trois pilotes (UCBC, LEDINX, une ONG de cluster) et valider les textes publics de la page.

## 1. En bref

* **Trasséo n'a pas d'équivalent direct.** Les quatre outils sont d'abord des **bases de suivi d'indicateurs** (ActivityInfo, TolaData) ou des **plateformes de portefeuille pour grands programmes** (LogAlto, DevResults). Aucun ne réunit, comme Trasséo, cadre logique, ITT, collecte hors ligne, mécanisme de plaintes, planning et timesheet de l'équipe, rapports bailleurs et rédaction proposée par Trasséo IA, en français, pour moins de 60 $ par mois pour 15 personnes.
* **Le prix est l'argument le plus fort.** Pour une équipe de 10 personnes pendant un an : Trasséo Équipe **590 $**, TolaData (tarif ONG, 10 utilisateurs) **2 388 €**, ActivityInfo Programme **3 700 €**, LogAlto clé en main (10 utilisateurs, anglais seulement, sans module de rapports) **6 000 $**, DevResults **61 800 $** la première année (installation comprise).
* **Les concurrents sont plus mûrs sur quatre points** que les bailleurs et les agences regardent : **références** (ONU, Banque mondiale, gouvernement américain, clusters humanitaires), **ouverture** (API publique, Power BI, export IATI, authentification unique), **partage avec les partenaires et bailleurs** (accès en lecture, comptes partenaires) et **collecte avancée** (groupes répétés, photos, codes-barres, application mobile native).
* **La bonne cible n'a pas changé** : ONG nationales, bureaux pays et consortiums d'Afrique francophone qui travaillent aujourd'hui dans Excel, Word et WhatsApp. DevResults et les formules « configurées » de LogAlto ne visent pas ce marché ; les vrais concurrents sur le terrain sont **ActivityInfo** (très présent dans les clusters en RDC) et, à moindre degré, **TolaData** et **KoboToolbox + Excel**.
* **Recommandations prioritaires** (section 8) : lien de consultation pour les bailleurs, groupes répétés et photos dans les formulaires, API de lecture et connecteur Power BI, page « Sécurité et hébergement » avec engagement de service, et trois projets pilotes transformés en références.

## 2. Méthode

* **Trasséo** : lecture du code sur `main` (`backend/app/services/billing.py` pour les formules et limites, `backend/app/models/` pour le cadre logique, les indicateurs, l'exécution, la redevabilité et le budget, `backend/app/services/kobo.py`, `xlsform.py`, `donor_formats.py`, `periodic.py`, `frontend/vite.config.ts` pour le mode hors ligne, `frontend/src/features/projects/`) et des évaluations précédentes (`docs/evaluation/suivi-collecte-tableaux-rapports.md`, `docs/evaluation/roles-et-droits.md`, `docs/ia/evaluation-et-propositions.md`).
* **Concurrents** : pages publiques consultées le 10 décembre 2026 (tarifs, fonctionnalités, FAQ, centres d'aide, annonces), complétées par Capterra. Les sources sont listées en section 10. Ce qui n'est **pas indiqué publiquement** est noté comme tel : cela ne veut pas dire que la fonction n'existe pas.
* Aucun compte d'essai n'a été ouvert chez les concurrents ; une démonstration de chacun (30 jours d'essai chez ActivityInfo et TolaData, essai d'un utilisateur chez LogAlto) permettrait de confirmer les points incertains.

## 3. Les cinq outils en une ligne

| Outil | Éditeur et origine | Ce que c'est | Clients types |
|---|---|---|---|
| **Trasséo** | LED Initiatives SARL (RDC) | Application MEAL tout-en-un : projet, cadre logique, ITT, collecte, plaintes, équipe, rapports, rédaction proposée par Trasséo IA | ONG nationales et internationales, bureaux pays, consultants, en Afrique francophone |
| **ActivityInfo** | BeDataDriven (Pays-Bas) | Base de données configurable pour le suivi de programmes et la gestion de cas, avec application mobile hors ligne | Clusters humanitaires, agences ONU (accord-cadre avec le HCR), ONG internationales |
| **TolaData** | TolaData (Allemagne) | Gestion des résultats et des indicateurs, agrégation de portefeuille, tableaux de bord partagés | ONG, fondations, bailleurs, cabinets de conseil, RSE |
| **LogAlto** | LogAlto (Canada) | Plateforme de suivi-évaluation : cadres logiques de projet et global, collecte mobile, tableaux de bord, rapports avec validation | ONG locales (offre clé en main) à grandes ONG internationales (offres configurées) |
| **DevResults** | DevResults (États-Unis) | Plateforme de gestion de portefeuilles de développement, configurée par l'éditeur, utilisateurs illimités | Agences américaines, Banque mondiale, organisations ONU, grands programmes (de 5 à plus de 100 M$) |

## 4. Prix publics (décembre 2026)

| Outil | Entrée de gamme | Formule « équipe » | Grande organisation | Essai, remise |
|---|---|---|---|---|
| **Trasséo** | Solo **12 $/mois** ou 120 $/an (1 personne, 3 projets) | Équipe **59 $/mois** ou 590 $/an (15 membres, 15 projets) | Institution **249 $/mois** ou 2 490 $/an (illimité, WhatsApp/SMS, serveur de messagerie de l'organisation) | 14 jours d'essai ; option Rédaction ProDoc (prix proposé 29 $/mois, à valider) |
| **ActivityInfo** | Solo **545 €/an** (1 utilisateur complet, 1 base) | Programme **3 700 €/an** (5 utilisateurs complets + 15 basiques ; +75 €/an par complet, +55 €/an par basique) | Accord d'entreprise sur devis (250 utilisateurs minimum) ; serveur auto-hébergé au prix Programme | 30 jours d'essai ; pas de remise ONG affichée ; programme d'urgence |
| **TolaData** | Lite **69 €/mois** (2 utilisateurs) ; tarif ONG Starter **49 €/mois** (2 utilisateurs, 5 projets) | ONG Small 109 €/mois (5 utilisateurs) ; ONG Medium **199 €/mois** (10 utilisateurs) ; Essential 499 €/mois (20 utilisateurs) | Custom dès 899 €/mois (40+ utilisateurs) ; SSO et export IATI en option | 30 jours d'essai ; tarif ONG environ moitié prix ; engagement 12 mois |
| **LogAlto** | Clé en main **50 $/mois** (1 utilisateur) | Clé en main **500 $/mois** (10 utilisateurs), 1 000 $/mois (50) | Configurée **20 000 $ d'installation + 20 000 à 35 000 $/an** ; Plus 30 000 $ + 25 000 à 40 000 $/an | Essai sur l'offre 1 utilisateur ; offre clé en main en **anglais seulement** et **sans module de planification et de rapports** |
| **DevResults** | Programme jusqu'à 5 M$ : **33 800 $ d'installation + 28 000 $/an** | Jusqu'à 25 M$ : 57 000 $ + 49 000 $/an | Jusqu'à 100 M$ : 103 400 $ + 91 000 $/an ; au-delà sur devis | Utilisateurs illimités ; formation en sus (5 000 à 15 000 $) |

### Coût annuel pour une même équipe

Hypothèse : une ONG nationale, 10 personnes, 8 projets, une année.

| Outil | Formule retenue | Coût de la première année |
|---|---|---|
| **Trasséo** | Équipe, annuel (+ option ProDoc à 290 $ si prise) | **590 $** (880 $ avec ProDoc) |
| **TolaData** | ONG Medium | **2 388 €** |
| **ActivityInfo** | Programme (5 complets + 15 basiques) | **3 700 €** |
| **LogAlto** | Clé en main, jusqu'à 10 utilisateurs | **6 000 $** (anglais seulement, sans rapports) |
| **DevResults** | Programme jusqu'à 5 M$ | **61 800 $** |

Trasséo coûte donc **4 à 7 fois moins** que les deux concurrents directs pour ce profil. L'écart justifie de **ne pas baisser les prix** : il laisse de la marge pour passer Solo à 15 $ (proposition du business plan) sans perdre l'avantage.

## 5. Grille comparative par critère

Légende : ● complet · ◐ partiel ou par intégration · ○ absent · ? non indiqué publiquement.

### 5.1 Conception du projet et suivi des indicateurs

| Critère | Trasséo | ActivityInfo | TolaData | LogAlto | DevResults |
|---|---|---|---|---|---|
| Cadre logique (impact, effet, produit, activité) | ● | ◐ à configurer en base | ● cadre de résultats | ● par projet et global | ● configurable |
| Extraction du cadre logique depuis le document de projet | ● proposée par Trasséo IA | ○ | ○ | ○ | ○ |
| Fiche de référence de l'indicateur (PIRS) | ● | ◐ à configurer | ● | ? | ● guide des indicateurs |
| ITT par période (cible, réalisé, écart, état) | ● mois, trimestre, année, export Excel | ◐ tableaux croisés | ● | ● | ● |
| Désagrégation contrôlée (somme = total) | ● | ● | ◐ une seule ventilation agrégée à la fois (avis Capterra) | ? | ● |
| Pourcentage calculé, moyenne, sens « baisse attendue » | ● | ● formules | ? | ? | ● |
| Calcul d'un indicateur depuis un formulaire | ● | ● | ● depuis tables importées | ● | ● |
| Indicateurs communs du portefeuille | ◐ code commun, total si même unité | ● | ● bibliothèque mondiale d'indicateurs + agrégation | ● cadre logique global | ● |
| Verrouillage des valeurs déjà rapportées | ● | ◐ par droits | ● approbation des données (Custom) | ? | ? |

### 5.2 Collecte de données

| Critère | Trasséo | ActivityInfo | TolaData | LogAlto | DevResults |
|---|---|---|---|---|---|
| Formulaires propres | ● 10 types, conditions, bornes, GPS, versions | ● | ○ (import de tables, Google Forms) | ● | ○ |
| Hors ligne | ● application web installable (PWA), file d'envoi sans doublon | ● application mobile, synchronisation dans les deux sens | ○ par Kobo / ODK | ◐ application mobile (hors ligne non précisé sur la page consultée) | ○ par Kobo / SurveyCTO |
| Groupes répétés, photos | ○ (photos seulement comme preuves d'activité) | ● photos, signatures, codes-barres, listes en cascade | — | ? | — |
| Import XLSForm | ● | ● | — | ? | — |
| Connexion KoboToolbox | ● import du formulaire + réponses | ○ | ● intégration officielle | ◐ « possible avec du travail d'intégration » | ● directe (Kobo, SurveyCTO) |
| Revue des réponses (validée, rejetée, doublons) | ● | ● revue en temps réel | ◐ approbation des données (Custom) | ? | ? |
| Proposition de formulaire par l'IA | ● | ○ | ○ | ○ | ○ |

### 5.3 Redevabilité envers les communautés

| Critère | Trasséo | ActivityInfo | TolaData | LogAlto | DevResults |
|---|---|---|---|---|---|
| Registre des plaintes et retours | ● module dédié (canaux, catégories, délais, anonymat, cas sensibles) | ◐ gestion de cas configurable | ○ | ○ | ○ |
| Réception par SMS / WhatsApp | ● (formule Institution) | ○ | ○ | ○ | ○ |
| Tri des retours et alerte des cas sensibles | ● proposé par Trasséo IA, rappel des cas sensibles 100 % sur le jeu d'évaluation | ○ | ○ | ○ | ○ |
| Tendances des plaintes | ● | ◐ tableaux | ○ | ○ | ○ |

C'est la **différence la plus nette** de Trasséo : aucun des quatre n'offre un mécanisme de plaintes prêt à l'emploi, alors que les bailleurs (ECHO, BHA, FCDO, agences ONU) l'exigent.

### 5.4 Équipe, exécution et budget

| Critère | Trasséo | ActivityInfo | TolaData | LogAlto | DevResults |
|---|---|---|---|---|---|
| Chronogramme, planning des activités | ● | ○ | ● Gantt | ● Gantt, jalons | ● jalons, calendriers |
| Tâches, attribution, « Ma journée », commentaires @ | ● | ○ | ◐ discussions | ○ | ○ |
| Planning hebdomadaire/mensuel proposé et envoyé par e-mail | ● | ○ | ○ | ○ | ○ |
| Timesheet mensuel par agent (PDF signé, Excel) | ● | ○ | ○ | ○ | ○ |
| Liste de présence codée, personnes uniques | ● | ● gestion de cas | ○ | ? | ● « count unique » |
| Budget, dépenses, multi-devises | ● | ◐ à configurer | ● | ? | ◐ devises et taux |

### 5.5 Tableaux de bord, rapports et rédaction

| Critère | Trasséo | ActivityInfo | TolaData | LogAlto | DevResults |
|---|---|---|---|---|---|
| Tableau de bord projet et organisation | ● | ● | ● (création longue selon les avis) | ● utilisateur, projet, global | ● |
| Carte | ◐ points arrondis, sans fond de carte | ● | ? | ● | ● |
| Rapports périodiques calculés depuis les données | ● mensuel, trimestriel, annuel, bailleur | ◐ rapports à construire | ● | ● (offres configurées) | ● modèles d'export |
| Circuit revue MEAL → approbation → envoi au bailleur | ● avec échéances et rappels | ◐ | ● (Custom) | ● validation personnalisable | ● workflows |
| Formats bailleurs prêts (UE, ONU, IPTT) | ● | ○ | ◐ IATI | ? | ◐ IATI |
| Rédaction proposée par l'IA (rapports, TdR) | ● 11 usages, apprend des TdR de l'organisation | ○ (serveur MCP pour assistants externes, août 2026) | ◐ en déploiement limité (rapport, analyse, base documentaire ; option payante) | ○ | ○ |
| Rédaction de projets (ProDoc) | ● option | ○ | ○ | ○ | ○ |
| « Demander au projet » (questions en langage courant) | ● | ◐ via assistant externe connecté | ◐ en déploiement | ○ | ○ |
| Partage en lecture avec bailleur ou partenaire | ○ (à décider) | ● comptes partenaires | ● tableaux partagés à l'extérieur | ◐ formulaires partagés | ● utilisateurs illimités, bailleurs compris |

### 5.6 Ouverture, sécurité, langues et accès au marché

| Critère | Trasséo | ActivityInfo | TolaData | LogAlto | DevResults |
|---|---|---|---|---|---|
| API publique | ○ | ● | ● | ? | ● |
| Power BI / outils d'analyse | ◐ export Excel | ● API | ◐ export | ● (offres configurées) | ◐ API |
| Export IATI | ○ | ○ | ◐ option | ? | ● |
| Authentification unique (SSO) | ◐ Google et Microsoft | ? | ◐ option | ◐ OpenID Connect (Plus) | ? |
| Double authentification | ● application, code e-mail, clé d'accès | ? | ● | ? | ? |
| Auto-hébergement / serveur dédié | ◐ possible (Docker), non vendu comme offre | ● serveur auto-géré | ● sur site | ◐ serveur séparé (Plus) | ○ Azure de l'éditeur |
| Certification, engagement de service | ○ | ● ISO 27001, SLA 99,5 % | ? (RGPD, DPA) | ? | ◐ Azure, sauvegardes quotidiennes |
| RGPD : purge, droits, analyse d'impact | ● | ● | ● DPA | ? | ? |
| Langues de l'interface | FR, EN | 53 langues | ? (anglais, allemand) | anglais (clé en main), multilingue en option | 10 langues dont le français, l'arabe, le portugais |
| Support en français | ● | ● documentation | ? | ● | ? |
| Paiement en Afrique | ● USD, virement ou mobile money déclaré, pro forma | carte, bon de commande | carte | carte, virement | contrat |
| Mise en route | minutes | minutes à quelques semaines | minutes | minutes (clé en main) à 4–6 semaines | plusieurs mois |
| Références publiques | ○ aucune encore | ● clusters, HCR | ● ONG, fondations | ● ONG internationales | ● USAID, Banque mondiale, ONU |

## 6. Forces et faiblesses de chaque concurrent face à Trasséo

### ActivityInfo

* **Forces** : outil de référence des clusters humanitaires en RDC (rapportage 4W/5W) ; très souple (tout se configure) ; application mobile hors ligne solide (photos, signatures, codes-barres, cascades) ; 53 langues ; ISO 27001 et SLA ; serveur auto-hébergé ; API ; depuis août 2026, un serveur MCP qui laisse Claude, ChatGPT, Mistral ou Gemini lire et écrire dans les bases.
* **Faiblesses** : c'est une **base de données à construire**, pas une application MEAL : cadre logique, ITT, circuit de rapport, plaintes et planning doivent être montés par un spécialiste ; pas de gestion d'équipe ni de rédaction intégrée ; 3 700 €/an pour une équipe.
* **Ce qu'il faut en retenir** : c'est le concurrent qu'on rencontrera **dans chaque ONG membre d'un cluster**. Trasséo ne doit pas le remplacer pour le rapportage cluster, mais se placer **à côté** (le projet, l'équipe, les rapports bailleurs) avec un export au format attendu par les clusters.

### TolaData

* **Forces** : cadre de résultats et indicateurs bien faits, **agrégation de portefeuille** et bibliothèque mondiale d'indicateurs ; tableaux de bord partagés à l'extérieur ; intégration Kobo, ODK, Ona, Google Forms ; tarif ONG (49 à 469 €/mois) ; fonctions IA annoncées (base documentaire, assistant d'analyse, premier jet de rapport).
* **Faiblesses** : pas de collecte propre ni de hors ligne ; pas de plaintes, de tâches ou de timesheet ; graphiques limités, création de tableaux de bord longue, désagrégations multiples difficiles (avis Capterra) ; IA encore en **déploiement restreint**, payante en option, traitée par OpenAI hors de l'UE ; interface surtout anglophone.
* **Ce qu'il faut en retenir** : c'est le concurrent le plus proche **dans l'esprit** (SaaS en ligne, tarif ONG, IA en préparation). Trasséo a **une à deux années d'avance sur l'IA intégrée** et couvre la collecte et la redevabilité ; il doit rattraper l'agrégation de portefeuille et le partage avec les bailleurs.

### LogAlto

* **Forces** : couverture fonctionnelle complète sur les offres configurées (cadre logique global, collecte mobile, Gantt, rapports avec validation, Power BI, OpenID) ; support en français (éditeur canadien) ; offre clé en main dès 50 $/mois.
* **Faiblesses** : l'offre abordable est **en anglais seulement et sans module de planification et de rapports** ; les offres complètes coûtent 20 000 à 30 000 $ d'installation plus 20 000 à 40 000 $ par an, avec 4 à 6 semaines de mise en place ; pas d'IA ni de mécanisme de plaintes.
* **Ce qu'il faut en retenir** : un concurrent pour les **grandes ONG internationales**, rarement pour une ONG nationale. Utile comme point de comparaison : Trasséo Institution donne l'essentiel de LogAlto « configuré » pour **2 490 $ par an**.

### DevResults

* **Forces** : référence des **grands bailleurs** (agences américaines, Banque mondiale, ONU) ; utilisateurs illimités, partenaires et bailleurs compris ; configuration faite par l'éditeur ; API, export IATI, cartes, 10 langues ; intégration directe Kobo et SurveyCTO.
* **Faiblesses** : prix réservé aux programmes de plusieurs millions (61 800 $ la première année au minimum) ; pas de collecte propre ; mise en route longue ; pas d'IA, de plaintes, de tâches ni de timesheet.
* **Ce qu'il faut en retenir** : **pas un concurrent** pour la cible de Trasséo. Un **partenaire possible** : les sous-bénéficiaires d'un programme sous DevResults pourraient tenir leur MEAL dans Trasséo et lui envoyer leurs valeurs (via son API).

## 7. Positionnement de Trasséo

### 7.1 Forces propres

1. **Tout-en-un MEAL** : du document de projet au rapport envoyé au bailleur, sans assembler plusieurs outils (Kobo + Excel + TolaData + Word).
2. **Trasséo IA intégré dans le travail** : cadre logique extrait du document de projet, TdR qui apprennent des corrections de l'organisation, rapports préparés depuis les données, formulaires proposés, tri des plaintes, synthèse du tableau de bord, « Demander au projet », traduction FR ↔ EN. Chez les concurrents, l'IA est absente, externe (ActivityInfo) ou en déploiement restreint (TolaData).
3. **Redevabilité prête à l'emploi** : registre des plaintes, cas sensibles, délais, SMS et WhatsApp, tendances. Aucun des quatre ne l'offre.
4. **Pilotage de l'équipe terrain** : tâches, planning proposé, « Ma journée », résultats et preuves à la clôture, timesheet mensuel. Aucun des quatre ne l'offre.
5. **Prix** : 4 à 7 fois moins cher que TolaData et ActivityInfo pour une équipe de 10 ; prix en dollars, paiement par virement ou mobile money, pro forma.
6. **Français d'abord**, droit de la RDC, éditeur local, RGPD intégré (purge, droits, journal, analyse d'impact, double authentification avec clé d'accès).

### 7.2 Faiblesses à assumer ou corriger

1. **Aucune référence client** face à des concurrents de 10 à 15 ans qui citent l'ONU et la Banque mondiale.
2. **Pas d'API publique, ni Power BI, ni IATI** : un frein pour les organisations qui consolident ailleurs ou rapportent à des bailleurs IATI.
3. **Pas d'accès en lecture pour les bailleurs et partenaires** (décision ouverte depuis le 9 décembre).
4. **Collecte moins riche qu'ActivityInfo ou Kobo** : pas de groupes répétés ni de questions photo, pas d'application native (l'application web installable suffit souvent, mais les acheteurs demandent « une app Android »).
5. **Pas de certification ni d'engagement de service écrit** ; hébergement à documenter (lieu, sauvegardes, plan de reprise).
6. **IA traitée hors de l'UE** (fournisseur d'IA américain), comme TolaData : à dire clairement dans la politique de confidentialité et le contrat, avec une option sans IA ou une résidence des données si un client l'exige.
7. **Deux langues seulement** (FR, EN), quand ActivityInfo en offre 53 et DevResults 10.

### 7.3 Message de positionnement proposé

> « Trasséo est l'outil MEAL tout-en-un des ONG d'Afrique francophone : du cadre logique au rapport du bailleur, avec la collecte hors ligne, les plaintes des communautés et le suivi de l'équipe, et Trasséo IA qui vous propose TdR, rapports et formulaires. Pour le prix d'un seul abonnement concurrent. »

Message à **valider par Serge avant tout usage public** (règle du 4 décembre pour les textes marketing).

## 8. Lacunes à combler : recommandations priorisées

| # | Recommandation | Concurrent qui le fait | Pourquoi | Effort |
|---|---|---|---|---|
| **Priorité 1 : avant la prospection active (T1 2027)** |||||
| C1 | **Lien de consultation pour le bailleur ou le partenaire** : accès en lecture, limité à un projet, avec expiration et journal (ITT, rapports envoyés, tableau de bord, sans données personnelles) | TolaData, ActivityInfo, DevResults | Premier argument des concurrents auprès des bailleurs ; décision déjà en attente | Moyen |
| C2 | **Groupes répétés et questions photo** dans les formulaires (avec consentement et floutage existants) | ActivityInfo, Kobo | Les XLSForm réels en contiennent presque tous ; aujourd'hui ils sont aplatis à l'import | Moyen |
| C3 | **Page « Sécurité et hébergement »** + engagement de service (disponibilité, sauvegardes, délai de restauration, lieu des données, sous-traitants dont le fournisseur d'IA) | ActivityInfo (ISO 27001, SLA 99,5 %) | Demandé dans tout appel d'offres d'ONG internationale | Faible |
| C4 | **Trois projets pilotes transformés en études de cas** (UCBC, LEDINX, une ONG cluster) avec chiffres de temps gagné | tous | Compense l'absence de références | Faible (commercial) |
| **Priorité 2 : en 2027** |||||
| C5 | **API de lecture avec jetons** (projets, indicateurs, valeurs, rapports) + **flux OData pour Power BI / Excel** | ActivityInfo, TolaData, DevResults, LogAlto | Ouvre les comptes Institution et les consortiums | Moyen |
| C6 | **Bibliothèque d'indicateurs standards** (Sphère, clusters, ODD, indicateurs des bailleurs) à reprendre dans un projet | TolaData | Accélère la mise en route et l'agrégation | Faible à moyen |
| C7 | **Export au format des clusters** (4W/5W) et **export IATI** | ActivityInfo (clusters), DevResults, TolaData (IATI) | Coexister avec ActivityInfo plutôt que l'affronter | Moyen |
| C8 | **Agrégation de portefeuille avancée** : conversion d'unités, désagrégations croisées, comparaison entre projets | TolaData, LogAlto | Point fort des concurrents pour les organisations à plusieurs projets | Moyen |
| C9 | **Paiement mobile money en ligne** (déjà prévu au T1 2027 dans le business plan) | aucun | Avantage unique sur le marché visé | Moyen |
| **Priorité 3 : à décider selon la demande** |||||
| C10 | **Serveur MCP Trasséo** pour que l'organisation interroge ses données depuis son assistant, dans le respect des rôles | ActivityInfo (août 2026) | Suit la tendance ; peu demandé par la cible | Moyen |
| C11 | **Langues supplémentaires** : swahili et lingala pour les canaux de plaintes et les formulaires, portugais pour l'Angola et le Mozambique | ActivityInfo, DevResults | Élargit le marché sans refondre l'interface | Moyen |
| C12 | **Offre « instance dédiée »** (serveur propre, SSO OpenID / SAML) dans le contrat partenaire | ActivityInfo, LogAlto Plus | Exigence de certaines agences ONU et grands bailleurs | Moyen |
| C13 | **Application Android empaquetée** (l'application web actuelle dans une coquille installable depuis le Play Store) | ActivityInfo, LogAlto | Rassure les acheteurs ; peu de code en plus | Faible à moyen |
| C14 | **Option « sans IA »** ou résidence des données de l'IA, à préciser dans le contrat | TolaData (annoncé) | Lève l'objection RGPD de certains clients européens | Faible |

Ordre conseillé si Serge dit « go » : **C3 et C4** (sans code ou presque), puis **C1, C2**, puis **C5 à C9**.

## 9. Cohérence avec le business plan (PR #111)

Cette étude complète la section 5 « Concurrence » de `docs/business/business-plan-trasseo.md`. Trois chiffres y ont été corrigés dans la même PR, avec la feuille « Concurrence » du modèle financier :

* **TolaData** : « dès 49 € par utilisateur et par mois » devient « dès 49 €/mois pour 2 utilisateurs (tarif ONG) ; 199 €/mois pour 10 utilisateurs ». Le prix est par formule, pas par utilisateur.
* **LogAlto** : « dès 8 000 $/an » devient « clé en main dès 50 $/mois (anglais seulement, sans rapports) ; offres configurées 20 000 $ d'installation + 20 000 à 35 000 $/an ».
* **DevResults** : « sur devis, par utilisateur » devient « dès 33 800 $ d'installation + 28 000 $/an, utilisateurs illimités ».
* Le constat « rarement en français » de la section 2 est nuancé : ActivityInfo, DevResults et LogAlto (offres configurées) existent en français ; c'est le **prix** et l'**absence de MEAL tout-en-un** qui les écartent des ONG nationales.

Les volumes et prix de Trasséo du modèle financier ne changent pas.

## 10. Sources

Consultées le 10 décembre 2026 (prix hors taxes, susceptibles de changer).

* ActivityInfo : [tarifs](https://www.activityinfo.org/about/pricing.html), [application mobile](https://www.activityinfo.org/about/mobile.html), [langues prises en charge](https://www.activityinfo.org/support/docs/user-account/supported-languages.html), [annonce du serveur MCP, version 5.0](https://community.activityinfo.org/t/5-0-build-4484-released/360).
* TolaData : [tarifs](https://www.toladata.com/pricing/), [fonctions IA](https://www.toladata.com/ai/), [FAQ](https://www.toladata.com/faq/), [intégration KoboToolbox](https://kobotoolbox.org/blog/streamlining-monitoring-and-evaluation-workflows-with-the-enhanced-toladata-kobotoolbox-integration), [avis Capterra](https://www.capterra.com/p/186747/TolaData/).
* LogAlto : [tarifs](https://www.logalto.com/en/pricing), [présentation de l'outil](https://www.logalto.com/en/monitoring-and-evaluation-tool/monitoring-and-evaluation-tool), [Capterra](https://www.capterra.com/p/160542/LogAlto/).
* DevResults : [tarifs](https://devresults-public.azurewebsites.net/plans) (page liée depuis devresults.com), [FAQ](https://www.devresults.com/faq), [intégration des outils de collecte mobile](https://help.devresults.com/help/integrating-mobile-data-collection-tools).
* Trasséo : code de `main` (`backend/app/services/billing.py`, `backend/app/models/`, `backend/app/services/`, `frontend/`), `docs/evaluation/suivi-collecte-tableaux-rapports.md`, `docs/ia/evaluation-et-propositions.md`, `docs/business/business-plan-trasseo.md`.
