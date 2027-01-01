# Vidéo de présentation Trasséo

Vidéo promotionnelle d'environ 84 secondes, en français et en anglais, pour présenter Trasséo aux ONG et aux projets de
développement.

| Fichier | Format | Usage conseillé |
|---|---|---|
| `frontend/public/site/videos/traceo-presentation-16x9.mp4` | 1920 × 1080, 16:9, allégée pour le web (10 Mo) | site |
| `frontend/public/site/videos/traceo-presentation-poster.jpg` | 1920 × 1080 | image d'attente du lecteur vidéo |
| Fichiers du projet, `meal/video/traceo-presentation-16x9.mp4` | 1920 × 1080, pleine qualité (20 Mo) | YouTube, LinkedIn, présentations |
| Fichiers du projet, `meal/video/traceo-presentation-9x16.mp4` | 1080 × 1920, 9:16 (20 Mo) | statut WhatsApp, Reels, TikTok, Shorts |
| `frontend/public/site/videos/traceo-presentation-16x9-en.mp4` et `…-poster-en.jpg` | version anglaise, web | site en anglais |
| Fichiers du projet, `meal/video/traceo-presentation-16x9-en.mp4` et `…-9x16-en.mp4` | version anglaise, pleine qualité | diffusion en anglais |

La page d'accueil sert la vidéo de la langue choisie (clés `site.home.videoSrc` et
`site.home.videoPoster` des fichiers de traduction).

La version verticale n'est pas dans le dépôt, pour ne pas alourdir le site.

Chaque MP4 contient la voix off, la musique et une piste de sous-titres dans sa langue (désactivée par
défaut, à activer dans le lecteur). Les fichiers `.srt` sont dans `docs/marketing/video/`, pour LinkedIn ou YouTube
qui les demandent à part.

## Script et storyboard (version 16:9)

| Temps | Image | Texte à l'écran | Voix off |
|---|---|---|---|
| 0:00 – 0:06 | Fond sombre, trois lignes qui apparaissent | Rapports en retard. Données éparpillées. **Plaintes sans réponse.** | Rapports en retard. Données éparpillées dans des fichiers Excel. Plaintes restées sans réponse. |
| 0:06 – 0:14 | Le logo se dessine, nom et sous-titre | Trasséo · MEAL TRACKING SYSTEM · Le suivi-évaluation de vos projets, du document de projet au rapport final. | Voici Trasséo : le suivi et l'évaluation de vos projets, du document de projet jusqu'au rapport final. |
| 0:14 – 0:21 | Fenêtre de l'application, zoom lent sur le cadre logique | 01 Planifier · Du document au cadre logique | Importez votre document de projet. Trasséo en tire le cadre logique, les indicateurs et le budget. |
| 0:21 – 0:28 | Page des TdR, génération en cours | 02 Préparer · Des TdR pour chaque activité · Trasséo IA vous les propose ; votre équipe relit et approuve. | Pour chaque activité, Trasséo IA vous propose des termes de référence. Votre équipe relit, puis approuve. |
| 0:28 – 0:34 | Téléphone, formulaire de saisie qui défile ; pastille « Hors ligne » puis « Réseau retrouvé » | 03 Collecter · Sur le terrain, même sans réseau | Sur le terrain, vos agents saisissent les données sur leur téléphone, même sans connexion. |
| 0:34 – 0:42 | Registre des plaintes (tri automatique, cas sensible) et téléphone | Redevabilité · Chaque voix est entendue | Les communautés vous écrivent par WhatsApp ou par SMS. Trasséo trie les plaintes et signale tout de suite les cas sensibles. |
| 0:42 – 0:49 | Tableau de bord du projet | 04 Rapporter · Vos indicateurs en temps réel | Le tableau de bord suit vos indicateurs et votre budget en temps réel, avec une synthèse claire pour vos bailleurs. |
| 0:49 – 0:54 | « Demander au projet », réponse avec sources | Interroger · Demandez à votre projet | Une question ? Demandez à votre projet : la réponse cite ses sources. |
| 0:54 – 1:03 | Leçons apprises classées par zone (#Rutshuru, #Masisi, #Goma), puis note conceptuelle dont l'approche s'appuie sur ces leçons ; pastille « Trasséo IA · idées de projets » | Apprendre · Des leçons aux notes conceptuelles | Chaque leçon apprise est classée par zone. Trasséo IA en tire des notes conceptuelles qui répondent aux besoins réels des communautés. |
| 1:03 – 1:12 | Six cartes qui apparaissent | Pensé pour le terrain : FR · EN, Hors ligne, RGPD, Word · PDF · Excel, WhatsApp · SMS, Trasséo IA | Bilingue français et anglais. Utilisable hors ligne. Conforme au RGPD. Exports Word, PDF et Excel. |
| 1:12 – 1:24 | Logo, accroche, bouton, adresse | Moins d'administratif, **plus d'impact.** · Essai gratuit de 14 jours · **www.traceo.ledinitiatives.com** · Une solution LED Initiatives | Trasséo. Moins d'administratif, plus d'impact. Essayez-le gratuitement sur traceo.ledinitiatives.com. |

Charte : Kivu `#0F5F58`, Lagon `#1A9C91`, Mangue `#E59A2F`, Encre `#17242A`, Brume `#EEF3F2` ;
titres en Bricolage Grotesque, textes en Inter.

## Version anglaise

Mêmes plans, captures de l'application en anglais (dossier `shots-en/`), voix de synthèse
anglaise, « Trasséo AI » à la place de « Trasséo IA ». Voix off :

| Plan | Voix off |
|---|---|
| Accroche | Late reports. Data scattered across Excel files. Complaints left unanswered. |
| Logo | Meet Trasséo: monitoring and evaluation for your projects, from the project document to the final report. |
| 01 Plan | Import your project document. Trasséo builds the logframe, the indicators and the budget. |
| 02 Prepare | For every activity, Trasséo AI proposes terms of reference. Your team reviews, then approves. |
| 03 Collect | In the field, your agents enter data on their phones, even without a connection. |
| Accountability | Communities reach you by WhatsApp or SMS. Trasséo sorts the complaints and flags sensitive cases right away. |
| 04 Report | The dashboard tracks your indicators and budget in real time, with a clear summary for your donors. |
| Ask | Have a question? Ask your project: every answer cites its sources. |
| Learn | Every lesson learned is tagged by area. Trasséo AI turns them into concept notes that meet the real needs of communities. |
| Built for the field | French and English. Works offline. GDPR compliant. Word, PDF and Excel exports. |
| Fin | Trasséo. Less paperwork, more impact. Try it free at traceo.ledinitiatives.com. |

## Comment elle est faite

- **Images** : captures réelles de l'application (projet de démonstration « Résilience économique
  des ménages au Nord-Kivu »), sans le bandeau « activez la double authentification ». Le plan
  « Collecter » et les plans « Planifier » et « Rapporter » ont été pris le 3 décembre 2026 sur le
  code de `main` ; les plans TdR, plaintes et « Demander au projet » reprennent des captures faites
  pendant les lots IA, quand la base de démonstration contenait des plaintes et des questions.
