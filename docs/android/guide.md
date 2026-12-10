# Publier Trasséo sur Google Play (application Android)

Trasséo est déjà une application web installable (PWA) qui marche hors connexion. L'application
Android l'emballe dans une **Trusted Web Activity** (TWA) : la même application, ouverte en plein
écran depuis une icône du téléphone, téléchargeable sur Google Play. Pas de deuxième code à
maintenir : chaque mise à jour du site arrive aussitôt dans l'application.

Ce que l'application apporte par rapport à « Ajouter à l'écran d'accueil » :

- elle se trouve sur Google Play (recherche « Trasséo »), ce que les équipes de terrain et les
  services informatiques des ONG attendent ;
- elle peut être déployée par la flotte de téléphones d'une organisation (Google Play géré) ;
- formulaires hors connexion, photos, position GPS et file d'envoi fonctionnent comme dans le
  navigateur (même service worker).

## Ce qui est dans le dépôt

| Fichier | Rôle |
|---|---|
| `android/twa-manifest.json` | Description de l'application : paquet `com.ledinitiatives.trasseo`, adresse, couleurs, icônes, version |
| `.github/workflows/android.yml` | Construction à la demande (Actions > Android > Run workflow) : `.aab` pour Google Play et `.apk` signé pour essai |
| `/.well-known/assetlinks.json` | Servi par l'API (variables `ANDROID_PACKAGE`, `ANDROID_SHA256_FINGERPRINTS`) : prouve à Android que le site et l'application appartiennent au même éditeur |

## Étapes, une seule fois

1. **Compte Google Play Console** au nom de LED Initiatives SARL (25 $ une fois, compte
   « organisation » : numéro D-U-N-S demandé).
2. **Clé d'envoi** (sur un poste de confiance, avec Java installé) :

   ```bash
   keytool -genkeypair -v -keystore android.keystore -alias trasseo \
     -keyalg RSA -keysize 2048 -validity 10000
   base64 -w0 android.keystore > android.keystore.b64
   ```

   Garder `android.keystore` et ses deux mots de passe dans le coffre de l'entreprise : sans eux,
   plus aucune mise à jour ne peut être envoyée.
3. **Secrets GitHub** (dépôt > Settings > Secrets and variables > Actions) :
   `ANDROID_KEYSTORE_BASE64` (contenu de `android.keystore.b64`), `ANDROID_KEYSTORE_PASSWORD`,
   `ANDROID_KEY_PASSWORD`.
4. **Construire** : GitHub > Actions > Android > Run workflow (version `1.0.0`, numéro `1`).
   Télécharger l'artefact `trasseo-android-1.0.0` : `app-release-bundle.aab` et
   `app-release-signed.apk`.
5. **Créer l'application** dans Play Console, activer « Signature d'application par Google
   Play », envoyer le `.aab` en test interne.
6. **Empreinte** : Play Console > Test et publication > Intégrité de l'application > Signature
   de l'application : copier l'empreinte **SHA-256** de la clé de signature de l'application
   (celle de Google) et, pour l'`.apk` d'essai, celle de la clé d'envoi
   (`keytool -list -v -keystore android.keystore -alias trasseo`).
7. **Sur le serveur**, dans `.env` :

   ```
   ANDROID_PACKAGE=com.ledinitiatives.trasseo
   ANDROID_SHA256_FINGERPRINTS=AA:BB:...(Google),CC:DD:...(clé d'envoi)
   ```

   puis `docker compose up -d --build api web`. Vérifier :
   `https://traceo.ledinitiatives.com/.well-known/assetlinks.json` doit afficher le paquet et
   les empreintes.
8. **Fiche Play** : description, captures (téléphone), icône 512 px (`frontend/public/icon-512.png`),
   politique de confidentialité `https://traceo.ledinitiatives.com/confidentialite`, formulaire
   « Sécurité des données » (données collectées : nom, e-mail, position, photos, réponses
   aux formulaires ; chiffrées en transit ; suppression sur demande).

## Chaque nouvelle version

Seulement si l'icône, le nom, les couleurs ou l'adresse changent : le contenu de l'application
se met à jour avec le site. Relancer alors le workflow avec un numéro de version supérieur et
envoyer le nouveau `.aab`.

## Si l'application s'ouvre avec une barre d'adresse

Android n'a pas reconnu le lien site ↔ application : `assetlinks.json` est vide, ou l'empreinte
n'est pas la bonne (souvent : la clé d'envoi au lieu de la clé Google, ou l'inverse). Corriger
`ANDROID_SHA256_FINGERPRINTS`, redémarrer l'API, puis vider les données de l'application sur le
téléphone.

## Limites

- Chrome (ou un navigateur compatible TWA) doit être présent sur le téléphone, ce qui est le cas
  de presque tous les Android vendus en RDC ; sinon l'application s'ouvre dans un onglet
  personnalisé, avec les mêmes fonctions.
- Android 7.0 (API 24) minimum, comme l'exige l'outil Bubblewrap.
- Pas de version iPhone par ce moyen : sur iOS, « Ajouter à l'écran d'accueil » depuis Safari.
