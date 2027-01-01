"""Voix off des vidéos avec Qwen3-TTS (pip install qwen-tts). Prévoir 6 Go de mémoire.

python voix_qwen.py voix French|English           invente la voix → ref_<langue>.wav
python voix_qwen.py prises French|English 3 [s4,s6]  trois prises par phrase → prises/<langue>_<plan>_<n>.wav
"""
import json
import sys
from pathlib import Path

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

ICI = Path(__file__).parent
etape, langue = sys.argv[1:3]
REF = {
    "French": "Importez votre document de projet. Trasséo en tire le cadre logique, les indicateurs et le budget. "
    "Une question ? Demandez à votre projet : la réponse cite ses sources.",
    "English": "Import your project document. Trasséo builds the logframe, the indicators and the budget. "
    "Have a question? Ask your project: every answer cites its sources.",
}[langue]
STYLE = {
    "French": "Voix de femme française native, environ 35 ans, sans accent étranger. Voix off de film documentaire : "
    "chaleureuse, posée, naturelle, intonation vivante de conversation, léger sourire, articulation claire, "
    "enregistrement de studio proche du micro.",
    "English": "Native American English female voice, about 35 years old. Documentary narration: warm, calm, natural "
    "conversational intonation, slight smile, clear articulation, close-mic studio recording.",
}[langue]
# Ce qui s'écrit d'une façon et se dit d'une autre
DIRE = {
    "French": {"Trasséo IA": "Trasséo I.A.", "RGPD": "R.G.P.D.",
               "traceo.ledinitiatives.com": "tracéo point led initiatives point com"},
    "English": {"Trasséo AI": "Trasséo A.I.", "GDPR": "G.D.P.R.",
                "traceo.ledinitiatives.com": "traceo dot led initiatives dot com"},
}[langue]


def modele(nom):
    return Qwen3TTSModel.from_pretrained(f"Qwen/Qwen3-TTS-12Hz-1.7B-{nom}", device_map="cpu", dtype=torch.bfloat16)


if etape == "voix":
    torch.manual_seed(1)
    w, sr = modele("VoiceDesign").generate_voice_design(text=REF, language=langue, instruct=STYLE)
    sf.write(f"ref_{langue}.wav", w[0], sr)
else:
    textes = json.loads((ICI / ("vo_texts_en.json" if langue == "English" else "vo_texts.json")).read_text())
    plans = sys.argv[4].split(",") if len(sys.argv) > 4 else list(textes)
    m = modele("Base")
    ref = m.create_voice_clone_prompt(ref_audio=f"ref_{langue}.wav", ref_text=REF)
    Path("prises").mkdir(exist_ok=True)
    for n in range(int(sys.argv[3])):
        torch.manual_seed(100 + n)
        for k in plans:
            t = textes[k]
            for ecrit, dit in DIRE.items():
                t = t.replace(ecrit, dit)
            w, sr = m.generate_voice_clone(text=t, language=langue, voice_clone_prompt=ref)
            sf.write(f"prises/{langue}_{k}_{n}.wav", w[0], sr)
