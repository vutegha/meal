# Évaluation du suivi des indicateurs, de la collecte, des tableaux de bord et des rapports de Trasséo

*Évaluation du 9 décembre 2026, sur `main` après la PR #102 (commit `10f36e0`). Demandée par Serge : « évalue l'état des indicator tracking tables, digital data collection, dashboards and reporting workflows ». Rapport seulement : aucune correction n'est faite avant son « go ».*

## Suivi des décisions

* **9 décembre 2026, « go » de Serge : lot 1 appliqué.** R1 : onglet Indicateurs > « Tableau de suivi (ITT) » par mois, trimestre ou année (cible, réalisé, taux, écart, ventilation, état) et export Excel `itt.xlsx` ; le tableau des indicateurs des rapports périodiques montre la cible de la période, l'écart et la ventilation. R2 : « Saisir une valeur » demande le total et la ventilation par dimension prévue ; pour un indicateur cumulé, chaque ventilation doit faire le total (contrôlé à l'écran et par le serveur, route `…/entries`). R3 : chaque indicateur a un état « Sur la bonne voie / À surveiller / En retard / Pas de valeur / Rien d'attendu encore », comparé à l'attendu à date (cibles par période, sinon prorata de la durée du projet), repris par le tableau de bord. R4 : on n'approuve plus un rapport ou un TdR qu'on a soumis soi-même quand un autre administrateur ou chef de projet actif existe ; les valeurs d'une période couverte par un rapport périodique approuvé sont verrouillées (seul l'administrateur peut les changer, journalisé avec le rapport concerné). Les tableaux d'un rapport approuvé étaient déjà figés (recalcul seulement en brouillon). Corrigé au passage : la suppression d'une valeur d'indicateur et la liste des valeurs répondaient en erreur 500.
* **Lot 2 appliqué (9 décembre 2026).** R5 : conditions d'affichage (« afficher seulement si » une question précédente est, n'est pas, contient, est plus grande ou plus petite qu'une valeur, ou a une réponse), bornes (valeur min / max d'un nombre, nombre de caractères d'un texte), nouveaux types heure, position GPS (question) et note (texte affiché sans réponse) ; le serveur applique les mêmes règles (une question masquée n'est ni exigée ni gardée). Les **groupes répétés** et les **questions photo** ne sont pas faits : ils demandent un modèle de réponses imbriquées et le circuit des photos (consentement, floutage) ; à reprendre si Serge le demande. R6 : « Calcul depuis un formulaire » sur un indicateur (nombre de réponses ou somme d'une question, une condition, ventilation par une question à choix) ; à la saisie, « Calculer depuis le formulaire » remplit total, ventilation et source, à vérifier avant d'enregistrer. R7 : revue des réponses (à vérifier, validée, rejetée avec motif, journalisée), filtre par statut et doublons probables (mêmes réponses), pagination ; les réponses rejetées sortent de la synthèse et du calcul des indicateurs, l'export garde une colonne « Revue ». Migration 0058.
* **Lot 3 appliqué (9 décembre 2026).** R8 : circuit du rapport périodique en quatre étapes visibles sous le rapport : revue technique MEAL (chargé MEAL ou administrateur, jamais l'auteur ; obligatoire avant l'approbation si l'administrateur coche « Exiger la revue technique MEAL » dans les réglages de l'espace, facultative sinon), approbation par le chef de projet, « Marquer comme envoyé au bailleur » (date, version envoyée, destinataire, note ; chef de projet ou administrateur), puis retour du bailleur. Soumettre, renvoyer ou rouvrir efface la revue ; rouvrir efface aussi l'envoi (le journal garde l'historique). R9 : carte « Échéances du bailleur » dans l'onglet Rapports (type, période, date limite, libellé ; état envoyé / en retard / bientôt / à venir) ; Trasséo prépare le brouillon 14 jours avant l'échéance, rappelle à J-14, J-7, J-3 et le jour même, puis signale le retard (J+1, J+7, J+14, J+30, aussi par e-mail) tant que le rapport n'est pas envoyé. Migration 0059.
* **Lot 4 appliqué (9 décembre 2026).** R10 : le tableau de bord de l'organisation montre l'état des indicateurs de chaque projet (sur la bonne voie, à surveiller, en retard, pas de valeur, rien d'attendu), la liste des indicateurs en retard ou à surveiller, et les **indicateurs communs** (champ « Code commun de l'organisation » sur l'indicateur ; total du portefeuille quand tous s'additionnent dans la même unité). R11 : courbe cible / réalisé (cumulée pour un indicateur additionné) sous le tableau de suivi ITT ; carte des lieux des activités réalisées et des réponses (positions arrondies à ~1 km, sans fond de carte externe, tableau des lieux) ; export Excel du tableau de bord avec ses filtres et bouton « Imprimer ou enregistrer en PDF ». Les graphiques des formulaires existaient déjà (barres de la synthèse). R12 : liste de présence codée par activité (un code par participant, jamais le nom ; saisie ou collage depuis un tableur), qui peut remplacer les effectifs de l'activité ; le tableau de bord affiche les **personnes uniques** à côté des participations (masquées sous 5 dans une vue restreinte) ; cadré dans l'analyse d'impact RGPD. Le lien de consultation pour un bailleur n'est pas fait (il demande un accès sans compte, à décider). Migration 0060.
* **Lot 5a appliqué (9 décembre 2026).** R15 : deux nouveaux modes de calcul, **moyenne** des valeurs et **pourcentage calculé** (numérateur et dénominateur saisis, le pourcentage de la période et le cumul viennent de la somme des numérateurs sur la somme des dénominateurs, jamais d'une moyenne de pourcentages) ; **sens attendu** hausse ou baisse (pour un indicateur à faire baisser, le statut compare le réalisé au plafond attendu à date) ; fiche de référence (PIRS) complétée : méthode de calcul, justification de la cible, limites connues, date et source de la référence. Formulaires **versionnés** : quand des réponses existent, on peut encore modifier libellés, options, ordre, ajouter ou retirer des questions ; chaque modification crée une nouvelle version, l'ancienne est gardée, chaque réponse retient sa version et l'export garde les colonnes des questions retirées. Changer le type d'une question qui a déjà des réponses reste refusé (il faut en créer une nouvelle). Migrations 0061 et 0062.
* **Lot 5b appliqué (9 décembre 2026).** R13 : **import XLSForm** (fichier .xlsx ODK / KoboToolbox) depuis l'onglet Formulaires : types, choix (libellés français pris en priorité), questions obligatoires, conditions d'affichage simples (`${q} = 'x'`, `!=`, `>`, `<`, `selected()`, reliées par « and ») et contrôles simples (bornes, longueur) sont repris ; groupes aplatis (nom du groupe en aide), le reste (calculs, photos, groupes répétés, conditions complexes) est listé ligne par ligne avant l'enregistrement. **KoboToolbox** : un administrateur connecte le serveur (kf, eu ou installation propre en https sur adresse publique) et son jeton d'API, stocké chiffré et rechiffré avec la clé du serveur ; on importe ensuite un formulaire Kobo et on récupère ses réponses à la demande (chaque réponse une seule fois, contrôlée comme une saisie Trasséo, refus expliqués). Au passage, les libellés de la carte « Accès aux projets » des réglages s'affichaient en clés brutes : corrigé. Migration 0063.
* **Lot 5c appliqué (9 décembre 2026).** R14 : quatre **formats bailleurs** livrés par Trasséo sur la page Modèles (rapports périodiques) : Union européenne rapport narratif intermédiaire et final, Nations unies rapport trimestriel, rapport trimestriel avec IPTT et explication des écarts de plus de 10 %. Chacun s'ouvre dans l'éditeur de modèle pour être ajusté à la convention, puis s'enregistre (avec le bailleur, il s'applique ensuite d'office aux projets de ce bailleur). Les tableaux d'activités, d'indicateurs (qui sert d'IPTT, export Excel dans Indicateurs > Tableau de suivi) et de budget restent calculés par Trasséo. Le remplissage d'un gabarit Word fourni par le bailleur passe par l'import de modèle déjà en place (titres → sections, texte gardé comme référence de fond) ; un remplissage champ par champ du fichier Word d'origine n'est pas fait. Pas de migration.

