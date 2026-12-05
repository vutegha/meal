# Brancher WhatsApp (WhatsApp Business Platform de Meta) sur Trasséo

WhatsApp est le canal de messagerie **par défaut** de Trasséo :

- pour écrire aux personnes qui font un retour ou une plainte (registre de la redevabilité) ;
- pour les **alertes urgentes** des utilisateurs qui ont donné leur numéro dans *Mon compte*.

Si WhatsApp n'est pas possible (pas d'accord de la personne, hors de la fenêtre de 24 h sans
modèle, échec chez Meta), le message part **par SMS**, puis, pour les alertes, **par e-mail**.

Trasséo utilise l'API officielle de Meta, la *WhatsApp Cloud API*
([documentation](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started)).
Ce guide va de zéro à un numéro qui envoie et reçoit. Comptez une heure, plus le délai
d'approbation des modèles par Meta (de quelques minutes à 24 h).

---

## 0. Ce qu'il faut avoir

- Un compte Facebook personnel (il sert seulement à se connecter aux outils de Meta).
- Un **portefeuille d'entreprise Meta** (*Meta Business Suite*, anciennement Business Manager)
  au nom de LED Initiatives SARL : [business.facebook.com](https://business.facebook.com).
- Un **numéro de téléphone dédié** qui peut recevoir un SMS ou un appel pour le code de
  vérification. Il ne doit pas être utilisé dans l'application WhatsApp ou WhatsApp Business ;
  sinon, supprimez d'abord ce compte WhatsApp dans l'application (Paramètres › Compte ›
  Supprimer mon compte).
- Une **adresse publique en HTTPS** pour le serveur Trasséo (ex. `https://www.traceo.com`). Sur
  le PC de développement, voir l'étape 6 (tunnel).

> Conseil : faites la **vérification d'entreprise** (Paramètres de l'entreprise › Centre de
> sécurité › Vérification). Sans elle, Meta limite le nombre de personnes que vous pouvez
> contacter en premier (environ 250 par 24 h) et le nom affiché peut être refusé.

---

## 1. Créer l'application Meta

1. Ouvrez [developers.facebook.com/apps](https://developers.facebook.com/apps) et cliquez sur
   **Créer une app**.
2. Cas d'utilisation : **« Communiquer avec vos clients sur WhatsApp »** (*Connect with
   customers through WhatsApp*). Type d'app : **Entreprise**.
3. Nom de l'app : `Trasséo` ; adresse e-mail de contact ; choisissez le **portefeuille
   d'entreprise** de LED Initiatives.
4. Dans le tableau de bord de l'app, ouvrez **WhatsApp › Configuration de l'API** (*API Setup*).
   Meta crée automatiquement :
   - un **compte WhatsApp Business** (WABA) ;
   - un **numéro de test** gratuit (il peut écrire à 5 numéros que vous ajoutez à la main) ;
   - un **jeton temporaire** valable 24 h.

Notez dès maintenant, sur cette page :

| Sur la page Meta | Variable de `.env` |
| --- | --- |
| *Identifiant du numéro de téléphone* (Phone number ID) | `WHATSAPP_PHONE_NUMBER_ID` |
| *Identifiant du compte WhatsApp Business* (WhatsApp Business Account ID) | `WHATSAPP_BUSINESS_ACCOUNT_ID` |

Pour un premier essai avec le numéro de test, ajoutez votre propre numéro dans **« À »**
(*To* › *Gérer la liste des numéros*), confirmez le code reçu, puis cliquez sur **Envoyer le
message** : vous recevez le modèle `hello_world`. Le branchement fonctionne côté Meta.

---

## 2. Ajouter le vrai numéro

1. Toujours dans **WhatsApp › Configuration de l'API**, cliquez sur **Ajouter un numéro de
   téléphone**.
2. **Nom affiché** : celui que verront les personnes, par exemple `Trasséo` ou le nom de
   l'organisation. Il doit correspondre à l'entreprise (règles de Meta sur les noms affichés).
3. Catégorie : *Organisation à but non lucratif* ou *Services professionnels* ; courte
   description.
