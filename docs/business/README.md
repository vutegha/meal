# Business plan et modèle financier de Trasséo

- [business-plan-trasseo.md](business-plan-trasseo.md) : business plan 2027-2031 (version de travail).
- `Trasseo-business-plan.docx` : la même chose en Word.
- `Trasseo-modele-financier.xlsx` : modèle financier sur 5 ans, formules vivantes. Modifier
  seulement le texte bleu de la feuille « Hypothèses » ; choisir le scénario en Hypothèses!C4.

## Régénérer

```bash
python docs/business/outils/modele_financier.py            # écrase le .xlsx (perd les saisies faites dans Excel)
sed '/^# Trasséo — Business plan 2027-2031$/d' docs/business/business-plan-trasseo.md \
  | pandoc -f markdown -o docs/business/Trasseo-business-plan.docx
python docs/business/outils/mise_en_forme_docx.py docs/business/Trasseo-business-plan.docx
```

Le fichier .xlsx généré n'a pas de valeurs en cache : Excel les calcule à l'ouverture
(ou `recalc.py` de LibreOffice).

## Pitch deck

- `Trasseo-pitch-deck.pptx` : pitch deck (16 diapos, modifiable dans PowerPoint), même contenu que le deck
  en ligne. Généré par `outils/pitch_deck_pptx.js` (pptxgenjs).