## 1. En bref

| Domaine | Ce qui existe | Maturité | Écart principal |
|---|---|---|---|
| **Tableau de suivi des indicateurs (ITT)** | Référence, cible finale, cibles intermédiaires par période, valeurs datées, désagrégations déclarées, taux d'atteinte, export Excel | 3 / 5 | Pas de **tableau par période** (cible / réalisé / écart colonne par colonne) ni de saisie désagrégée à l'écran |
| **Collecte numérique** | Formulaires par projet, 7 types de questions, hors ligne avec file d'envoi, GPS de la réponse, synthèse, export Excel, proposition de formulaire par Trasséo | 2,5 / 5 | Pas de **conditions d'affichage**, de contraintes, de photo ou de groupes répétés ; les réponses **n'alimentent pas les indicateurs** |
| **Tableaux de bord** | Tableau du projet (budget, activités, participants, indicateurs, redevabilité) et de l'organisation (filtres année, mois, zone, lieu, projet, public), petits effectifs masqués, synthèse proposée par Trasséo | 2,5 / 5 | Le tableau de l'organisation **ne montre aucun indicateur** ; pas de courbe dans le temps, pas de carte, pas d'export ; « sur la bonne voie » mal calculé |
| **Rapports** | Comptes rendus d'activité, rapports mensuel, trimestriel, annuel et bailleur, modèles, versions, circuit brouillon → soumis → approuvé, Word et PDF, archive des preuves, timesheet | 3,5 / 5 | Un seul niveau de validation, **auto-approbation possible**, pas de statut « envoyé au bailleur », pas de formats bailleurs prêts à l'emploi |

