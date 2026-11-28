# ADR 0004 : module de rédaction de projets

- Statut : accepté
- Date : 2026-11-28

## Contexte
Les organisations veulent rédiger leurs notes conceptuelles et leurs propositions de projet avec l'aide d'un agent IA. Ce travail vient avant un projet : il n'appartient à aucun projet du suivi-évaluation, et il se vend en option (ADR 0003). Un texte produit par un modèle ne doit jamais partir chez un bailleur sans avoir été relu.

## Décision
1. Le module est **indépendant du cycle MEAL**. Ses tables (`drafts`, `draft_sections`, `draft_section_versions`) ne référencent ni projet, ni cadre logique, ni rapport, et aucune de ses routes n'écrit dans les tables du suivi. Elles portent `organization_id` et la même isolation par organisation (RLS) que le reste.
2. Un brouillon est une suite de **sections** créées depuis un gabarit (`DEFAULT_SECTIONS`), dans la langue du document. Chaque section garde son texte validé et l'historique de ses **versions**.
3. **Rien n'entre dans le document sans validation humaine.** Un texte, qu'il vienne de l'IA ou d'une personne, est d'abord une version « proposée ». Une section n'a qu'une proposition en attente à la fois ; l'accepter en fait le texte de la section.
4. Une version quitte l'état « proposée » de trois façons, que l'on distingue : acceptée, écartée par une personne, ou **remplacée** par une version plus récente avant d'avoir reçu une réponse. Corriger le texte de l'IA n'est pas le refuser : cette différence servira à apprendre des corrections.
5. La rédaction d'une section est une **tâche** (`jobs`, type `drafting_section`), comme les autres générations. Le modèle reçoit la note de cadrage, le plan et les sections déjà validées, jamais les données du suivi. Il n'invente pas : ce qui manque est marqué `[À compléter : …]`, ce qu'il ne peut pas établir `[À vérifier : …]`, et les deux sont listés avec la proposition.
6. L'option a **son propre plafond mensuel de dépense** (`DRAFTING_ADDON_MONTHLY_BUDGET_USD`) en plus de ses crédits : la rédaction ne consomme ni les crédits ni le budget IA de la formule, et inversement. Un appel est rangé d'un côté ou de l'autre par son objet (`ADDON_PURPOSES`). Le plafond du serveur (`AI_MONTHLY_BUDGET_USD`), lui, continue de compter toute la dépense IA de l'espace, rédaction comprise.
7. **Droits propres au module**, sans toucher aux droits MEAL : administrateur et chef de projet rédigent et valident, le chargé MEAL rédige, finance et lecteur lisent, l'agent de terrain n'y a pas accès.
8. Sans l'option (jamais achetée, arrêtée ou suspendue), les brouillons restent **lisibles et supprimables** ; créer, rédiger et valider répondent 402. L'organisation garde la main sur ses textes.

## Conséquences
- La lecture des données de l'organisation (leçons apprises, résultats, histoires de succès) pour proposer des idées arrive à l'étape suivante. Elle se fera en lecture seule, par des fonctions dédiées, et chaque consultation sera inscrite au journal.
- Une version écartée ou remplacée reste dans l'historique mais ne se restaure pas encore d'un clic : on peut la relire et la recopier.
- L'export Word et PDF d'un brouillon n'existe pas encore.
- Le gabarit des sections est le même pour toutes les organisations ; les gabarits par bailleur viendront avec les connaissances de l'organisation.
