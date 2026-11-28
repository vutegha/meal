# ADR 0003 : options d'abonnement

- Statut : accepté
- Date : 2026-11-28

## Contexte
La facturation ne connaissait que des formules (Solo, Équipe, Institution) : une ligne `subscriptions` par espace, et les fonctions ouvertes lues dans la formule. Le module de rédaction de projets doit se vendre à part, sur n'importe quelle formule, avec ses propres crédits.

## Décision
1. Une **option** est décrite dans un catalogue `ADDONS` (`app/services/billing.py`), sur le modèle de `PLANS` : identifiant, prix mensuel et annuel, crédits compris chaque mois, fonctions ouvertes, objets d'appel IA qu'elle décompte. Première option : `project_drafting`.
2. L'état des options d'un espace est gardé sur sa ligne `subscriptions`, dans la colonne JSON `addons` (cycle, fin de période, arrêt en fin de période), et non dans une table à part. `/auth/me` lit les fonctions ouvertes de chaque espace de l'utilisateur sans en sélectionner un : `subscriptions` est pour cela hors RLS et chargée avec l'organisation. Une table `subscription_addons` aurait demandé la même exception et une requête de plus par espace.
3. Chaque paiement dit quelle option il règle (`payments.addon`, vide pour une formule). Il suit le même parcours qu'un paiement de formule : en ligne, ou annoncé puis confirmé depuis /admin, avec son reçu numéroté.
4. Une option a **sa propre période**, qui commence le jour du paiement : aucun prorata. Un nouveau paiement pendant la période la prolonge.
5. `features_of()` renvoie les fonctions de la formule plus celles des options en cours ; `require_feature()` répond 402 en nommant l'option. Une option n'ouvre rien si la formule de l'espace a expiré (état `suspended`) et reprend au renouvellement de la formule.
6. Les crédits d'une option sont comptés à part : ses objets d'appel (`DRAFTING_PURPOSES`) ne figurent pas dans `CREDIT_PURPOSES`, et inversement.
7. Le prix et les crédits de l'option viennent de la configuration (`DRAFTING_ADDON_MONTHLY_USD`, `DRAFTING_ADDON_ANNUAL_USD`, `DRAFTING_ADDON_MONTHLY_CREDITS`). Tant qu'une de ces valeurs est vide, l'option est annoncée dans le catalogue mais ne s'achète pas.

## Conséquences
- Une option ne s'achète pas pendant l'essai gratuit : elle s'ajoute à une formule payée.
- En formule à l'usage, l'option reste un abonnement au mois ou à l'année.
- Le revenu récurrent affiché dans /admin ne compte pas encore les options.
- Le plafond mensuel en dollars reste commun à l'espace ; un plafond propre à l'option sera ajouté avec les premiers appels IA du module.