- **Voix off** (1er janvier 2027) : voix de synthèse Qwen3-TTS 1.7B (modèle libre, Apache 2.0), plus
  naturelle que la précédente (Kokoro). Les deux voix, française et anglaise, sont inventées à partir
  d'une description écrite : elles n'imitent aucune personne réelle. Le texte lu n'a pas changé.
- **Agent IA des notes conceptuelles** : à la demande de Serge (4 décembre 2026), la vidéo le
  présente comme disponible. Au moment du montage, l'étape « Idées » du module Rédaction (idées de
  notes conceptuelles tirées des leçons apprises, `docs/prompt-redaction-projets.md`, section 4)
  n'était pas encore codée, et la note montrée est un exemple écrit dans la base de démonstration.
- **Musique** : composée et synthétisée pour cette vidéo (aucun extrait protégé), baissée
  automatiquement sous la voix.
- **Montage** : scripts Python (Pillow) et ffmpeg dans `docs/marketing/video/`.

## Refaire ou modifier la vidéo

Les scripts sont dans `docs/marketing/video/` :

1. `vo.py` : génère la voix off de chaque plan (textes dans le fichier) ; `vo2.py` refait les plans « Apprendre » et final.
2. `prep.py` : prépare les captures (retire le bandeau 2FA) dans `shots/`.
3. `render.py 16x9|9x16 sortie.mp4` : monte l'image.
4. `mix.py 16x9|9x16` : musique (`music.py`), voix et sous-titres `.srt`.
5. `renderall.sh` : enchaîne tout et assemble les MP4 finaux ; `VLANG=en bash renderall.sh` pour la version anglaise (voix : `vo_en.py`, textes des sous-titres : `vo_texts_en.json`).

### Changer seulement la voix

1. `voix_qwen.py` : invente la voix (`voix`), puis enregistre plusieurs prises de chaque phrase (`prises`).
2. Garder la meilleure prise de chaque phrase (pour le français, pauses ramenées à 0,35 s et débit × 1,05) sous `s1.wav` … `s11.wav`, dans un dossier par langue.
3. `remplacer_voix.py fr|en DOSSIER ENTREE.mp4 SORTIE.mp4 130k` : refait le son et les sous-titres, sans
   toucher à l'image. Une phrase trop longue pour son plan arrête le script.

Pour une voix enregistrée par une personne, enregistrer les phrases du tableau sous les mêmes noms et
lancer la troisième étape.

## Renommage en Trasséo (5 décembre 2026)

Les quatre vidéos ont été remontées avec le nom « Trasséo » : seuls les textes à l'écran changent
(logo, « Trasséo IA / AI », écran de fin). La voix off et la musique sont celles des versions
précédentes (« Trasséo » se prononce comme « Tracéo »), et les captures de l'application sont les
mêmes. Les captures d'origine (`shots/`, `shots-en/`) n'étant plus disponibles, les images ont été
recomposées à partir des vidéos précédentes : `render.py` a été lancé deux fois (ancien et nouveau
texte, captures remplacées par des aplats), et seuls les pixels qui diffèrent ont été remplacés,
avec un démélange par transparence là où un texte passe sur une capture. Les polices utilisées sont
Bricolage Grotesque (github.com/ateliertriay/bricolage, `fonts/ttf/`) et Inter. Dans les captures
elles-mêmes, le petit logo de la barre latérale de l'application (quelques pixels) peut encore
montrer l'ancien nom.
