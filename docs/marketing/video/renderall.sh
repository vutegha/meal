set -e
cd "$(dirname "$0")"
# Les deux formats en parallèle, puis le son et l'assemblage de chacun
for F in 16x9 9x16; do python3 render.py $F video-$F.mp4 > log-$F.txt & done
wait
for F in 16x9 9x16; do
  python3 mix.py $F
  ffmpeg -y -v error -i video-$F.mp4 -i audio-$F.wav -i sous-titres-$F.srt -map 0:v -map 1:a -map 2:s -c:v copy -af loudnorm=I=-16:TP=-1.5:LRA=11 -ar 48000 -c:a aac -b:a 160k -c:s mov_text -metadata:s:s:0 language=fre -metadata title="Tracéo – suivi-évaluation des projets" -movflags +faststart final-$F.mp4
done
echo ALLDONE
