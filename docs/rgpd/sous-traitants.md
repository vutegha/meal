# Sous-traitants

Services externes qui peuvent recevoir des données, selon la configuration du serveur (`.env`).
Sans clé ou avec le mode « simulated », aucun envoi n'a lieu.

| Service | Données envoyées | Quand | Comment le couper |
| --- | --- | --- | --- |
| Hébergeur du serveur `[nom, pays]` | Toutes (base, fichiers, sauvegardes) | Toujours | — |
| Anthropic (États-Unis) | Textes des documents de projet (pages scannées en image, pour les lire), notes, texte des retours à classer, brouillons de rapport | Fonctions d'IA | Page *Données personnelles* : « Utiliser l'IA » ; ou `ANTHROPIC_API_KEY` vide |
| Voyage AI (États-Unis) | Extraits de texte pour la recherche | Recherche sémantique | Même réglage ; ou `VOYAGE_API_KEY` vide |
| Twilio (États-Unis) | Numéro et texte des SMS ou WhatsApp | Plaintes par SMS | `SMS_PROVIDER` / `WHATSAPP_PROVIDER` à `simulated` |
| Africa's Talking (Kenya) | Numéro et texte des SMS | Plaintes par SMS | `SMS_PROVIDER` à `simulated` |
| Meta Platforms Ireland / WhatsApp Cloud API (serveurs aux États-Unis et ailleurs) | Numéro et texte des échanges avec les plaignants ; pour les utilisateurs qui l'ont accepté, numéro et texte des alertes (références seulement, jamais le contenu d'une plainte) | Canal par défaut des échanges et des alertes | `WHATSAPP_PROVIDER` à `simulated`, ou canal par défaut « SMS » dans le back-office |
| Google (Firebase Cloud Messaging) | Adresse d'envoi du téléphone et texte des notifications de l'application Android : nom de l'espace, code du projet, prénom et nom du collègue ; jamais un texte écrit par quelqu'un, une plainte ou un contact | Notifications activées par la personne sur son téléphone | `FIREBASE_SERVICE_ACCOUNT` vide ; ou, sur le téléphone, *Moi* > Notifications |
| Apple (APNs) | Même chose pour l'application iPhone | Même cas | `APNS_KEY` vide ; ou *Moi* > Notifications |
| Fournisseur SMTP `[nom]` | Adresse e-mail, lien de réinitialisation, alertes et résumé (références seulement) | Mot de passe oublié, notifications | `SMTP_HOST` vide |
| Suivi des erreurs (Sentry, ou GlitchTip auto-hébergé) `[nom, pays]` | Type d'erreur, route, pile d'appels ; ni corps de requête, ni utilisateur, ni variables | Erreur du serveur | `SENTRY_DSN` vide |
| Stockage des copies de sauvegarde `[nom, pays]` | Sauvegardes chiffrées (illisibles sans la phrase de passe) | Chaque nuit | `BACKUP_COPY_CMD` vide |

Ce qui n'est jamais envoyé à l'IA : photos de personnes, contacts des plaignants, réponses aux
formulaires, enregistrements audio (transcrits sur le serveur, seul leur texte part). Les listes de
présence ne partent pas, sauf celles qu'un membre charge dans « Remplir à partir de documents »
(registre, section 12).

Pour chaque service actif, l'organisation doit disposer d'un contrat de sous-traitance (DPA) et,
hors Union européenne, de garanties de transfert (clauses contractuelles types). `[Lien vers les
contrats signés]`.