4. Saisissez le numéro (avec l'indicatif, ex. `+243 …`) et choisissez **SMS** ou **Appel**
   pour le code de vérification ; saisissez le code.
5. Le nouveau numéro a son propre **identifiant de numéro** : c'est lui qu'il faut mettre dans
   `WHATSAPP_PHONE_NUMBER_ID` (à la place de celui du numéro de test).

Meta vérifie ensuite le nom affiché (souvent en quelques heures). Le numéro peut déjà envoyer
pendant ce temps, avec le numéro affiché à la place du nom.

---

## 3. Créer un jeton d'accès permanent

Le jeton de la page *Configuration de l'API* expire après 24 h. Pour le serveur, il faut un
jeton **sans expiration**, attaché à un *utilisateur système*.

1. Ouvrez [business.facebook.com/settings](https://business.facebook.com/settings) ›
   **Utilisateurs › Utilisateurs système** › **Ajouter**. Nom : `traceo-serveur`, rôle :
   **Administrateur**.
2. Sélectionnez cet utilisateur › **Attribuer des éléments** :
   - **Apps** › `Trasséo` › *Contrôle total* ;
   - **Comptes WhatsApp** › votre compte WhatsApp Business › *Contrôle total*.
3. **Générer un nouveau jeton** : app `Trasséo`, expiration **Jamais**, autorisations
   `whatsapp_business_messaging` et `whatsapp_business_management`.
4. Copiez le jeton **tout de suite** (Meta ne le remontre plus) dans `WHATSAPP_TOKEN`.

> Ce jeton donne accès à votre compte WhatsApp : il ne va que dans le fichier `.env` du
> serveur, jamais dans un e-mail, un chat ou le dépôt GitHub.

---

## 4. Récupérer le secret de l'application et choisir le jeton de vérification

- **Secret de l'application** : tableau de bord de l'app › **Paramètres de l'app › Général** ›
  *Clé secrète* › **Afficher**. Copiez-la dans `WHATSAPP_APP_SECRET`. Trasséo s'en sert pour
  vérifier la signature (`X-Hub-Signature-256`) de chaque notification : sans elle, l'URL de
  réception refuse tout.
- **Jeton de vérification** : une valeur que vous inventez, recopiée chez Meta à l'étape 6.
  Pour en tirer une au hasard :

  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(32))"
  ```

  Copiez-la dans `WHATSAPP_VERIFY_TOKEN`.

---

## 5. Renseigner le fichier `.env` et redémarrer

Dans le fichier `.env` du serveur (sur le PC : dossier `mealok\meal`) :

```dotenv
WHATSAPP_PROVIDER=auto
WHATSAPP_TOKEN=EAAG...                 # jeton permanent (étape 3)
WHATSAPP_PHONE_NUMBER_ID=1234567890    # étape 1 ou 2
WHATSAPP_BUSINESS_ACCOUNT_ID=987654321 # étape 1
WHATSAPP_APP_SECRET=abcdef...          # étape 4
WHATSAPP_VERIFY_TOKEN=...              # étape 4
WHATSAPP_API_VERSION=v23.0
PUBLIC_URL=https://www.traceo.com      # ou l'adresse du tunnel (étape 6)
```

- `WHATSAPP_PROVIDER=auto` : WhatsApp (Meta) dès que le jeton et l'identifiant du numéro sont
  là, sinon mode simulé. **Si votre `.env` contient encore `WHATSAPP_PROVIDER=simulated`,
  remplacez-le**, sinon rien ne part.
- Les anciens noms `META_WHATSAPP_TOKEN`, `META_WHATSAPP_PHONE_NUMBER_ID` et `META_APP_SECRET`
  sont encore lus.

Puis, dans PowerShell, dans le dossier du projet :

```powershell
docker compose up -d
```

`docker compose restart` ne relit **pas** le fichier `.env` : utilisez `up -d`, qui recrée
l'API et le worker avec les nouvelles valeurs.

Vérifiez dans Trasséo : **Back-office › Messagerie**. Les cinq variables doivent être au vert ;
cliquez sur **Vérifier la connexion à Meta** : le nom et le numéro s'affichent, avec la liste
des modèles.

---

## 6. Déclarer l'URL de réception (webhook)

Meta appelle Trasséo à chaque message reçu et à chaque accusé (envoyé, remis, lu, échec).

### En production

1. Tableau de bord de l'app › **WhatsApp › Configuration** › **Webhook** › **Modifier**.
2. **URL de rappel** : `https://www.traceo.com/api/v1/whatsapp/webhook` (l'adresse exacte est
   affichée dans Back-office › Messagerie).
