# Évaluation de l'espace client (5 décembre 2026)

Parcours de l'espace d'une organisation avec les 3 projets de démonstration (`seed_activity`) et 5 rôles (administrateur, agent terrain, lecteur, finance, chargé MEAL), sur ordinateur et sur téléphone. Captures : [docs/captures/espace-client](../captures/espace-client).

Points forts : menus adaptés à chaque rôle, accueil « Mes saisies » de l'agent terrain clair sur téléphone, tableau de bord du projet lisible.

## Priorité 1 : chiffres justes et traçabilité

1. **Tableau de bord, « Par zone » faux.** Une exécution est comptée dans toutes les zones de son projet (Rutshuru affiche 12 exécutions et 3 687 personnes, le total de l'organisation). Le filtre Zone a le même défaut (`backend/app/services/dashboard.py`). Compter chaque exécution selon son lieu réel.
2. **Le journal d'audit ne dit pas qui a agi.** Date et action seulement, 50 dernières lignes, ni filtre ni export (`AuditPanel.tsx`, `GET /orgs/{id}/audit`).
3. **Le journal ne tient pas ce qu'il annonce.** Il promet « connexions, exports », mais ni les connexions ni les exports Excel/PDF/Word des projets ne sont enregistrés.
4. **Double authentification seulement conseillée aux administrateurs d'espace.** La rendre obligatoire pour eux, comme au back-office.
5. **Ajout d'un membre avec un mot de passe choisi par l'administrateur.** Le remplacer par un lien d'invitation envoyé par e-mail.

## Priorité 2 : erreurs visibles et parcours bloqués

6. **Adresse inconnue** : page blanche « Not Found » en anglais, sans menu pour revenir.
7. **Connexion** : certaines erreurs s'affichent brutes, en anglais (« Unprocessable Content »).
8. **Rédaction** : visible dans le menu de tous les rôles avec « Voir l'option », alors que l'option est « Bientôt disponible ». Impasse.
9. **Abonnement** : « Choisir Institution » et « Payer 2 490 $US » proposés alors que cette formule est déjà active jusqu'en 2027.
10. **Formulations** : « Termes de référence rédigés par l'IA », « L'IA résume », « L'IA répond », « Résumer avec l'IA » → « Trasséo vous propose… ».

## Priorité 3 : confort

11. **Tableaux trop larges** : sur téléphone, lignes budgétaires (Prévu, Dépensé), suivi par activité et exécutions coupés à droite ; sur ordinateur, « Retirer » dépasse du cadre du budget.
12. **Page Membres** : titre « Bienvenue dans… » et consommation IA, qui irait mieux dans Abonnement.
13. **Page À faire** : le menu surligne « Projets ».
14. **Onglet du navigateur** : même titre sur toutes les pages. Les retraits de lignes budgétaires partent sans confirmation.