Le socle est bon et rare pour un outil de cette taille : les valeurs d'indicateurs sont **traçables** (qui, quand, quelle source, quelle exécution), la saisie terrain **marche hors ligne sans doublon**, les données personnelles sont protégées partout (questions « personnelles » exclues des synthèses, petits effectifs masqués, photos sans consentement écartées), et les rapports sont **calculés à partir des données** avant que Trasséo ne propose le texte.

Ce qui manque est surtout ce qu'un bailleur regarde en premier : un **ITT par période avec désagrégation**, un **lien direct entre collecte et indicateurs**, une **vue portefeuille des indicateurs**, et un **circuit de validation à deux niveaux** qui se termine par l'envoi au bailleur.

## 2. Méthode

* Lecture des modèles (`backend/app/models/project.py`, `form.py`, `execution.py`, `report.py`, `accountability.py`), des routes (`api/projects.py`, `forms.py`, `dashboard.py`, `reports.py`, `periodic.py`, `timesheets.py`), des services de calcul (`services/projects.py`, `forms.py`, `dashboard.py`, `periodic.py`, `workflow.py`, `export.py`) et des écrans (`frontend/src/features/projects/IndicatorsTab.tsx`, `FormsTab.tsx`, `DashboardTab.tsx`, `PeriodicTab.tsx`, `features/orgs/OrgDashboardPage.tsx`, `lib/outbox.ts`, `vite.config.ts`).
* Comparaison avec la pratique MEAL courante : ITT / IPTT (référence, cibles et réalisés par période, désagrégation, écart, commentaire), fiche de référence de l'indicateur (PIRS), outils de collecte de type KoboToolbox / ODK (XLSForm, conditions, contraintes, médias, hors ligne, validation des réponses), tableaux de bord de portefeuille, circuit de rapport (rédaction → revue technique MEAL → approbation → envoi au bailleur, avec calendrier).
* Aucune donnée réelle n'a été consultée ; aucun code n'a été modifié.

