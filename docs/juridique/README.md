# Textes juridiques

Trasséo est édité par **LED Initiatives SARL** (siège à Kinshasa, bureau à Goma, République démocratique du Congo).
Ces textes sont des **projets** : ils doivent être relus par un juriste inscrit au barreau en
RDC avant la mise en ligne publique ou la signature d'un contrat. Les passages `[entre
crochets]` sont à compléter ou à arbitrer ; sur le site, ils apparaissent surlignés tant qu'ils
restent dans le texte.

| Texte | Fichier source | Publié sur le site |
| --- | --- | --- |
| Mentions légales | [mentions-legales.md](../../frontend/src/features/site/legal/fr/mentions-legales.md) | `/mentions-legales` |
| Conditions générales d'utilisation | [cgu.md](../../frontend/src/features/site/legal/fr/cgu.md) | `/conditions-generales` |
| Licence d'utilisation | [licence.md](../../frontend/src/features/site/legal/fr/licence.md) | `/licence` |
| Licence du code source | [LICENSE](../../LICENSE) | — |
| Contrat avec les organisations partenaires | [contrat-partenaire.md](contrat-partenaire.md) | — (document à signer) |

Les trois textes publics sont des fichiers Markdown lus par le site : les modifier suffit, sans
toucher au code. L'identité de l'éditeur n'y est pas écrite en dur : les repères `{{societe}}`,
`{{siege}}`, `{{bureaux}}`, `{{capital}}`, `{{gerant}}`, `{{hebergeur}}`… sont remplis avec les
valeurs de **Back-office > Factures** (valeurs de la plateforme), les mêmes que sur les
factures. Le siège peut changer et les bureaux se listent un par ligne ; chaque ancien siège
est gardé avec sa date et cité dans les mentions légales. Un champ vide s'affiche « à
compléter ». Pour les traduire, ajouter `frontend/src/features/site/legal/en/<même nom>.md`.
Tant qu'une traduction manque, le site affiche le texte français avec un avertissement : la
version française fait foi.

## Informations à fournir

Repris de la facture LEDInX : adresse du bureau de Goma, RCCM 20-B-00343, Id. Nat.
01-932-N59916D, numéro d'impôt A2032445P, téléphones, info@ledinitiatives.com, coordonnées
RAWBANK. Il reste :

- [ ] **Dénomination sociale exacte** : la facture dit LED Initiatives / LEDInX, le compte
  bancaire est au nom de « Leadership Entrepreneuriat et Développement SARL ». Vérifier sur
  l'extrait RCCM et l'écrire telle quelle (sigle entre parenthèses si besoin).
- [ ] Adresse complète du siège à Kinshasa (et vérifier que le RCCM 20-B-00343, apparemment
  enregistré à Goma, correspond bien au siège déclaré).
- [ ] Capital social.
- [ ] Nom du gérant ou de la gérante (directeur de la publication, signataire des contrats).
- [ ] Courriel dédié aux données personnelles (sinon info@ledinitiatives.com) ; délégué à la
  protection des données (ou « non désigné »).
- [x] Nom de domaine de Trasséo : www.traceo.com (« powered by LED Initiatives »). Vérifier
  qu'il est enregistré au nom de LED Initiatives SARL.
- [ ] Hébergeur : nom, adresse, pays des serveurs (à reporter aussi dans
  [docs/rgpd/sous-traitants.md](../rgpd/sous-traitants.md)).
- [ ] Numéro mobile money pour l'annexe 3 du contrat.
- [ ] Date de version de chaque texte au moment de la mise en ligne.

## Choix commerciaux à confirmer

- Prix hors taxes ou toutes taxes comprises ; application de la TVA de 16 % (conseil fiscal).
- Absence de remboursement au prorata en cas d'arrêt d'un abonnement.
- Crédits achetés valables tant que l'espace existe, non remboursables.
- Durée de conservation après la fin d'un abonnement : 90 jours proposés.
- Contrat : reconduction tacite (option A) ou renouvellement exprès (option B) ; option de
  résiliation à la fin d'un financement ; niveau de service (99,5 %, délais de support,
  avoirs).

## Points à faire valider par un juriste

1. **Textes congolais cités** : ordonnance-loi n° 23/010 du 13 mars 2023 portant Code du
   numérique (protection des données, commerce électronique, mentions obligatoires) et
   ordonnance-loi n° 86-033 du 5 avril 1986 sur le droit d'auteur. Vérifier les références,
   les mentions et formalités qu'ils imposent (déclaration ou autorisation des traitements,
   autorité de protection des données effectivement installée).
2. **RGPD** : appliqué par précaution lorsque des clients ou des personnes suivies se trouvent
   dans l'Union européenne ; vérifier s'il faut désigner un représentant dans l'UE (article 27).
3. **Limitation de responsabilité** (CGU article 10, contrat article 14) : plafond de douze
   mois de prix, exclusions, validité face aux utilisateurs agissant à titre personnel.
4. **Juridiction** : tribunal de commerce de Kinshasa/Gombe, ou arbitrage CCJA pour les partenaires
   établis hors de RDC ; réserve des immunités des organisations internationales.
5. **Conservation des pièces comptables** : dix ans selon l'Acte uniforme OHADA relatif au
   droit comptable (à confirmer).
6. **Propriété intellectuelle** : dépôt de la marque « Trasséo » en RDC (et dans les pays visés),
   disponibilité du nom de domaine, cession des droits des développeurs et prestataires.
7. **Acceptation électronique** des CGU et force probante des journaux (CGU article 13).
8. **Clauses des bailleurs** (contrat article 18) : à compléter selon les bailleurs de chaque
   partenaire.

## Ce que l'application ne fait pas encore

- Elle n'enregistre pas la version des CGU acceptée ni sa date à l'inscription : la mention
  sous le bouton « Créer mon compte » informe, mais ne garde pas de preuve. À ajouter si le
  juriste le demande, avec une nouvelle acceptation à chaque version importante.
- Elle n'efface pas automatiquement un espace 90 jours après la fin de son abonnement :
  l'effacement se fait aujourd'hui à la main.
- La liste des composants libres et de leurs licences n'est pas encore générée ; elle est à
  produire avant la mise en ligne (licence d'utilisation, article 7).
