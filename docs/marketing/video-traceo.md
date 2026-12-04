# Vidéo de présentation Tracéo

Vidéo promotionnelle de 84 secondes, en français, pour présenter Tracéo aux ONG et aux projets de
développement.

| Fichier | Format | Usage conseillé |
|---|---|---|
| `frontend/public/site/videos/traceo-presentation-16x9.mp4` | 1920 × 1080, 16:9, allégée pour le web (10 Mo) | site |
| `frontend/public/site/videos/traceo-presentation-poster.jpg` | 1920 × 1080 | image d'attente du lecteur vidéo |
| Fichiers du projet, `meal/video/traceo-presentation-16x9.mp4` | 1920 × 1080, pleine qualité (20 Mo) | YouTube, LinkedIn, présentations |
| Fichiers du projet, `meal/video/traceo-presentation-9x16.mp4` | 1080 × 1920, 9:16 (20 Mo) | statut WhatsApp, Reels, TikTok, Shorts |

La version verticale n'est pas dans le dépôt, pour ne pas alourdir le site.

Chaque MP4 contient la voix off, la musique et une piste de sous-titres français (désactivée par
défaut, à activer dans le lecteur). Les fichiers `.srt` sont dans `docs/marketing/video/`, pour LinkedIn ou YouTube
qui les demandent à part.

## Script et storyboard (version 16:9)

| Temps | Image | Texte à l'écran | Voix off |
|---|---|---|---|
| 0:00 – 0:06 | Fond sombre, trois lignes qui apparaissent | Rapports en retard. Données éparpillées. **Plaintes sans réponse.** | Rapports en retard. Données éparpillées dans des fichiers Excel. Plaintes restées sans réponse. |
| 0:06 – 0:14 | Le logo se dessine, nom et sous-titre | Tracéo · MEAL TRACKING SYSTEM · Le suivi-évaluation de vos projets, du document de projet au rapport final. | Voici Tracéo : le suivi et l'évaluation de vos projets, du document de projet jusqu'au rapport final. |
| 0:14 – 0:21 | Fenêtre de l'application, zoom lent sur le cadre logique | 01 Planifier · Du document au cadre logique | Importez votre document de projet. Tracéo en tire le cadre logique, les indicateurs et le budget. |
| 0:21 – 0:28 | Page des TdR, génération en cours | 02 Préparer · Des TdR pour chaque activité · Tracéo IA vous les propose ; votre équipe relit et approuve. | Pour chaque activité, Tracéo IA vous propose des termes de référence. Votre équipe relit, puis approuve. |
| 0:28 – 0:34 | Téléphone, formulaire de saisie qui défile ; pastille « Hors ligne » puis « Réseau retrouvé » | 03 Collecter · Sur le terrain, même sans réseau | Sur le terrain, vos agents saisissent les données sur leur téléphone, même sans connexion. |
| 0:34 – 0:42 | Registre des plaintes (tri automatique, cas sensible) et téléphone | Redevabilité · Chaque voix est entendue | Les communautés vous écrivent par WhatsApp ou par SMS. Tracéo trie les plaintes et signale tout de suite les cas sensibles. |
| 0:42 – 0:49 | Tableau de bord du projet | 04 Rapporter · Vos indicateurs en temps réel | Le tableau de bord suit vos indicateurs et votre budget en temps réel, avec une synthèse claire pour vos bailleurs. |
| 0:49 – 0:54 | « Demander au projet », réponse avec sources | Interroger · Demandez à votre projet | Une question ? Demandez à votre projet : la réponse cite ses sources. |
| 0:54 – 1:03 | Leçons apprises classées par zone (#Rutshuru, #Masisi, #Goma), puis note conceptuelle dont l'approche s'appuie sur ces leçons ; pastille « Tracéo IA · idées de projets » | Apprendre · Des leçons aux notes conceptuelles | Chaque leçon apprise est classée par zone. Tracéo IA en tire des notes conceptuelles qui répondent aux besoins réels des communautés. |
| 1:03 – 1:12 | Six cartes qui apparaissent | Pensé pour le terrain : FR · EN, Hors ligne, RGPD, Word · PDF · Excel, WhatsApp · SMS, Tracéo IA | Bilingue français et anglais. Utilisable hors ligne. Conforme au RGPD. Exports Word, PDF et Excel. |
| 1:12 – 1:24 | Logo, accroche, bouton, adresse | Moins d'administratif, **plus d'impact.** · Essai gratuit de 14 jours · **www.traceo.ledinitiatives.com** · Sans carte bancaire · Une solution LED Initiatives | Tracéo. Moins d'administratif, plus d'impact. Essayez-le gratuitement sur traceo.ledinitiatives.com. |

Charte : Kivu `#0F5F58`, Lagon `#1A9C91`, Mangue `#E59A2F`, Encre `#17242A`, Brume `#EEF3F2` ;
titres en Bricolage Grotesque, textes en Inter.

## Comment elle est faite

- **Images** : captures réelles de l'application (projet de démonstration « Résilience économique
  des ménages au Nord-Kivu »), sans le bandeau « activez la double authentification ». Le plan
  « Collecter » et les plans « Planifier » et « Rapporter » ont été pris le 3 décembre 2026 sur le
  code de `main` ; les plans TdR, plaintes et « Demander au projet » reprennent des captures faites
  pendant les lots IA, quand la base de démonstration contenait des plaintes et des questions.
- **Voix off** : voix de synthèse française (modèle libre Kokoro, voix « ff_siwis »). Elle est
  correcte mais reste une voix de synthèse : pour une diffusion large, faites lire le même texte par
  une vraie voix et remplacez la piste audio (voir plus bas).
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
5. `renderall.sh` : enchaîne tout et assemble les MP4 finaux.

Pour une voix enregistrée par une personne : enregistrer chaque phrase du tableau dans
`vo_s1.wav` … `vo_s10.wav`, mettre leurs durées en secondes dans `vo.json`, puis lancer
`renderall.sh` : la durée des plans suit celle des phrases.
