# Lot 0 : mesurer l'IA avec la vraie clé

Toutes les fonctions IA de Trasséo ont été testées avec un modèle simulé. Ce lot les fait tourner
sur 3 à 5 vrais projets pour relever les coûts, les durées et la qualité, puis recalibrer les
crédits, les plafonds et le choix des modèles. Budget à prévoir : quelques dollars.

## 1. Préparer

1. Créer une clé sur la console Anthropic (compte de l'éditeur), avec une limite de dépense
   mensuelle basse (par exemple 20 $) pour la durée du test.
2. La mettre dans le fichier `.env` du serveur : `ANTHROPIC_API_KEY=...`, puis redémarrer :
   `docker compose up -d api worker`.
3. Fixer un plafond de dépense IA pour tout le serveur : `AI_MONTHLY_BUDGET_USD=10` dans `.env`
   (chaque formule a aussi son propre plafond). Les appels au-delà sont refusés proprement.

## 2. Jeu d'évaluation du tri des retours (avant tout usage réel)

```
docker compose exec api python -m app.llm.evals.feedback --runs 3
```

Coût : moins d'un centime. Attendu : **rappel des cas sensibles = 100 %** (la commande échoue
sinon). Si un cas est manqué, ne pas activer le tri automatique des SMS avant d'avoir corrigé le
prompt `feedback_classification`.

## 3. Passer de vrais projets dans chaque usage

Pour 3 à 5 projets réels (documents de proposition, cadre logique, budget) :

| Usage | Où | À noter |
|---|---|---|
| Extraction du cadre logique | Documents et IA | Exactitude des nœuds, indicateurs, budget ; citations vérifiées |
| Lecture de pages scannées | Documents et IA (PDF scanné) | Lisibilité du texte |
| TdR | TdR → Rédiger avec l'IA | Qualité, sections manquantes |
| Rapport d'activité | Exécution → rapport | Fidélité aux notes, renvois [S…] |
| Rapport périodique | Rapports | Chiffres repris tels quels |
| Tri des retours | Plaintes et retours (✨, SMS de test) | Catégorie, sensibilité |
| Tendances des retours | Plaintes et retours | Thèmes pertinents, pas d'invention |
| Synthèse du tableau de bord | Tableau de bord de l'organisation | Phrases appuyées sur les chiffres |
| Générateur de formulaires | Formulaires → Proposer avec l'IA | Questions utilisables telles quelles |
| Traduction FR ↔ EN | TdR / rapports → Traduire | Vocabulaire bailleur, mise en forme |
| Demander au projet | Tableau de bord du projet | Réponses justes et sourcées |

Noter pour chaque essai : satisfaisant / à retoucher / inutilisable, et pourquoi.

## 4. Relever les coûts et les durées

```
docker compose exec api python -m app.scripts.ai_report --days 30
docker compose exec api python -m app.scripts.ai_report --days 30 --csv /tmp/bilan-ia.csv
```

Le bilan donne, par usage et par modèle : nombre d'appels, échecs, durée médiane et 90e
centile, jetons moyens (entrée, sortie, cache lu), coût moyen et total.

## 5. Recalibrer

- **Crédits** : un crédit doit couvrir le coût moyen des usages décomptés (extraction, TdR,
  rapports, traduction) avec une marge ; ajuster `PLANS` et les packs dans
  `app/services/billing.py` si l'écart est grand.
- **Modèles** (`LLM_MODEL_*` dans `.env`) : si la lecture de pages scannées est bonne sur le
  modèle léger, passer `LLM_MODEL_OCR` sur Haiku ; si l'extraction est fiable sur Sonnet,
  envisager `LLM_MODEL_EXTRACTION=claude-sonnet-5-5`.
- **Durées** : les estimations de la barre d'avancement se recalent seules sur les tâches
  réussies de l'organisation.
- Reporter les résultats dans le document d'évaluation de l'IA (section 6.4, coûts).

## 6. Résultats de la première mesure (11 décembre 2026)

Docker local, 3 projets (RISE, PAPPI, RES-NK-01), 31 appels, aucun échec, 2,34 $ au total.

| Usage | Modèle | Appels | Durée médiane | Coût moyen | Qualité |
|---|---|---|---|---|---|
| Extraction du cadre logique (PAPPI) | Opus | 1 | 7 min 48 s | 1,67 $ | Satisfaisant : 38 nœuds, 32 indicateurs, 166 lignes de budget, 236/236 citations vérifiées |
| TdR | Sonnet | 3 | 27 s | 0,057 $ | À retoucher : 12 sections, budget et indicateurs justes, des « [À compléter] » |
| Rapport d'activité | Sonnet | 2 | 13 s | 0,024 $ | Satisfaisant |
| Rapport périodique | Sonnet | 2 | 18 s | 0,045 $ | Satisfaisant : tableaux repris tels quels |
| Traduction FR → EN | Sonnet | 3 | 19 s | 0,045 $ | Satisfaisant |
| Demander au projet | Sonnet | 9 | 4 s | 0,018 $ | Satisfaisant : chiffres exacts, sources valides |
| Générateur de formulaires | Sonnet | 3 | 11 s | 0,020 $ | Satisfaisant |
| Tri des retours | Haiku | 6 | 2 s | 0,0001 $ | Satisfaisant : 5/5 |
| Tendances des retours | Haiku | 1 | 11 s | 0,001 $ | Satisfaisant |
| Synthèse du tableau de bord | Haiku | 1 | 3 s | 0,0002 $ | Satisfaisant |

Non mesurés : lecture de pages scannées (aucun PDF scanné dans la base), extraction de RISE
(arrêtée pour rester sous 3 $).

Décisions (Serge, 11 décembre 2026) :
- L'extraction du cadre logique coûte **2 crédits** (`CREDIT_COSTS` dans
  `app/services/billing.py`). Un crédit vaut 1 à 2 $ selon la formule ; les autres usages
  décomptés coûtent au plus 0,06 $ par crédit.
- Tester l'extraction sur Sonnet et la basculer si la qualité est égale.

Test de Sonnet sur PAPPI (même document, même prompt) : 0,90 $ (−46 %), 6 min 07 s, 38 nœuds
comme Opus et même total de budget (275 583,75 $), mais **27 indicateurs sur 32** et 5 lignes
de budget (7 500 $) rattachées à la mauvaise activité (1.2.4 au lieu de 1.2.5), ce que la
vérification des citations ne repère pas. **L'extraction reste sur Opus.** À retenter après
avoir ajouté un contrôle du rattachement des lignes de budget et du nombre d'indicateurs.
