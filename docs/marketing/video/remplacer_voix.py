"""Remplace la voix d'une vidéo déjà montée, sans refaire l'image.

Usage : python remplacer_voix.py fr|en DOSSIER_VOIX ENTREE.mp4 SORTIE.mp4 DEBIT_AUDIO
DOSSIER_VOIX contient s1.wav … s11.wav (mono, 24 kHz). Les débuts de phrase viennent des
sous-titres 16:9 en place ; leurs fins sont recalculées et les fichiers .srt réécrits.
La musique est resynthétisée (music.py), l'image est copiée telle quelle.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, resample_poly, sosfiltfilt

ICI = Path(__file__).parent
SR = 48000
ORDRE = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s11", "s9", "s10"]


def horodatage(x):
    ms = round(x * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


langue, voix, entree, sortie, debit = sys.argv[1:6]
suf = "-en" if langue == "en" else ""
textes = json.loads((ICI / ("vo_texts_en.json" if suf else "vo_texts.json")).read_text())
srt = ICI / f"sous-titres-16x9{suf}.srt"
debuts = [int(m) * 60 + float(s.replace(",", ".")) for m, s in re.findall(r"00:(\d\d):(\d\d,\d{3}) -->", srt.read_text())]
duree = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=duration", "-of", "csv=p=0", entree], text=True))
tmp = Path(tempfile.mkdtemp())
subprocess.run([sys.executable, ICI / "music.py", str(duree), tmp / "m.wav"], check=True)
mus, _ = sf.read(tmp / "m.wav")
n = len(mus)
vo, duck, lignes = np.zeros(n), np.zeros(n), []
coupe_bas = butter(2, 70, "highpass", fs=SR, output="sos")
for i, (k, d) in enumerate(zip(ORDRE, debuts)):
    s, sr = sf.read(Path(voix) / f"{k}.wav")
    s = sosfiltfilt(coupe_bas, resample_poly(s, SR, sr))
    actif = np.abs(s) > 0.02 * np.max(np.abs(s))
    s *= 0.1 / np.sqrt(np.mean(s[actif] ** 2))  # même niveau pour chaque phrase
    f = int(0.02 * SR)
    s[:f] *= np.linspace(0, 1, f)
    s[-f:] *= np.linspace(1, 0, f)
    a = int(d * SR)
    limite = debuts[i + 1] if i + 1 < len(debuts) else duree - 1
    if d + len(s) / SR > limite - 0.15:
        raise SystemExit(f"{k} trop longue : {len(s) / SR:.2f} s pour {limite - d:.2f} s")
    vo[a:a + len(s)] += s
    duck[max(0, a - int(0.3 * SR)):min(n, a + len(s) + int(0.4 * SR))] = 1
    lignes.append(f"{i + 1}\n{horodatage(d)} --> {horodatage(d + len(s) / SR)}\n{textes[k]}\n\n")
k = int(0.25 * SR)
duck = uniform_filter1d(duck, k, mode="constant")
vo *= 0.9 / np.max(np.abs(vo))
mix = mus * (0.32 * (1 - duck) + 0.12 * duck)[:, None] + vo[:, None]
mix /= max(1, np.max(np.abs(mix)) / 0.97)
sf.write(tmp / "a.wav", mix.astype(np.float32), SR)
for fmt in ("16x9", "9x16"):
    (ICI / f"sous-titres-{fmt}{suf}.srt").write_text("".join(lignes))
subprocess.run(
    ["ffmpeg", "-y", "-v", "error", "-i", entree, "-i", tmp / "a.wav", "-i", srt, "-map", "0:v", "-map", "1:a", "-map", "2:s",
     "-map_metadata", "0", "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", debit,
     "-c:s", "mov_text", "-metadata:s:s:0", f"language={'eng' if suf else 'fre'}", "-movflags", "+faststart", sortie], check=True)
