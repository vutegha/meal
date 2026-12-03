import soundfile as sf, json, numpy as np
from kokoro_onnx import Kokoro
# Modèle : kokoro-v1.0.onnx et voices-v1.0.bin (github.com/thewh1teagle/kokoro-onnx, release model-files-v1.0)
k = Kokoro("/tmp/kok/kokoro-v1.0.onnx", "/tmp/kok/voices-v1.0.bin")
L = [
 ("s1","Rapports en retard. Données éparpillées dans des fichiers Excel. Plaintes restées sans réponse."),
 ("s2","Voici Tracéo : le suivi et l'évaluation de vos projets, du document de projet jusqu'au rapport final."),
 ("s3","Importez votre document de projet. Tracéo en tire le cadre logique, les indicateurs et le budget."),
 ("s4","Pour chaque activité, l'intelligence artificielle rédige les termes de référence. Votre équipe relit, puis approuve."),
 ("s5","Sur le terrain, vos agents saisissent les données sur leur téléphone, même sans connexion."),
 ("s6","Les communautés vous écrivent par Ouatsape ou par S M S. Tracéo trie les plaintes et signale tout de suite les cas sensibles."),
 ("s7","Le tableau de bord suit vos indicateurs et votre budget en temps réel, avec une synthèse claire pour vos bailleurs."),
 ("s8","Une question ? Demandez à votre projet : la réponse cite ses sources."),
 ("s9","Bilingue français et anglais. Utilisable hors ligne. Conforme au R G P D. Exports Word, PDF et Excel."),
 ("s10","Tracéo. Moins d'administratif, plus d'impact. Essayez-le gratuitement pendant quatorze jours."),
]
d={}
for key,t in L:
    s,sr=k.create(t,voice="ff_siwis",speed=1.0,lang="fr-fr")
    s=np.asarray(s,dtype=np.float32)
    # trim silence
    idx=np.where(np.abs(s)>0.01)[0]; s=s[max(0,idx[0]-1200):idx[-1]+2400]
    sf.write(f"vo_{key}.wav",s,sr); d[key]=len(s)/sr; print(key, round(d[key],2))
json.dump(d,open("vo.json","w"))
print(sum(d.values()))
