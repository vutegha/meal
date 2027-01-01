# Connexion avec Google ou Microsoft

Les boutons « Continuer avec Google » et « Continuer avec Microsoft » de la page de connexion
permettent à un agent dont la boîte mail est déjà ouverte sur son ordinateur d'entrer dans
Trasséo en un clic, sans retaper son mot de passe.

## Ce que cela fait, et ce que cela ne fait pas

Un navigateur ne laisse **aucun** site lire le compte de messagerie ouvert sur l'ordinateur
(c'est une protection de la vie privée : sinon n'importe quel site saurait qui vous êtes).
Le seul moyen sûr est que Trasséo demande à Google ou à Microsoft, sur leur propre page :
« qui est connecté ici ? ». Le fournisseur reconnaît le compte déjà ouvert, demande au besoin
un clic de confirmation, puis renvoie à Trasséo une preuve signée de l'adresse e-mail.

- Si cette adresse est celle d'un compte Trasséo actif, l'agent entre directement.
- Aucune création de compte : une adresse inconnue de Trasséo est refusée (l'agent doit d'abord
  être invité par l'administrateur de l'espace).
- Un compte protégé par la double authentification passe toujours par son mot de passe et son
  code (ou sa clé d'accès).
- Google : l'adresse doit être confirmée par Google (`email_verified`).
  Microsoft : Trasséo lit l'adresse de l'annuaire (`mail` ou `userPrincipalName`) par Microsoft
  Graph, jamais l'adresse libre du jeton.

Tant que les identifiants ci-dessous ne sont pas dans `.env`, les boutons n'apparaissent pas.

L'adresse de retour dépend de l'adresse publique du site (`PUBLIC_URL`). En production :

- Google : `https://www.traceo.ledinitiatives.com/api/v1/auth/oauth/google/callback`
- Microsoft : `https://www.traceo.ledinitiatives.com/api/v1/auth/oauth/microsoft/callback`

En local sur le PC (port 8282) : `http://localhost:8282/api/v1/auth/oauth/google/callback`
(Google et Microsoft acceptent `http://localhost` pour les essais ; ailleurs, HTTPS est exigé).

## Google (environ 10 minutes)

1. Ouvrir https://console.cloud.google.com/ avec le compte Google de LED Initiatives.
2. En haut, « Sélectionner un projet » → « Nouveau projet » → nom `Trasseo` → « Créer ».
3. Menu ☰ → « API et services » → « Écran de consentement OAuth » (ou « Google Auth Platform »)
   → « Commencer » :
   - Nom de l'application : `Trasséo` ; adresse d'assistance : `info@ledinitiatives.com` ;
   - Audience : **Externe** ;
   - Coordonnées du développeur : `info@ledinitiatives.com` → « Créer ».
   - Dans « Accès aux données », ajouter les champs d'application `openid`, `email`,
     `profile` (ce sont des champs non sensibles : pas de validation par Google).
   - Dans « Audience », cliquer « Publier l'application » (sinon seuls les testeurs ajoutés à
     la main peuvent se connecter).
4. « Clients » (ou « Identifiants » → « Créer des identifiants ») → « ID client OAuth » :
   - Type d'application : **Application Web** ; nom : `Trasséo web` ;
   - Origines JavaScript autorisées : `https://www.traceo.ledinitiatives.com`
     (et `http://localhost:8282` pour les essais) ;
   - URI de redirection autorisés : les adresses de retour Google ci-dessus ;
   - « Créer ».
5. Copier l'**ID client** et le **code secret du client** dans `.env` :

   ```
   GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-xxxxxxxx
   ```

## Microsoft (Outlook, Office 365, Hotmail ; environ 10 minutes)

1. Ouvrir https://entra.microsoft.com/ (ou https://portal.azure.com/ → « Microsoft Entra ID »)
   avec un compte Microsoft de LED Initiatives. Un compte Outlook.com personnel suffit pour
   créer l'application.
2. « Applications » → « Inscriptions d'applications » → « Nouvelle inscription » :
   - Nom : `Trasséo` ;
   - Types de comptes pris en charge : **Comptes dans un annuaire d'organisation (tout
     annuaire Microsoft Entra ID - multilocataire) et comptes Microsoft personnels** ;
   - URI de redirection : plateforme **Web**, adresse de retour Microsoft ci-dessus ;
   - « Inscrire ».