3. **Jeton de vérification** : la valeur de `WHATSAPP_VERIFY_TOKEN`.
4. **Vérifier et enregistrer**. Meta appelle l'URL ; Trasséo répond si le jeton correspond.
5. **Champs du webhook** › **Gérer** › abonnez **`messages`** (il apporte à la fois les
   messages reçus et les statuts de remise).

Si les messages n'arrivent toujours pas, abonnez l'app au compte WhatsApp Business (une seule
fois) :

```powershell
curl.exe -X POST "https://graph.facebook.com/v23.0/<WHATSAPP_BUSINESS_ACCOUNT_ID>/subscribed_apps" -H "Authorization: Bearer <WHATSAPP_TOKEN>"
```

### En local (PC de développement, port 8282)

Meta ne peut pas joindre `http://localhost:8282`. Il faut un **tunnel HTTPS** qui donne une
adresse publique temporaire :

- **Cloudflare Tunnel** (gratuit, sans compte) :

  ```powershell
  winget install --id Cloudflare.cloudflared
  cloudflared tunnel --url http://localhost:8282
  ```

  Il affiche une adresse du type `https://xxxx-yyyy.trycloudflare.com`.
- ou **ngrok** : `ngrok http 8282` (compte gratuit nécessaire).

Puis : `PUBLIC_URL=https://xxxx-yyyy.trycloudflare.com` dans `.env`, `docker compose up -d`,
et déclarez `https://xxxx-yyyy.trycloudflare.com/api/v1/whatsapp/webhook` chez Meta (étapes 1
à 5 ci-dessus). L'adresse d'un tunnel rapide change à chaque lancement : redéclarez-la chez Meta
à chaque fois. Laissez la fenêtre du tunnel ouverte pendant les essais.

### Mettre l'app « en ligne »

Tant que l'app Meta est en mode **Développement**, seuls les numéros de test et les
administrateurs de l'app sont joignables. Pour écrire à tout le monde : en haut du tableau de
bord, passez le mode de l'app à **En ligne** (*Live*). Meta demande l'adresse de la **politique
de confidentialité** : celle du site Trasséo (lien en pied de page).

---

## 7. Faire approuver les modèles de message

**Règle de Meta** : on répond librement pendant les **24 h** qui suivent le dernier message de
la personne. Au-delà, ou pour écrire en premier, seul un **modèle approuvé** est accepté.

Trasséo utilise deux modèles. Créez-les dans le **Gestionnaire WhatsApp** ›
[Modèles de message](https://business.facebook.com/wa/manage/message-templates/) ›
**Créer un modèle** :

### Modèle de relance d'un plaignant

- Catégorie : **Utilitaire** (*Utility*) ; nom : `suivi_retour` ; langue : **Français**.
- Corps :

  ```text
  Bonjour, {{1}} a une réponse au sujet de votre message (réf. {{2}}). Répondez à ce message pour la lire. Envoyez STOP pour ne plus recevoir de messages WhatsApp.
  ```

- Exemples demandés par Meta : `{{1}}` = `ONG Exemple`, `{{2}}` = `RET-0001`.

Quand l'équipe écrit à une personne hors de la fenêtre de 24 h (et qu'elle a donné son accord),
Trasséo envoie ce modèle, garde le texte de l'équipe « en attente de sa réponse », et l'envoie
**automatiquement** dès que la personne répond. Le modèle ne contient ni le texte de la plainte
ni aucune donnée sensible.

### Modèle d'alerte d'un utilisateur

- Catégorie : **Utilitaire** ; nom : `alerte_traceo` ; langue : **Français**.
- Corps :

  ```text
  Alerte Trasséo : {{1}}. Pour la traiter, ouvrez {{2}} (connexion requise).
  ```

- Exemples : `{{1}}` = `KIW : le retour RET-0004 a dépassé son délai de réponse`, `{{2}}` =
  `https://www.traceo.com/orgs/…/notifications`.

Pour des utilisateurs anglophones, créez les **mêmes noms** en langue **Anglais** :

```text
Hello, {{1}} has a reply about your message (ref. {{2}}). Reply to this message to read it. Send STOP to stop receiving WhatsApp messages.
```

```text
Trasséo alert: {{1}}. To handle it, open {{2}} (sign-in required).
```

