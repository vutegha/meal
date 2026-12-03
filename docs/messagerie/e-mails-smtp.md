# E-mails : réglages SMTP

Tracéo envoie des e-mails par un serveur SMTP pour :

- le lien **« Mot de passe oublié »** ;
- les **alertes urgentes** (retour sensible, délai dépassé) des personnes qui n'ont pas choisi
  WhatsApp, ou en repli quand WhatsApp et SMS échouent ;
- le **résumé du lundi** ;
- la copie des **demandes de services** du site public (à `SERVICES_CONTACT_EMAIL`).

Les reçus et factures ne partent pas par e-mail : ils se téléchargent en PDF.

## Variables du fichier `.env`

| Variable | Rôle | Exemple |
| --- | --- | --- |
| `SMTP_HOST` | Serveur SMTP. **Vide : aucun e-mail ne part.** | `mail.ledinitiatives.com` |
| `SMTP_PORT` | Port | `587` (STARTTLS) ou `465` (SSL) |
| `SMTP_SECURITY` | `auto` (SSL sur 465, STARTTLS sinon), `starttls`, `ssl` ou `none` | `auto` |
| `SMTP_USER` | Identifiant (souvent l'adresse complète). Vide : pas d'authentification | `no-reply@traceo.com` |
| `SMTP_PASSWORD` | Mot de passe (ou « mot de passe d'application ») | |
| `SMTP_FROM` | Expéditeur affiché. Vide : `SMTP_USER` | `Tracéo <no-reply@traceo.com>` |
| `PUBLIC_URL` | Adresse du site, reprise dans les liens des e-mails | `https://www.traceo.com` |

Ces noms sont exactement ceux lus par le serveur (`backend/app/core/config.py`) et transmis à
l'API et au worker par `docker-compose.yml`. Une variable mal orthographiée (ex. `STMP_HOST`,
`SMTP_PASS`, `MAIL_HOST`) est ignorée sans message.

Exemples courants :

- hébergement cPanel / messagerie du domaine : `SMTP_HOST=mail.<domaine>`, `SMTP_PORT=465` ;
- Gmail ou Google Workspace : `smtp.gmail.com`, port `587`, et un **mot de passe
  d'application** (le mot de passe du compte est refusé) ;
- Microsoft 365 : `smtp.office365.com`, port `587`.

## Appliquer et essayer

Après une modification de `.env`, dans PowerShell, dossier du projet :

```powershell
docker compose up -d
docker compose exec api python -m app.scripts.test_email votre.adresse@exemple.org
```

`docker compose restart` ne relit pas `.env` : utilisez `up -d`.

Le script affiche les réglages lus (sans le mot de passe), envoie un e-mail d'essai et montre
l'erreur exacte du serveur en cas d'échec :

| Erreur | Cause probable |
| --- | --- |
| `SMTPAuthenticationError` | Identifiant ou mot de passe refusé (mot de passe d'application ?) |
| `SSLError` ou `wrong version number` | Port et chiffrement ne vont pas ensemble : 465 = `ssl`, 587 = `starttls` |
| `TimeoutError`, `ConnectionRefusedError` | Port bloqué par le pare-feu ou le fournisseur d'accès ; essayer 587 ou 465 |
| `SMTPSenderRefused` | `SMTP_FROM` n'est pas une adresse autorisée pour ce compte |

Le même essai se fait depuis **Back-office › Messagerie › Envoi d'essai** (canal E-mail), qui
montre aussi le serveur, le port et l'expéditeur pris en compte.