## 3. Tableau de suivi des indicateurs (ITT)

### 3.1 Ce qui existe

* **Indicateur** (`models/project.py`, `Indicator`) rattaché à un élément du cadre logique (impact, effet, produit, activité) : code, libellé, définition, unité, **référence** (`baseline`), **cible finale** (`target`), mode de calcul (`sum` cumulé ou `latest` dernière valeur), **désagrégations prévues** (liste libre : « Sexe, Âge, Province »), source de vérification, méthode de collecte, fréquence, responsable.
* **Cibles intermédiaires** (`period_targets`) : une liste de périodes avec leur cible ; l'écran « Cibles par période » les saisit et affiche, pour chacune, cible, réalisé et taux (`IndicatorsTab.tsx`, `services/projects.py::indicator_outs`).
* **Valeurs** (`IndicatorValue`) datées par période, avec source, auteur et exécution d'origine. Une valeur peut porter une désagrégation (`{"sexe": "F"}`) ; seules les valeurs **totales** comptent pour l'atteinte. Le serveur refuse une désagrégation non prévue.
* **Taux d'atteinte** : `sum` → atteint / cible ; `latest` → (dernière valeur − référence) / (cible − référence), ce qui est juste pour un indicateur d'effet.
* **Valeurs proposées** depuis un compte rendu d'activité (« suggestions » appliquées après contrôle humain, `api/reports.py`).
* **Export** : onglet « Indicateurs » de l'export Excel du projet (`services/export.py::logframe_workbook`) et tableau « Suivi des indicateurs » dans les rapports périodiques (référence, cible, sur la période, cumul, atteinte ; `services/periodic.py::indicators_markdown`).
* Journal : chaque valeur saisie ou supprimée est inscrite (`indicator.value_recorded`, `indicator.value_deleted`).

### 3.2 Écarts avec la pratique

| # | Écart | Effet |
|---|---|---|
| I1 | **Pas de vue ITT par période.** L'export Excel donne une ligne par indicateur avec un seul « Atteint » ; les cibles intermédiaires ne sont visibles qu'indicateur par indicateur, à l'écran. | Le chargé MEAL refait l'ITT à la main dans Excel pour le bailleur. |
| I2 | **Saisie désagrégée impossible à l'écran.** Le formulaire « Saisir une valeur » ne demande que période, valeur et source (`IndicatorsTab.tsx`, l. 31). La désagrégation n'est possible que par l'API. Aucune valeur désagrégée n'apparaît ensuite (ni écran, ni export, ni rapport). | Les désagrégations déclarées (sexe, âge…) restent vides : c'est l'exigence n° 1 des bailleurs. |
| I3 | **Pas de contrôle de cohérence** entre la somme des valeurs désagrégées et le total. | Totaux et ventilations peuvent diverger sans alerte. |
| I4 | **Modes de calcul limités** : `sum` et `latest`. Pas de moyenne, de **pourcentage calculé** (numérateur / dénominateur), ni de sens « baisse attendue » (ex. taux de malnutrition). | Les indicateurs en % sont saisis comme un chiffre déjà calculé, sans traçabilité du numérateur. Un indicateur à faire baisser affiche un taux faux. |
| I5 | **Pas de statut de la valeur** (saisie → vérifiée → validée) ni de **verrouillage** quand le rapport de la période est approuvé. | Une valeur déjà rapportée au bailleur peut être changée ou supprimée par un collecteur. |
| I6 | **Fiche de référence de l'indicateur (PIRS) incomplète** : manquent la justification de la cible, la formule, les limites connues, la date de la référence et sa source. | Rien de bloquant ; utile pour les évaluations et les changements de personnel. |
| I7 | **Périodes libres** : chaque valeur a ses propres dates. Rien n'aligne les valeurs sur la fréquence déclarée (mensuelle, trimestrielle). | Une période peut être comptée deux fois ou oubliée ; pas de rappel « valeur du trimestre manquante ». |
| I8 | **Pas d'indicateurs communs à l'organisation** (même indicateur suivi dans plusieurs projets). | Impossible d'additionner proprement un indicateur au niveau du portefeuille. |

