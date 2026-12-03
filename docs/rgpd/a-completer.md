# À compléter avant la mise en service

L'application fait sa part ; ce qui suit relève de l'organisation, responsable des traitements.
Cocher au fur et à mesure.

## Informations à remplir dans ces documents

- [ ] [Registre](registre-des-traitements.md) : nom et adresse de l'organisation, contact pour
  les droits des personnes, délégué à la protection des données (ou « non désigné »).
- [ ] [Registre](registre-des-traitements.md) : durées de conservation (retours clôturés,
  preuves, formulaires) selon les contrats des bailleurs. La durée des retours se règle aussi
  dans la page *Données personnelles*.
- [ ] [Sous-traitants](sous-traitants.md) : hébergeur et pays, fournisseur SMTP, suivi des
  erreurs et stockage des copies de sauvegarde s'ils sont utilisés.
- [ ] [Violation de données](violation-de-donnees.md) : responsable de la procédure et
  suppléant, autorité de contrôle compétente, obligations envers les bailleurs.
- [ ] [Analyse d'impact](analyse-d-impact.md) : responsables et échéances du plan d'action,
  conclusion, validation.

## Contrats et décisions

- [ ] Compléter l'identité de LED Initiatives SARL (adresse, RCCM, Id. Nat., NIF, directeur de
  la publication, contact données personnelles) dans les textes juridiques : voir
  [docs/juridique](../juridique/README.md).

- [ ] Choisir l'hébergeur et le pays du serveur. Hors de l'Union européenne, documenter le
  transfert (clauses contractuelles types, ou décision d'adéquation).
- [ ] Signer un contrat de sous-traitance (DPA) avec chaque service actif : hébergeur,
  Anthropic et Voyage AI si l'IA est utilisée, Twilio, Africa's Talking ou Meta selon les
  canaux, fournisseur SMTP. Ranger les liens dans [sous-traitants](sous-traitants.md).
- [ ] Décider, espace par espace, si l'IA est utilisée (page *Données personnelles*).
- [ ] Écrire la phrase d'information de l'accusé de réception des SMS, dans la langue des
  communautés (page *Données personnelles*).
- [ ] WhatsApp : accepter les conditions de la WhatsApp Business Platform et le DPA de Meta
  dans le Business Manager, et former les équipes à demander et noter l'accord WhatsApp des
  personnes rencontrées hors WhatsApp (case sur la fiche du retour). Guide :
  [docs/messagerie](../messagerie/guide-whatsapp-meta.md).

## Réglages du serveur (`.env`)

- [ ] `SECRET_KEY` aléatoire d'au moins 32 caractères, gardée hors du serveur : elle chiffre le
  contact des plaignants. Pour la changer, suivre le [README](../../README.md#données-personnelles-rgpd).
- [ ] `BACKUP_PASSPHRASE` gardée hors du serveur : sans elle, les sauvegardes sont illisibles.
- [ ] `REDIS_PASSWORD` renseigné.
- [ ] `BACKUP_COPY_CMD` configuré, puis une restauration testée.
- [ ] Une seule fois sur un serveur existant :
  `docker compose exec api python -m app.scripts.strip_metadata` (photos déposées avant le
  retrait des métadonnées).
