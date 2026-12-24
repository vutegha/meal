# Publier l'application Trasséo Agent (Android et iPhone)

L'application des agents de terrain est construite à partir du site (`frontend/src/agent/`) et
emballée par Capacitor 8 (`mobile/android`, `mobile/ios`). Téléphones pris en charge :
**Android 7 et plus, iOS 15 et plus**. Elle ouvre les données de
`https://traceo.ledinitiatives.com`.

Une mise à jour du site n'arrive **pas** dans l'application : ses écrans sont dans le téléphone,
pour marcher sans réseau. Chaque nouvelle version se construit et s'envoie aux deux boutiques.

## 1. Essayer tout de suite, sans compte

GitHub > Actions > *Application mobile* : chaque proposition de changement qui touche l'application
construit `trasseo-agent-essai-android` (un `.apk`). L'ouvrir sur un téléphone Android et accepter
l'installation hors boutique. Les notifications y sont éteintes tant que l'étape 4 n'est pas faite.
Sur iPhone, l'essai passe par TestFlight (étape 6).

## 2. Comptes à ouvrir, au nom de LED Initiatives SARL

| Compte | Prix | Ce qu'il faut |
|---|---|---|
| Numéro **D-U-N-S** (dnb.com) | gratuit | Raison sociale et adresse, telles que sur le RCCM ; compter plusieurs jours |
| **Google Play Console**, type *organisation* | 25 $ une fois | D-U-N-S, site web, téléphone |
| **Apple Developer Program**, type *organisation* | 99 $ par an | D-U-N-S, adresse e-mail du domaine de l'entreprise, personne habilitée à signer |
| **Firebase** (console.firebase.google.com) | gratuit | Un compte Google de l'entreprise |

## 3. Clé de signature Android

Sur un poste de confiance avec Java :

```bash
keytool -genkeypair -v -keystore android.keystore -alias trasseo \
  -keyalg RSA -keysize 2048 -validity 10000
base64 -w0 android.keystore > android.keystore.b64
```

Garder le fichier et ses mots de passe dans le coffre de l'entreprise. Puis, sur GitHub (Settings >
Secrets and variables > Actions) : `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`,
`ANDROID_KEY_PASSWORD`.

## 4. Notifications

Sans ces clés, tout le reste marche et rien n'est envoyé.

**Android**

1. Firebase > créer un projet > ajouter une application Android, paquet
   `com.ledinitiatives.trasseo.agent`. Télécharger `google-services.json`.
2. Secret GitHub `ANDROID_GOOGLE_SERVICES_BASE64` : `base64 -w0 google-services.json`.
3. Firebase > Paramètres du projet > Comptes de service > *Générer une nouvelle clé privée*. Sur le
   serveur, dans `.env` : `FIREBASE_SERVICE_ACCOUNT=` suivi de `base64 -w0 fichier.json`.

**iPhone**

1. Apple Developer > Keys > créer une clé avec *Apple Push Notifications service (APNs)* ;
   télécharger le fichier `.p8` (une seule fois possible).
2. Sur le serveur, dans `.env` : `APNS_KEY=` suivi de `base64 -w0 AuthKey_XXXX.p8`, `APNS_KEY_ID`
   (les 10 caractères de la clé), `APNS_TEAM_ID` (Apple Developer > Membership).

Puis `docker compose up -d api worker`. Le fichier de compte de service et la clé `.p8` permettent
d'écrire à tous les téléphones : jamais dans le dépôt ni dans un message.

## 5. Google Play

1. GitHub > Actions > *Application mobile* > Run workflow (version `1.0.0`, numéro `1`), puis
   télécharger `trasseo-agent-google-play` (`.aab`).
2. Play Console > créer l'application « Trasséo Agent », accepter la signature par Google Play, et
   envoyer le `.aab` en **test interne** : jusqu'à 100 adresses, disponible en quelques minutes.
3. Fiche : description, icône, captures, politique de confidentialité
   `https://traceo.ledinitiatives.com/confidentialite`.
4. *Sécurité des données* : nom, e-mail, position approximative et précise, photos, vidéos,
   enregistrements, messages, réponses aux formulaires ; chiffrées en transit, suppression sur
   demande, aucune publicité.
5. *Accès à l'application* : donner aux examinateurs un compte d'agent d'un espace d'essai, sans
   double authentification.

## 6. App Store

1. App Store Connect > Utilisateurs et accès > Intégrations > clé d'API d'équipe, rôle *App
   Manager* (ou *Admin* si la signature automatique le demande).
2. Secrets GitHub : `APPLE_TEAM_ID`, `APPLE_API_KEY_ID`, `APPLE_API_ISSUER_ID`,
   `APPLE_API_KEY_BASE64` (le `.p8` en base64).
3. App Store Connect > créer l'application, identifiant `com.ledinitiatives.trasseo.agent` (à
   enregistrer d'abord dans Apple Developer > Identifiers, avec *Push Notifications*).
4. Run workflow : la version part vers **TestFlight**, d'où l'on invite les agents pilotes.
5. Avant l'examen, préparer un compte d'essai et cette explication : application professionnelle,
   compte créé par l'employeur, travail sans réseau, appareil photo, micro
   (réunions, avec l'accord des participants), position, verrouillage par le téléphone, signalement d'un message et blocage d'une personne dans la discussion.
6. Chiffrement : l'application n'utilise que celui du système et HTTPS, déjà déclaré comme exempté
   (`ITSAppUsesNonExemptEncryption`).

L'envoi à TestFlight n'a pas pu être essayé avant l'ouverture du compte Apple : prévoir une
première tentative accompagnée.

## 7. Pilote

Avant l'ouverture à tous, 3 à 5 agents pendant une semaine, sur leurs propres téléphones, dont un
Android ancien. À vérifier sur le terrain :

- une journée en mode avion après *Préparer ma sortie*, puis l'envoi au retour du réseau ;
- empreinte ou code du téléphone au démarrage, et après deux minutes d'absence ;
- photo, vidéo, position ;
- enregistrement d'une réunion de 30 minutes, écran allumé, puis en mode avion et envoyé ensuite ;
- appel reçu pendant un enregistrement : il se met en pause, « Reprendre » continue ;
- notification reçue, application fermée ;
- connexion par l'annuaire, pour une organisation qui l'utilise ;
- téléphone « perdu » : Organisation > Équipe > *Fermer l'application*.

## Chaque nouvelle version

Run workflow avec un **numéro** supérieur au précédent, puis envoi du `.aab` à Google Play ;
l'iPhone part tout seul vers TestFlight.

## Développer

`npm run dev:agent` ouvre l'application dans un navigateur ; `npm run mobile:sync` recopie la
construction dans `mobile/`. Dans un navigateur, ni verrouillage, ni notifications, ni partage.