## 4. Collecte numérique

### 4.1 Ce qui existe

* **Formulaires par projet** (`models/form.py`, `api/forms.py`, `FormsTab.tsx`) rattachables à une activité, avec statut brouillon → publié → clos. Les questions ne se modifient plus après la première réponse (sauf le drapeau « personnelle »).
* **7 types de questions** : texte, nombre, entier, choix unique, choix multiple, oui/non, date ; obligatoire ou non ; aide ; drapeau **« donnée personnelle »** qui exclut la question des synthèses et de l'export par défaut.
* **Validation côté serveur** (`services/forms.py::validate_answers`) : questions inconnues refusées, réponses obligatoires, types contrôlés.
* **Hors ligne** : la définition des formulaires reste en cache 7 jours (service worker, `vite.config.ts`), les réponses vont dans une **file d'envoi** locale (Dexie, `lib/outbox.ts`) envoyée au retour du réseau, avec `client_uuid` pour éviter les doublons. La file appartient à la personne qui a saisi et se vide à la déconnexion.
* **Lieu et position GPS** de la réponse, date de collecte distincte de la date d'envoi.
* **Synthèse** (comptes par choix, min / max / moyenne des nombres) et **export Excel** des réponses, avec ou sans données personnelles (confirmation demandée).
* **Trasséo vous propose un formulaire** à partir d'une description, puis peut le traduire (PR #39).
* Autres saisies terrain hors ligne : exécutions d'activités avec participants ventilés (femmes, hommes, filles, garçons, handicap), preuves avec consentement, plaintes.

### 4.2 Écarts avec la pratique (outils de type KoboToolbox / ODK)

