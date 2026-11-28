# ADR 0004 : module Rédaction de projets, autonome des données MEAL

- Statut : accepté
- Date : 2026-11-28

## Contexte
Le module Rédaction de projets (ticket #21) aide une équipe à préparer notes conceptuelles et propositions avec un agent IA. Il se vend comme option (ADR 0003). Il ne doit jamais modifier un projet, un cadre logique, un indicateur ou une donnée de suivi : une proposition n'est pas encore un projet.

## Décision
1. Le module a **ses propres tables**, toutes sous RLS : `drafts` (le brouillon et sa fiche), `draft_sections` (une ligne par section, avec son état et la proposition en attente) et `draft_section_versions` (chaque texte retenu). Aucune ne référence une table MEAL ; seuls `organizations` et `users` sont liés.
2. Le module **n'écrit dans aucune table MEAL**. Il n'écrit qu'en dehors des siennes que dans la trace commune : `jobs`, `ai_calls` et `audit_logs`. Un test le vérifie en comparant le nombre de lignes de chaque table avant et après un parcours complet.
3. La lecture des données de l'organisation (leçons, résultats, rapports validés) arrive à l'étape 3, en **lecture seule**, par des fonctions dédiées qui ne voient que ce que l'utilisateur a le droit de voir.
4. **Rien n'est retenu sans validation humaine.** L'IA remplit `draft_sections.proposal` ; seul un administrateur ou un chef de projet l'accepte, telle quelle ou retouchée. Le texte écrit par un chargé MEAL devient lui aussi une proposition à valider. Chaque texte retenu ajoute une version, avec son origine (`ai`, `ai_edited`, `human`).
5. **Accès par l'option** : toutes les routes `/orgs/{org_id}/drafting/...` répondent 402 sans l'option. Après son retrait, un espace qui a des brouillons les garde en lecture seule (`editable: false`) ; toute écriture reçoit 402.
6. **Crédits** : chaque rédaction ou réécriture d'une section est un appel `drafting_section`, décompté sur les crédits de l'option.
7. **Droits** : administrateur et chef de projet rédigent, valident et gèrent (archivage, suppression) ; chargé MEAL rédige ; finance et lecteur consultent ; agent de terrain n'a pas accès.

## Conséquences
- Passer d'une proposition financée à un projet MEAL sera un geste explicite de l'utilisateur, par l'API MEAL habituelle, jamais un effet de bord du module.
- Le prompt de rédaction reçoit la fiche, l'idée et les sections validées comme des données (règle commune `prompts/common.py`) : un texte déposé ne peut pas changer les consignes de l'agent.
