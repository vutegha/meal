set -e
cd "$(dirname "$0")"
# VLANG=fr (par défaut) ou en. Les deux formats en parallèle, puis le son et l'assemblage.
L=${VLANG:-fr}; SUF=""; SLANG=fre; TITLE="Trasséo – suivi-évaluation des projets"
if [ "$L" = en ]; then SUF="-en"; SLANG=eng; TITLE="Trasséo – project monitoring and evaluation"; fi
export VLANG=$L
for F in 16x9 9x16; do python3 render.py $F video-$F$SUF.mp4 > log-$F$SUF.txt & done
wait
for F in 16x9 9x16; do
  python3 mix.py $F
  ffmpeg -y -v error -i video-$F$SUF.mp4 -i audio-$F$SUF.wav -i sous-titres-$F$SUF.srt -map 0:v -map 1:a -map 2:s -c:v copy -af loudnorm=I=-16:TP=-1.5:LRA=11 -ar 48000 -c:a aac -b:a 160k -c:s mov_text -metadata:s:s:0 language=$SLANG -metadata title="$TITLE" -movflags +faststart final-$F$SUF.mp4
done
echo ALLDONE