| # | Écart | Effet |
|---|---|---|
| C1 | **Pas de conditions d'affichage** (« si oui, demander… ») ni de **contraintes** (bornes min / max, format d'un numéro, cohérence entre deux réponses). | Questionnaires longs et erreurs de saisie qui auraient pu être bloquées sur le terrain. |
| C2 | **Types manquants** : photo, signature, point GPS comme question, note d'information, calcul, code-barres / QR, heure, échelle. | Les enquêtes de suivi post-distribution ou de qualité ne tiennent pas dans l'outil. |
| C3 | **Pas de groupes ni de répétitions** (membres d'un ménage, plusieurs enfants). | Les enquêtes ménage sont impossibles. |
| C4 | **Les réponses n'alimentent pas les indicateurs.** Aucun lien entre une question et un indicateur (ex. « nombre de ménages ayant répondu oui à… »). | Le chargé MEAL recompte dans Excel puis saisit la valeur à la main. |
| C5 | **Pas de revue des réponses** (statut à vérifier / validée / rejetée, commentaire), ni de détection des doublons ou des valeurs aberrantes. | Qualité des données non documentée, alors que les bailleurs demandent des contrôles de qualité (DQA). |
| C6 | **Pas de version du formulaire** : pour changer une question après la première réponse, il faut un nouveau formulaire. | Séries cassées entre deux campagnes. |
| C7 | **Liste des réponses sans filtre ni pagination** (`list_submissions` renvoie tout). | Lent et illisible au-delà de quelques centaines de réponses. |
| C8 | **Pas d'import / export XLSForm ni de lien avec KoboToolbox**. | Les organisations qui collectent déjà sur Kobo doivent tout ressaisir ; c'est un frein à l'adoption. |
| C9 | **Pas de carte** des réponses alors que la position est enregistrée. | Valeur perdue pour le suivi géographique. |

## 5. Tableaux de bord

### 5.1 Ce qui existe

* **Tableau de bord du projet** (onglet par défaut, `DashboardTab.tsx`) : budget consommé, activités réalisées sur prévues, participants ventilés et handicap, indicateurs « sur la bonne voie », redevabilité (plaintes, en retard), tableau par indicateur, tableau par activité (TdR, exécutions, rapports, budget), échéances à venir. Accessible à tous les rôles du projet.
* **Tableau de bord de l'organisation** (`OrgDashboardPage.tsx`, `api/dashboard.py`) : projets, exécutions, personnes touchées, dépenses par devise, ventilations par mois, lieu, zone et projet ; **filtres** année, mois, zone, lieu, projet, catégorie de public ; respect de l'accès limité aux projets de l'équipe ; **effectifs de 1 à 4 masqués** dans une vue restreinte.
* **Synthèse proposée par Trasséo** (points saillants et sujets d'attention, à partir des chiffres du tableau).
* « Demander au projet » (questions en langage courant sur un projet).

### 5.2 Écarts avec la pratique

| # | Écart | Effet |
|---|---|---|
| D1 | **Aucun indicateur dans le tableau de l'organisation** : il ne montre que activités, personnes et dépenses. | La direction ne voit pas l'atteinte des résultats du portefeuille. |
| D2 | **« Sur la bonne voie » mal calculé** : un indicateur est « sur la bonne voie » dès que 50 % de la cible **finale** est atteinte (`DashboardTab.tsx`, l. 88), quel que soit le moment du projet. | En début de projet tout est « en retard », en fin de projet un indicateur à 55 % paraît bon. Il faut comparer à la cible de la période en cours ou au prorata du temps écoulé. |
| D3 | **Pas de courbes dans le temps** (cible vs réalisé par période) ni de graphiques ; seulement des barres de progression et des tableaux. | La tendance ne se voit pas. |
| D4 | **Pas d'export** du tableau de bord (PDF, image, Excel) ni de **lien de consultation pour un bailleur**. | Le tableau ne sort pas de l'outil pour les réunions. |
| D5 | **Participants comptés par exécution** : une même personne présente à trois séances compte trois fois. Il n'y a pas de notion de **bénéficiaire unique**. | Le « nombre de personnes touchées » est surestimé ; les bailleurs distinguent « participations » et « personnes uniques ». |
| D6 | **Pas de carte** (lieux des exécutions et des réponses). | Couverture géographique non visible. |
| D7 | **Les réponses aux formulaires ne sont dans aucun tableau de bord.** | Les données collectées restent dans l'onglet Formulaires. |

## 6. Rapports

### 6.1 Ce qui existe

* **Compte rendu d'activité** par exécution (`NarrativeReport`) : sections calculées (participants, budget) et texte proposé par Trasséo avec renvois aux sources ([S1], [P1]), informations manquantes signalées, valeurs d'indicateurs proposées.
* **Rapports périodiques** (`PeriodicReport`) : mensuel, trimestriel, annuel, bailleur, avec sections calculées (activités, indicateurs, budget, redevabilité, pièces justificatives) et texte proposé par Trasséo. Le **rapport mensuel** est préparé automatiquement du 1er au 5 du mois et signalé aux planificateurs (PR #73) ; il reprend les résultats des tâches terminées (PR #100).
* **Modèles de l'organisation** (sections, consignes, document téléversé comme modèle, PR #98), **apprentissage** des corrections (PR #92), « Élaborer plus » par section (PR #99).
* **Circuit commun** (`services/workflow.py`) : brouillon → soumis → approuvé, renvoi avec commentaire obligatoire, réouverture ; approbation réservée au chef de projet et à l'administrateur ; **versions** conservées ; verrous de ligne contre les doubles clics.
* **Exports** Word et PDF avec photos consenties, **archive des preuves** (`evidence.zip`), traduction FR ↔ EN, **timesheet mensuel** signé par agent (PR #102).

### 6.2 Écarts avec la pratique

| # | Écart | Effet |
|---|---|---|
| P1 | **Auto-approbation possible** : un chef de projet peut soumettre puis approuver son propre rapport (`workflow.transition` ne compare pas `submitted_by` à l'approbateur). | Le principe des « quatre yeux » n'est pas garanti. |
| P2 | **Un seul niveau de validation.** La pratique est : rédaction → **revue technique MEAL** (chiffres, indicateurs, preuves) → approbation du chef de projet (ou du directeur) → envoi. | Le chargé MEAL n'a pas d'étape à lui ; les erreurs de chiffres passent. |
| P3 | **Pas de statut « envoyé au bailleur »** (date d'envoi, version envoyée, accusé ou retour du bailleur). | On ne sait pas ce qui a réellement été transmis ni quand. |
| P4 | **Pas de calendrier de rapportage par bailleur** (échéances contractuelles : trimestriel au 30 du mois suivant, etc.) ni d'alerte de retard, en dehors du mensuel automatique. | Les échéances bailleur sont suivies hors de l'outil. |
| P5 | **Pas de formats bailleurs prêts à l'emploi.** Les modèles donnent des sections ; les tableaux calculés ont toujours la même forme. Les formats courants (IPTT, rapport narratif intermédiaire / final de l'Union européenne, formulaires des agences des Nations unies, rapports ECHO / BHA) demandent des tableaux précis. | Mise en forme refaite à la main avant chaque envoi. |
| P6 | **Le tableau des indicateurs du rapport** ne montre ni la cible de la période, ni l'écart, ni la désagrégation, ni un commentaire d'écart. | C'est pourtant la partie que le bailleur lit en premier. |
| P7 | **Les chiffres d'un rapport approuvé ne sont pas figés** : si une valeur change après approbation, une nouvelle exportation donne d'autres chiffres. | Incohérence entre le PDF envoyé et l'outil. |

## 7. Recommandations, par priorité

Chaque lot tient dans une PR. Les lots 1 et 2 répondent à ce que les bailleurs regardent d'abord.

### Lot 1 : ITT et fiabilité des chiffres (priorité haute)

* **R1. ITT par période (corrige I1, P6).** Nouvel écran « Tableau de suivi » du projet et export Excel au format ITT : une ligne par indicateur (et par catégorie de désagrégation), colonnes référence, cible finale, puis pour chaque période **cible / réalisé / % / écart**, cumul, commentaire d'écart. Les périodes viennent des cibles intermédiaires, sinon de la fréquence. Le même tableau remplace celui des rapports périodiques.
* **R2. Saisie et affichage désagrégés (I2, I3).** Dans « Saisir une valeur », une grille construite à partir des désagrégations prévues (ex. Sexe × Âge), le total calculé ou contrôlé, une alerte si la somme ne colle pas ; valeurs désagrégées visibles dans l'ITT, les exports et les rapports.
* **R3. « Sur la bonne voie » juste (D2).** Comparer au réalisé attendu à date (cible de la période en cours, sinon prorata du temps écoulé) avec trois états : en avance / sur la voie / en retard.
* **R4. Quatre yeux et chiffres figés (P1, I5, P7).** Interdire l'approbation de son propre document (sauf espace d'une seule personne, formule Solo) ; à l'approbation d'un rapport périodique, figer ses tableaux calculés et **verrouiller les valeurs d'indicateurs de la période** (modification seulement par l'administrateur, journalisée).

### Lot 2 : de la collecte à l'indicateur (priorité haute)

* **R5. Formulaires plus riches (C1, C2, C3).** Conditions d'affichage, contraintes (min / max, format), questions photo, point GPS, note, calcul et heure, groupes répétés. La validation hors ligne et serveur suit les mêmes règles.
* **R6. Règle de calcul formulaire → indicateur (C4).** Sur un indicateur : « compter les réponses où… » ou « additionner la question… » sur la période, avec désagrégation par une question de choix (ex. sexe). Trasséo vous propose la valeur de la période ; elle est enregistrée après contrôle, avec le formulaire comme source.
* **R7. Revue des réponses (C5, C7).** Statut à vérifier / validée / rejetée avec commentaire, filtres (période, collecteur, lieu, statut), pagination, signalement des doublons et des valeurs hors bornes. Seules les réponses validées comptent dans R6.

### Lot 3 : circuit de rapport complet (priorité moyenne)

* **R8. Deux niveaux et envoi au bailleur (P2, P3).** Brouillon → soumis → **revu par le chargé MEAL** → approuvé → **envoyé au bailleur** (date, version, pièce d'envoi, retour du bailleur). Chaque étape est notifiée et inscrite au journal ; le circuit à un niveau reste possible par réglage pour les petites équipes.
* **R9. Calendrier de rapportage (P4, I7).** Sur le projet, les échéances par bailleur (type de rapport, période, date limite) ; brouillon préparé à l'avance comme le mensuel, rappels à J-14 / J-7 / J-3, et alerte « valeur de la période manquante » pour chaque indicateur selon sa fréquence.

### Lot 4 : tableaux de bord de pilotage (priorité moyenne)

* **R10. Indicateurs du portefeuille (D1, I8).** Dans le tableau de l'organisation, l'état des indicateurs par projet (en avance / sur la voie / en retard) et, pour les **indicateurs communs** de l'organisation, le total du portefeuille.
* **R11. Courbes, carte et export (D3, D4, D6, C9, D7).** Courbe cible / réalisé par indicateur, carte des exécutions et des réponses (positions déjà enregistrées ; effectifs faibles toujours masqués), export PDF et Excel du tableau de bord avec ses filtres, graphiques simples des formulaires.
* **R12. Personnes uniques (D5).** Option de liste de présence avec un identifiant pseudonymisé par participant (jamais le nom dans les tableaux) pour compter « personnes uniques » à côté de « participations ». À cadrer avec l'analyse d'impact RGPD (`docs/rgpd/analyse-d-impact.md`).

### Lot 5 : ouverture (priorité plus basse)

* **R13. XLSForm et KoboToolbox (C8).** Importer un formulaire XLSForm et, pour les organisations qui restent sur Kobo, récupérer les réponses d'un projet KoboToolbox par son API (jeton stocké chiffré, comme le SMTP de l'organisation).
* **R14. Formats bailleurs (P5).** Quelques modèles livrés par Trasséo (IPTT, rapport narratif intermédiaire et final de type Union européenne, rapport trimestriel type agences des Nations unies) avec leurs tableaux calculés ; remplissage d'un modèle Word fourni par le bailleur quand c'est possible.
* **R15. Fiche de référence et versions (I4, I6, C6).** Modes de calcul moyenne et pourcentage (numérateur / dénominateur), sens attendu (hausse / baisse), champs PIRS manquants ; versions de formulaire qui gardent la série de réponses.

## 8. Ordre proposé

1. **Lot 1** (R1 à R4) : l'ITT par période et la désagrégation sont ce qui manque le plus face à un bailleur ; R3 et R4 sont petits et corrigent des chiffres trompeurs.
2. **Lot 2** (R5 à R7) : il supprime la double saisie entre formulaires et indicateurs.
3. **Lot 3** puis **lot 4**, selon que Serge veut d'abord fiabiliser l'envoi des rapports ou la vue de direction.
4. **Lot 5** quand un client le demande (Kobo, format d'un bailleur précis).

Les quinze recommandations ont été appliquées le 9 décembre 2026 (PR #104 à #110), voir le suivi des décisions en tête du document.
