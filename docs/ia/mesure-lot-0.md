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
