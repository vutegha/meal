# Musique de fond originale, synthétisée (aucun échantillon externe) : nappe douce,
# arpège en notes pincées et pulsation légère. Usage : python music.py DUREE sortie.wav
import sys
import numpy as np
import soundfile as sf

SR = 48000
dur = float(sys.argv[1])
out = sys.argv[2]
n = int(dur * SR)
t = np.arange(n) / SR
bpm = 100
beat = 60 / bpm
bar = 4 * beat


def midi(m):
    return 440 * 2 ** ((m - 69) / 12)


# Progression (Do maj. 9, La min. 7, Fa maj. 7, Sol sus) : chaleureuse, optimiste
chords = [[48, 55, 60, 64, 67, 74], [45, 52, 57, 60, 64, 71], [41, 53, 57, 60, 64, 69], [43, 50, 55, 60, 62, 67]]
pad = np.zeros(n)
pluck = np.zeros(n)
bass = np.zeros(n)
kick = np.zeros(n)
hat = np.zeros(n)
rng = np.random.default_rng(7)

nbars = int(np.ceil(dur / bar)) + 1
for b in range(nbars):
    ch = chords[b % 4]
    s0 = int(b * bar * SR)
    L = int(bar * SR * 1.15)
    if s0 >= n:
        break
    L = min(L, n - s0)
    tt = np.arange(L) / SR
    env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar * 1.15 - tt) / 0.5)
    env = np.clip(env, 0, 1)
    for m in ch[1:]:
        f = midi(m)
        for det in (-0.12, 0.12):
            pad[s0:s0 + L] += env * np.sin(2 * np.pi * f * (1 + det / 100) * tt) * 0.05
    # basse
    fb = midi(ch[0] - 12)
    for k in range(4):
        bs = s0 + int(k * beat * SR)
        if bs >= n:
            break
        BL = min(int(beat * SR * 0.9), n - bs)
        bt = np.arange(BL) / SR
        bass[bs:bs + BL] += np.sin(2 * np.pi * fb * bt) * np.exp(-bt * 3) * 0.22
    # arpège en croches
    arp = [ch[2] + 12, ch[3] + 12, ch[4] + 12, ch[5] + 12, ch[4] + 12, ch[3] + 12, ch[2] + 12, ch[4] + 12]
    for k, m in enumerate(arp):
        ps = s0 + int(k * beat / 2 * SR)
        if ps >= n:
            break
        PL = min(int(0.6 * SR), n - ps)
        pt = np.arange(PL) / SR
        f = midi(m)
        tone = np.sin(2 * np.pi * f * pt) + 0.3 * np.sin(2 * np.pi * 2 * f * pt) + 0.1 * np.sin(2 * np.pi * 3 * f * pt)
        pluck[ps:ps + PL] += tone * np.exp(-pt * 7) * 0.06
    # pulsation
    for k in range(4):
        ks = s0 + int(k * beat * SR)
        if ks >= n:
            break
        KL = min(int(0.25 * SR), n - ks)
        kt = np.arange(KL) / SR
        fk = 50 + 70 * np.exp(-kt * 30)
        kick[ks:ks + KL] += np.sin(2 * np.pi * np.cumsum(fk) / SR) * np.exp(-kt * 14) * 0.35
        hs = ks + int(beat / 2 * SR)
        if hs < n:
            HL = min(int(0.05 * SR), n - hs)
            hat[hs:hs + HL] += rng.standard_normal(HL) * np.exp(-np.arange(HL) / SR * 90) * 0.03

# filtre passe-haut grossier pour le bruit des charlestons
hat = np.concatenate([[0], np.diff(hat)])

# Intensité : intro calme (pas de pulsation), entrée du rythme à 6 s, sortie douce
rhythm_gain = np.clip((t - 6.0) / 1.5, 0, 1) * np.clip((dur - 3.0 - t) / 2.5, 0, 1)
mix = pad + pluck * np.clip(t / 2.0, 0, 1) + (bass + kick + hat) * rhythm_gain
fade = np.clip(t / 1.0, 0, 1) * np.clip((dur - t) / 2.0, 0, 1)
mix *= fade
mix /= np.max(np.abs(mix)) + 1e-9
mix *= 0.8
stereo = np.stack([mix, mix], axis=1)
# léger élargissement : l'arpège un peu à droite
stereo[:, 1] += pluck * 0.15 * np.clip(t / 2.0, 0, 1) * fade
stereo /= np.max(np.abs(stereo)) + 1e-9
sf.write(out, (stereo * 0.8).astype(np.float32), SR)
