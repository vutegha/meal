# L'IA dans Tracéo : évaluation et propositions

*1er décembre 2026, sur `main` après les PR #25 à #33. Document de travail : aucune ligne de code n'a été modifiée.*

## 1. En bref

L'intégration actuelle est **solide sur le plan technique et prudente sur le plan des données** :
un client IA interchangeable, des sorties structurées validées, une file de tâches qui ne facture
jamais deux fois, un journal de chaque appel avec son coût, un plafond par organisation, une règle
anti-injection commune à tous les prompts, et toujours une personne qui relit avant que rien ne
soit enregistré. Les listes de présence, photos et contacts ne partent jamais vers l'IA.

Ce qui manque surtout, ce n'est pas plus d'IA, c'est **ce qui tourne tout seul** : aujourd'hui
l'application ne prévient personne de rien (aucun rappel, aucune alerte, aucun résumé). Les
plaintes reçues par SMS ou WhatsApp arrivent en catégorie « autre » sans tri, et les générations
longues n'affichent qu'un indicateur d'attente. Côté IA, il manque des **jeux d'évaluation** (un
seul existe, pour l'extraction du cadre logique) et une **mesure réelle des coûts** : aucun appel
n'a encore été fait avec une vraie clé.

### À faire en premier (dans cet ordre)

| # | Action | Pourquoi d'abord | Coût API |
|---|---|---|---|
| 1 | **Mettre une vraie clé et mesurer** sur 3 à 5 projets réels (lot 0) | Toutes les estimations de coût ci-dessous sont théoriques | Quelques dollars |
| 2 | **Centre de notifications + rappels automatiques** (plaintes en retard, activités de la semaine, indicateurs à saisir, rapports à rendre), sans IA | Plus fort impact sur le travail quotidien, zéro coût d'API | Nul |
| 3 | **Tri automatique des plaintes SMS/WhatsApp** avec alerte immédiate pour les cas sensibles | Un abus signalé par SMS peut aujourd'hui attendre qu'on ouvre le registre | ≈ 0,0002 $ par message |
| 4 | **Jeux d'évaluation** pour le classement des retours, les TdR et les rapports, et repli sûr en cas de refus du modèle | Le classement des plaintes est le seul usage où une erreur peut mettre une personne en danger | Quelques dollars par passage |
| 5 | **Retour visible pendant les générations** (étapes, durée estimée, notification à la fin) | Une attente muette de 30 à 90 s fait relancer ou abandonner | Nul |

Le reste (assistant de questions sur le projet, résumé du tableau de bord, contrôle qualité des
saisies, traduction des rapports, Batch API, pseudonymisation) vient ensuite, dans les lots de la
section 7.

## 2. État des lieux

### 2.1 Ce que fait l'IA aujourd'hui

| Usage | Code | Modèle (config) | Effort | Déclenché par | Envoyé au modèle | Coût estimé* |
|---|---|---|---|---|---|---|
| Extraction du cadre logique, des indicateurs, du budget et du chronogramme depuis une proposition | `services/extraction.py`, prompt `logframe_extraction` | `claude-opus-5-5` | high | Bouton, tâche ARQ | Texte du document | 0,30 à 0,80 $ par document de 40 p. |
| Lecture des pages scannées (OCR par la vision) | `services/ocr.py`, prompt `ocr` | `claude-sonnet-5-5` | low | Import d'un scan, 40 pages max | Image de chaque page | ≈ 0,01 $ par page |
| Rédaction d'un TdR | `services/tor.py` | `claude-sonnet-5-5` | medium | Bouton, tâche | Cadre logique, indicateurs, passages de documents, consignes | 0,05 à 0,15 $ |
| Rapport narratif d'une activité, avec renvois [S1]/[P1] et valeurs d'indicateurs proposées | `services/report.py` | `claude-sonnet-5-5` | medium | Bouton, tâche | Notes, comptes rendus, légendes, TdR | 0,05 à 0,15 $ |
| Rapport périodique ou bailleur | `services/periodic.py` | `claude-sonnet-5-5` | medium | Bouton, tâche | Rapports d'activité, retours, leçons | 0,10 à 0,30 $ |
| Classement d'un retour (catégorie, sensibilité, urgence, résumé) | `api/accountability.py`, prompt `feedback_classification` | `claude-haiku-5-5` | low | Bouton « ✨ » à la saisie | Texte du retour et canal, jamais le contact | ≈ 0,0002 $ |
| Rédaction de propositions (module optionnel) | `services/drafting.py` | `claude-sonnet-5-5` | medium | Bouton par section | Brouillon uniquement | 0,05 à 0,20 $ par section |
| Recherche sémantique | `services/search.py`, `llm/embeddings.py` | Voyage `voyage-3.5` (facultatif) | | Recherche, passages des TdR | Extraits de pages | Négligeable |

\* Estimations à partir de la taille typique des entrées et des tarifs publics (Opus 5.5 : 4 $ / 20 $
par million de jetons en entrée / sortie ; Sonnet 5.5 : 2 $ / 10 $ ; Haiku 5.5 : 0,10 $ / 0,50 $),
réflexion du modèle comprise. **À remplacer par les chiffres de `ai_calls` après le lot 0.**

Ordre de grandeur pour une organisation de la formule Équipe (10 projets actifs, un mois chargé :
1 extraction, 20 TdR, 40 rapports d'activité, 3 rapports périodiques, 200 retours classés, 100
pages scannées) : **environ 8 à 12 $ d'API**, pour 59 $ d'abonnement et un plafond interne de 50 $.
La marge est confortable ; le risque de coût vient des gros documents et des relances, pas de
l'usage normal.

### 2.2 Points forts

- **Client interchangeable** (`llm/client.py`, `LLMClient`) : changer de fournisseur ou de région
  ne touche pas le code métier ; un faux client sert aux tests et à la CI de bout en bout.
- **Sorties structurées** validées par Pydantic, avec repli sur un JSON validé quand le schéma est
  trop riche pour la grammaire du modèle.
- **Tâches longues fiables** (`services/jobs.py`) : prise en charge atomique, pas de double
  facturation si le worker redémarre, tâches perdues passées en échec avec un message clair.
- **Traçabilité des coûts** : chaque appel dans `ai_calls` (jetons, cache, coût, durée, version de
  prompt), écran d'usage pour l'administrateur, plafond mensuel en dollars et crédits par formule.
- **Sécurité des prompts** : règle anti-injection commune (`prompts/common.py`), vérifiée par test,
  versions de prompt incrémentées à chaque changement.
- **Humain dans la boucle partout** : propositions à appliquer ou rejeter, renvois de source
  vérifiés (`check_refs`), catégories sensibles forcées confidentielles côté serveur quoi que dise
  le modèle.
- **Minimisation des données** : listes de présence, photos de personnes, contacts et réponses aux
  formulaires jamais envoyés ; IA désactivable par organisation (`Organization.ai_enabled`).

### 2.3 Faiblesses et risques constatés

| # | Constat | Conséquence | Gravité |
|---|---|---|---|
| E1 | Aucun appel réel n'a encore été fait (clé jamais fournie) | Coûts, durées et qualité non mesurés ; modèles et efforts choisis sans données | Haute |
| E2 | Un seul jeu d'évaluation (`llm/evals/`, extraction du cadre logique) | Un changement de prompt ou de modèle peut dégrader le classement des plaintes ou les rapports sans que personne le voie | Haute pour le classement |
| E3 | Les retours reçus par SMS/WhatsApp (`services/sms.py`) arrivent en « autre », confidentiels, sans classement ni alerte | Un signalement d'abus ou de danger attend qu'un responsable ouvre le registre | Haute |
| E4 | Aucun système de notification : l'envoi d'e-mails ne sert qu'à l'authentification et aux devis ; le worker n'a que deux tâches planifiées (purge, tâches perdues) | Retards de réponse aux plaintes, indicateurs non saisis, rapports oubliés | Haute (sans IA) |
| E5 | Si le modèle refuse (contenu d'abus sexuel décrit dans une plainte, par exemple), le classement renvoie une erreur 503 | La personne classe à la main sans savoir que le refus est lui-même un signal | Moyenne |
| E6 | Pas de repli serveur en cas de refus sur Opus/Sonnet (`fallbacks`) | Un rapport sur des violences peut échouer sans raison visible | Moyenne |
| E7 | Le cache de prompt ne couvre que le message système ; le contexte du projet (cadre logique, indicateurs) est renvoyé en entier à chaque TdR du même projet | Coût d'entrée payé plusieurs fois | Faible (quelques centimes) |
| E8 | Aucune génération n'utilise la Batch API (−50 %) alors que les rapports périodiques et les OCR de masse n'ont pas besoin d'une réponse immédiate | Coût double sur ces usages | Faible |
| E9 | Les notes de terrain et le texte des retours peuvent contenir des noms et numéros saisis librement ; rien ne les masque avant l'envoi | Données personnelles transférées hors de RDC et hors UE | Moyenne (RGPD) |
| E10 | L'API Anthropic directe ne propose que l'inférence « globale » ou « États-Unis » | Pas de résidence des données en UE sans passer par un autre point d'accès | Moyenne (RGPD), selon les clients |
| E11 | Les générations ne montrent qu'une attente (sondage de `useJob`), sans étapes ni notification à la fin | Relances, onglets abandonnés | Moyenne (UX) |
| E12 | `llm/pricing.py` compte la lecture de cache de Sonnet 5.5 à 0,20 $ au lieu de 0,10 $ le million | Coût surestimé dans l'écran d'usage (léger) | Faible |
| E13 | Pas de mesure de qualité en production : on ne sait pas quelle part des propositions est appliquée, corrigée ou rejetée | On ne peut ni choisir un modèle moins cher ni repérer une régression | Moyenne |

## 3. Axe 1 : automatisation des tâches

La plupart de ces automatismes **n'ont pas besoin d'IA**. Ce sont eux qui font gagner le plus de
temps aux équipes, pour un coût d'API nul.

| Id | Proposition | IA ? | Impact | Effort | Coût API |
|---|---|---|---|---|---|
| A1 | **Centre de notifications** : table `notifications`, cloche dans l'en-tête, page « À faire », e-mail facultatif, préférences par personne | Non | Fort | M (3 à 4 j) | 0 |
| A2 | **Rappels planifiés** (tâche ARQ quotidienne) : plainte qui approche ou dépasse son délai (14 j, 3 j sensibles), activité prévue cette semaine sans TdR approuvé, activité passée sans exécution saisie, valeur d'indicateur attendue pour la période, rapport périodique à rendre, TdR ou rapport en attente de validation depuis plus de N jours | Non | Fort | M | 0 |
| A3 | **Résumé hebdomadaire** par e-mail (et WhatsApp pour la formule Institution) : ce qui est en retard, ce qui arrive, chiffres clés ; rédigé par gabarit, avec une phrase de synthèse IA en option | Option | Fort | S | < 0,001 $ par résumé (Haiku, chiffres agrégés seulement) |
| A4 | **Tri automatique des retours entrants** (SMS, WhatsApp, formulaire public) : classement Haiku à la réception, **alerte immédiate** aux responsables si sensible ou urgent ; le retour reste confidentiel jusqu'à la lecture humaine, comme aujourd'hui | Oui | Fort | S (1 à 2 j) | ≈ 0,0002 $ par message |
| A5 | **Rapports périodiques préparés d'avance** : à la fin d'un mois ou d'un trimestre, le brouillon est généré la nuit (Batch API) et une notification annonce qu'il est prêt à relire | Oui | Moyen | S | −50 % par rapport à aujourd'hui |
| A6 | **Contrôle de cohérence des saisies** à l'enregistrement : total de participants ≠ somme des ventilations, dépense au-delà de la ligne, valeur d'indicateur hors plage plausible, doublons d'exécution, photos sans consentement ; règles locales, utilisables hors ligne | Non | Moyen | S | 0 |
| A7 | **Relances de validation** : circuit soumis → approuvé avec délai, relance automatique et escalade au chef de projet | Non | Moyen | S | 0 |
| A8 | **Extraction automatique à l'import** : quand on importe une proposition dans un projet vide, proposer l'extraction (pas la lancer sans accord, car elle coûte un crédit) | Oui | Moyen | XS | Inchangé |
| A9 | **Accusés de réception et réponses types** aux plaignants (SMS/WhatsApp) : modèles de réponse par catégorie, proposés par l'IA à partir de la réponse de l'équipe, envoyés seulement après validation | Oui | Moyen | S | ≈ 0,001 $ |

## 4. Axe 2 : nouveaux usages de l'IA

Classés du plus utile au moins urgent. Les coûts sont par opération et restent à mesurer.

| Id | Proposition | Données envoyées | Modèle conseillé | Impact | Effort | Coût API |
|---|---|---|---|---|---|---|
| I1 | **« Demander au projet »** : questions en langage courant sur un projet (« combien de femmes atteintes au T3 dans le Haut-Katanga ? », « quelles activités sont en retard ? »). Réponse par **outils** qui interrogent la base (chiffres exacts calculés par le serveur, jamais inventés) et par recherche dans les documents, avec renvois aux sources | Chiffres agrégés, extraits de documents ; jamais de contacts ni de listes | Sonnet 5.5, effort low, cache du contexte projet | Fort | L (1 à 2 sem.) | 0,01 à 0,05 $ par question |
| I2 | **Synthèse du tableau de bord** : trois phrases « ce qui a changé ce mois-ci, ce qui inquiète », à partir des chiffres seulement | Agrégats | Haiku 5.5 | Moyen | S | < 0,001 $ |
| I3 | **Analyse des tendances des plaintes** : regroupement mensuel par thème, lieu et type, signaux faibles (même problème signalé dans trois villages), proposition de leçons apprises | Résumés neutres déjà produits par le classement | Haiku 5.5 en Batch | Fort pour la redevabilité | M | ≈ 0,01 $ par mois et projet |
| I4 | **Générateur de formulaires** : décrire l'enquête (« suivi post-distribution de kits NFI ») ou partir d'un TdR, obtenir un formulaire à relire et publier | Texte de la demande, TdR | Sonnet 5.5 | Moyen | S | ≈ 0,03 $ |
| I5 | **Traduction FR ↔ EN** d'un TdR ou d'un rapport pour un bailleur anglophone, en gardant la mise en forme et les renvois | Texte du document | Sonnet 5.5 (Batch si non urgent) | Moyen | S | 0,03 à 0,10 $ |
| I6 | **Rédaction de projets, étape 3 « Idées »** (ticket #21) : rapprocher une idée des leçons apprises et des résultats des projets passés de l'organisation | Leçons, résumés de projets | Sonnet 5.5 | Moyen | M | ≈ 0,05 $ |
| I7 | **Vérification d'un rapport avant soumission** : affirmations sans source, chiffres qui ne correspondent pas aux tableaux calculés, sections vides, ton | Rapport et tableaux | Haiku ou Sonnet 5.5 | Moyen | S | ≈ 0,02 $ |
| I8 | **Formulaires papier photographiés → réponses** (questionnaires remplis à la main) | Image de la fiche, donc parfois des données personnelles | Sonnet 5.5 | Fort sur le terrain | M | ≈ 0,01 $ par fiche |
| I9 | **Notes vocales WhatsApp → texte** pour les plaintes | Voix de la personne | Hors Claude (reconnaissance vocale) | Moyen | L | Variable |

Remarques :

- **I8** et **I9** touchent directement des données personnelles (écriture, voix) ; à ne lancer
  qu'après mise à jour de l'AIPD et accord par organisation. Pour I9, la reconnaissance du lingala,
  du tshiluba ou du kikongo est encore faible chez tous les fournisseurs : tester avant de promettre.
- Pour **I1**, ne pas laisser le modèle écrire du SQL : lui donner une poignée d'outils typés
  (`indicateurs(projet, période)`, `activites_en_retard(projet)`, `recherche_documents(texte)`)
  qui passent par les services et la RLS existants. Les droits de la personne s'appliquent ainsi
  sans effort supplémentaire.

## 5. Axe 3 : expérience utilisateur

| Id | Proposition | IA ? | Impact | Effort |
|---|---|---|---|---|
| U1 | **Générations qui parlent** : étapes affichées (« lecture des documents », « rédaction des sections », « vérification des sources »), durée estimée tirée des dernières exécutions (`ai_calls.duration_ms`), et possibilité de quitter l'écran avec une notification à la fin (A1) | Non | Fort | S |
| U2 | **Afficher le coût avant de lancer** : « Cette action utilise 1 crédit, il vous en reste 37 » sur chaque bouton IA ; message clair quand le quota est atteint, avec lien vers l'achat de crédits | Non | Fort | XS |
| U3 | **Régénérer une seule section** d'un TdR ou d'un rapport, avec une consigne (« plus court », « insister sur le genre »), au lieu de tout refaire | Oui | Fort | M |
| U4 | **Différences visibles** entre la proposition de l'IA et la version enregistrée, et motif de rejet en un clic (« faux », « incomplet », « hors sujet ») qui alimente la mesure de qualité (E13) | Non | Moyen | S |
| U5 | **IA mise en attente hors ligne** : sur le terrain, le bouton « Classer » ou « Rédiger » met la demande dans la file d'envoi (outbox Dexie) et elle part à la synchronisation ; aujourd'hui le bouton échoue simplement | Non | Moyen | S |
| U6 | **Dictée** pour les notes de terrain : rappeler dans l'aide que la dictée du clavier du téléphone (Gboard, iOS) fonctionne déjà dans tous les champs, sans rien développer ; éviter l'API Web Speech du navigateur, qui envoie la voix à un tiers | Non | Moyen | XS |
| U7 | **Explication des badges IA** : chaque texte produit par l'IA porte une mention « proposé par l'IA, relu par X le … » jusqu'à l'export ; utile pour les bailleurs et exigé par la transparence (RGPD, règlement IA européen pour les clients en UE) | Non | Moyen | S |
| U8 | **Suggestions à la saisie** (valeurs d'indicateurs proposées depuis les rapports, déjà en place) étendues aux exécutions : pré-remplir participants et dépenses à partir du compte rendu importé | Oui | Moyen | M |

## 6. Architecture recommandée

### 6.1 Fournisseur et modèles

- **Garder Claude par l'API, derrière `LLMClient`.** L'abstraction existe déjà ; rien ne justifie
  aujourd'hui d'ajouter un second fournisseur, qui doublerait les prompts à maintenir et les
  évaluations.
- **Choisir les modèles par les évaluations, pas par principe.** Pistes à mesurer dès le lot 0 :
  - OCR : essayer `claude-haiku-5-5` (environ 20 fois moins cher que Sonnet 5.5) ; garder Sonnet
    pour les pages manuscrites si la qualité chute.
  - Extraction : Opus 5.5 reste justifié pour les longues propositions ; essayer Opus 5.5 en effort
    medium (son réglage par défaut) avant de descendre de modèle.
  - TdR et rapports : Sonnet 5.5 en medium est le bon point de départ.
- **Refus** : activer le repli serveur (`fallbacks: "default"`, bêta `server-side-fallback-2026-07-01`)
  sur Opus et Sonnet. Haiku n'a pas de repli serveur : pour le classement, **traiter un refus comme
  « sensible, urgence haute, à classer à la main »** au lieu d'une erreur 503 (E5).
- **Cache** : mettre le contexte stable d'un projet (cadre logique, indicateurs, passages de
  documents) dans un bloc mis en cache après le message système, pour les TdR générés à la suite
  sur le même projet (E7).
- **Batch API (−50 %)** pour ce qui n'est pas attendu par quelqu'un : rapports périodiques préparés
  la nuit (A5), analyse des tendances (I3), OCR de gros lots si l'utilisateur accepte un délai.

### 6.2 Résidence des données et RGPD

| Option | Où tourne l'inférence | Quand la choisir |
|---|---|---|
| API Anthropic directe (actuel) | Global par défaut, ou États-Unis seulement (`inference_geo: "us"`, +10 %) | Par défaut, avec clauses contractuelles types et, si possible, accord de non-conservation des données |
| Claude sur Google Cloud Vertex AI ou Amazon Bedrock, région UE | Union européenne | Client européen ou bailleur qui exige une résidence UE ; vérifier au moment du choix que les modèles 5.5 y sont servis |
| Modèle ouvert auto-hébergé (Mistral, Qwen…) via Ollama | Chez vous | Seulement pour un client qui refuse tout transfert, et seulement pour l'OCR et le classement ; qualité moindre, serveur GPU à payer |

Recommandation : **ajouter un réglage `LLM_PROVIDER` (`anthropic`, `vertex`, `bedrock`)** dans
`llm/client.py` (les SDK `AnthropicVertex` et `AnthropicBedrockMantle` ont la même interface) et
laisser l'hébergeur de chaque installation choisir. C'est un petit changement qui règle la
question de la résidence sans toucher aux prompts.

Autres mesures RGPD liées à l'IA :

- **Pseudonymisation avant envoi** (E9) : masquer numéros de téléphone, e-mails et noms connus de
  l'organisation (membres, personnes du registre) dans les notes et retours, par expressions
  régulières et dictionnaire, puis réinsérer après la réponse. Pas besoin d'outil lourd type
  Presidio pour commencer.
- **Registre et AIPD** : ajouter chaque nouvel usage (A4, I1, I3, I8, I9) dans
  `docs/rgpd/registre-des-traitements.md` et `docs/rgpd/analyse-d-impact.md` avant la mise en
  production.
- **Droit RDC** : le Code du numérique (2023) encadre aussi les données personnelles et leurs
  transferts ; à faire vérifier par un juriste avec le reste de `docs/rgpd/a-completer.md`.
- **Pas d'entraînement** : les données envoyées par l'API commerciale ne servent pas à entraîner
  les modèles ; le dire dans la page *Données personnelles*, c'est une question fréquente des ONG.

### 6.3 Hors ligne et faible connexion

- L'IA reste **en dehors du chemin critique hors ligne** : toute saisie doit fonctionner sans elle.
- Les demandes d'IA faites hors ligne passent par la file d'envoi (U5).
- Les contrôles de cohérence (A6) sont des règles en JavaScript, exécutées sur le téléphone.
- **Pas de modèle sur le téléphone** : les appareils du terrain sont souvent d'entrée de gamme ;
  un petit modèle local serait lent, lourd à télécharger et peu fiable en français.
- Réponses compactes : les générations renvoient du texte et du JSON, quelques kilo-octets ; pas
  de diffusion en continu (streaming) vers le téléphone, qui coûterait des connexions longues sur
  des réseaux instables. Une notification à la fin suffit (U1).

### 6.4 Coûts et modèle économique

- Les crédits (20, 100, 500 par mois) et le plafond en dollars (10, 50, 250 $) couvrent largement
  l'usage estimé (section 2.1). Après le lot 0, **recalibrer** : un crédit = une génération, quelle
  que soit sa taille, alors qu'une extraction coûte environ dix fois un TdR. Deux options :
  compter 3 crédits pour une extraction, ou garder 1 crédit et limiter la taille des documents.
- Inclure sans crédit ce qui coûte moins d'un centime (classement, synthèse du tableau de bord,
  résumés hebdomadaires) : c'est déjà le cas pour le classement et la recherche.
- Suivre chaque mois, par usage : coût moyen, durée, taux d'application des propositions (E13).
  Les données sont déjà dans `ai_calls` et `ai_proposals` ; il manque l'écran et le motif de rejet.

## 7. Feuille de route proposée

| Lot | Contenu | Durée indicative | Coût API ajouté |
|---|---|---|---|
| **0. Mesurer** | Vraie clé ; passer 3 à 5 vrais projets dans chaque usage ; relever coûts et durées dans `ai_calls` ; corriger `pricing.py` (E12) ; recalibrer crédits et modèles (OCR sur Haiku ?) | 2 à 3 jours | Quelques dollars |
| **1. Fiabilité et sécurité** | Jeux d'évaluation : classement des retours (rappel des cas sensibles proche de 100 %), TdR, rapports ; repli sûr sur refus (E5, E6) ; pseudonymisation (E9) ; réglage `LLM_PROVIDER` (E10) | 1 à 2 semaines | Quelques dollars par passage d'évaluation |
| **2. Automatisation** | Centre de notifications (A1), rappels (A2), résumé hebdomadaire (A3), tri des retours entrants avec alerte (A4), contrôles de cohérence (A6), relances de validation (A7) | 2 à 3 semaines | < 1 $ par organisation et par mois |
| **3. Expérience** | Générations qui parlent (U1), coût affiché (U2), régénération par section (U3), différences et motif de rejet (U4), IA hors ligne en file (U5), mention « proposé par l'IA » (U7) | 2 semaines | Nul |
| **4. Nouveaux usages** | « Demander au projet » (I1), synthèse du tableau de bord (I2), tendances des plaintes (I3), générateur de formulaires (I4), traduction (I5), Batch pour les rapports périodiques (A5), étape « Idées » (I6) | 4 à 6 semaines | Selon l'usage, 1 à 5 $ par organisation et par mois |
| **Plus tard** | Formulaires papier (I8), notes vocales (I9), modèle auto-hébergé | Après AIPD | |

Chaque lot peut faire l'objet d'une PR séparée.

## 8. Ce qui n'est pas recommandé

- **Envoyer les listes de présence ou les photos de personnes à l'IA**, même pour compter les
  participants : la règle actuelle est bonne, la garder.
- **Laisser l'IA enregistrer ou envoyer quoi que ce soit sans validation humaine** (réponse à un
  plaignant, valeur d'indicateur, statut d'une plainte).
- **Un agent autonome qui agit dans l'application** : coûteux, difficile à auditer, et le besoin
  est couvert par l'assistant à outils en lecture seule (I1).
- **Un second fournisseur de modèles « au cas où »** : à n'ajouter que sur une exigence client
  concrète (section 6.2).
- **Des embeddings obligatoires** : la recherche plein texte suffit pour la plupart des projets ;
  Voyage reste un bonus facultatif.

## 9. Hypothèses et limites de cette évaluation

- Lecture du code de `main` (commit `a36eff8`) ; aucune exécution avec un vrai modèle.
- Les coûts par opération sont des estimations à partir de tailles de documents typiques et des
  tarifs publics de décembre 2026 ; ils seront remplacés par les mesures du lot 0.
- Les durées de développement sont indicatives, pour une personne connaissant le code.
- L'appréciation juridique (RGPD, droit congolais) n'est pas un avis juridique.