Meta interdit une variable tout au début ou tout à la fin du corps : gardez les phrases
ci-dessus telles quelles.

Une fois les modèles **Approuvés** : **Back-office › Messagerie › Réglages**, saisissez
`suivi_retour` et `alerte_traceo`, langues `fr, en`, puis **Enregistrer**. (On peut aussi les
mettre dans `.env` : `WHATSAPP_TEMPLATE_FOLLOWUP`, `WHATSAPP_TEMPLATE_ALERT`,
`WHATSAPP_TEMPLATE_LANGUAGE=fr,en` ; le back-office l'emporte.)

---

## 8. Essayer

1. **Back-office › Messagerie › Envoi d'essai** : canal WhatsApp, votre numéro, modèle vide →
   vous recevez `hello_world`.
2. Depuis votre téléphone, écrivez au numéro WhatsApp : `<CODE DU PROJET> Test de plainte`
   (ex. `KIW Test de plainte`). Un retour apparaît dans le registre du projet, avec l'accord
   WhatsApp noté.
3. Dans la fiche du retour, **Écrire** : le canal **Auto (WhatsApp, repli SMS)** est choisi ;
   envoyez une réponse. Elle arrive sur WhatsApp ; son statut passe à *Remis* puis *Lu*.
4. Répondez `STOP` : l'accord est retiré, la personne reçoit une confirmation, et les messages
   suivants partent par SMS.
5. **Mon compte › Alertes sur WhatsApp** : saisissez votre numéro et cochez l'accord. La
   prochaine alerte urgente arrive sur WhatsApp.

---

## 9. Accord des personnes (RGPD et règles de Meta)

- Une personne qui **écrit la première** sur WhatsApp accepte la réponse.
- Pour une personne rencontrée autrement (réunion, ligne d'écoute), demandez son accord et
  cochez **« La personne accepte d'être contactée sur WhatsApp »** dans la fiche. Sans accord,
  Trasséo écrit par SMS.
- **STOP** (ou ARRÊT) retire l'accord.
- Les numéros sont **chiffrés** en base. Les alertes aux utilisateurs ne contiennent que des
  références (code du projet, référence, dates), jamais le texte d'une plainte ni un contact.
- Meta est un **sous-traitant** : acceptez ses conditions et son accord de traitement des
  données dans le Business Manager (voir `docs/rgpd/sous-traitants.md`).

---

## 10. Coûts

Meta facture les **modèles** (relance, alerte) à l'unité, selon le pays du destinataire et la
catégorie (« Utilitaire » est la moins chère). Les réponses dans la fenêtre de 24 h sont
gratuites. Ajoutez un moyen de paiement dans le Business Manager (**Facturation › WhatsApp**)
avant de passer en production. Tarifs à jour : page « Pricing » de la documentation WhatsApp de
Meta.

---

## 11. En cas de problème

D'abord : **Back-office › Messagerie** (variables au vert, **Vérifier la connexion à Meta**),
puis l'état des services Meta sur [metastatus.com](https://metastatus.com/) (rubrique
*WhatsApp Business API*).

| Symptôme ou code Meta | Cause | Que faire |
| --- | --- | --- |
| Rien n'arrive dans le registre | Webhook non déclaré, champ `messages` non abonné, tunnel fermé | Étape 6 ; relancer le tunnel |
| « Signature incorrecte » (403) | `WHATSAPP_APP_SECRET` faux | Recopier la clé secrète (étape 4), `docker compose up -d` |
| « Jeton de vérification incorrect » | `WHATSAPP_VERIFY_TOKEN` différent de la valeur saisie chez Meta | Les rendre identiques |
| Code 190 | Jeton expiré ou révoqué | Jeton permanent (étape 3) |
| Code 131030 | Numéro non autorisé (numéro de test) | Ajouter le destinataire à la liste, ou utiliser le vrai numéro |
| Code 131047 | Plus de 24 h depuis le dernier message de la personne | Définir le modèle de relance (étape 7) |
| Code 132001 | Modèle absent dans cette langue | Vérifier le nom et la langue dans Réglages |
| Code 131026 | Message impossible à remettre (pas de WhatsApp, ancienne version) | Le repli SMS s'en charge |
| Code 131056 / 130429 | Trop de messages en peu de temps | Patienter ; vérifier l'entreprise pour lever les limites |