3. Sur la page de l'application, copier l'**ID d'application (client)**.
4. « Certificats et secrets » → « Nouveau secret client » → description `Trasséo`, expiration
   24 mois → « Ajouter » → copier tout de suite la **Valeur** (elle ne s'affiche qu'une fois).
   Noter dans l'agenda de la renouveler avant l'expiration.
5. « Authentification » → ajouter la seconde adresse de retour (locale) si besoin.
6. « Autorisations des API » : `Microsoft Graph` → `User.Read` (délégué) est déjà présent ;
   ajouter `openid`, `email`, `profile` (Microsoft Graph, délégué) si absents.
7. Dans `.env` :

   ```
   MICROSOFT_CLIENT_ID=00000000-0000-0000-0000-000000000000
   MICROSOFT_CLIENT_SECRET=la-valeur-du-secret
   MICROSOFT_TENANT=common
   ```

   `common` accepte les comptes professionnels et personnels. Pour réserver la connexion à un
   seul annuaire (une organisation cliente), mettre son « ID de l'annuaire (locataire) ».

## Mise en service

```
docker compose up -d --build
```

(`docker compose restart` ne relit pas `.env`.) Les boutons apparaissent alors sous le
formulaire de connexion. Essai : se connecter avec un compte Google ou Microsoft dont l'adresse
est celle d'un compte Trasséo existant.

## Envoi des e-mails d'une organisation par son compte (formule Organisation)

Les mêmes inscriptions d'application servent aussi à l'envoi des e-mails d'un espace par le
compte Microsoft 365 ou Google Workspace de l'organisation (Organisation → Messagerie → Mode de
connexion). Microsoft désactive par défaut le mot de passe SMTP (« authentification de base »)
d'Exchange Online fin décembre 2026 : c'est la seule façon durable d'envoyer depuis une adresse
Microsoft 365.

L'administrateur de l'espace clique « Se connecter avec Microsoft » (ou Google), choisit le
compte d'envoi (par exemple `alertes@organisation.org`) et accepte. Trasséo garde un jeton de
rafraîchissement chiffré, jamais le mot de passe ; à chaque envoi, il obtient un jeton d'une
heure et s'authentifie en XOAUTH2 sur `smtp.office365.com:587` ou `smtp.gmail.com:587`. Si
l'accès est retiré chez le fournisseur, les e-mails repartent par le serveur de Trasséo.

### Adresses de retour à ajouter

En plus de celles de la connexion, déclarer dans chaque inscription :

- Google : `https://www.traceo.ledinitiatives.com/api/v1/mail-oauth/google/callback`
- Microsoft : `https://www.traceo.ledinitiatives.com/api/v1/mail-oauth/microsoft/callback`

(et `http://localhost:8282/api/v1/mail-oauth/…/callback` pour les essais).

### Autorisations

- Microsoft : « Autorisations des API » → « Ajouter une autorisation » → **API utilisées par
  mon organisation** → `Office 365 Exchange Online` → autorisations déléguées → `SMTP.Send` ;
  ajouter aussi `offline_access` (Microsoft Graph). Côté organisation cliente, l'envoi SMTP
  authentifié doit être autorisé pour la boîte d'envoi (centre d'administration Microsoft 365 →
  Utilisateurs → la boîte → Courrier → « Gérer les applications de messagerie » → cocher
  « SMTP authentifié »). Si l'annuaire du client exige le consentement d'un administrateur, son
  administrateur Microsoft 365 doit accepter l'application une fois.
- Google : ajouter le champ d'application `https://mail.google.com/` dans « Accès aux données ».
  C'est un champ **restreint** : tant que Google n'a pas validé l'application (vérification de
  la marque et évaluation de sécurité, plusieurs semaines), seuls les comptes ajoutés comme
  testeurs peuvent se connecter, et l'accès expire au bout de 7 jours. Pour un client Google
  Workspace, son administrateur peut aussi déclarer Trasséo comme application approuvée dans la
  console d'administration (Sécurité → Contrôle des API) ; le mot de passe d'application ou un
  relais SMTP restent possibles en attendant, avec le mode « Mot de passe SMTP ».

Le bouton n'apparaît que pour les fournisseurs dont les identifiants sont dans `.env`.
