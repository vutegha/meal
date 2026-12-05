import soundfile as sf, json, numpy as np
from kokoro_onnx import Kokoro
k = Kokoro("/tmp/kok/kokoro-v1.0.onnx", "/tmp/kok/voices-v1.0.bin")
L=[("s4","Pour chaque activité, Trasséo I A vous propose des termes de référence. Votre équipe relit, puis approuve."),
   ("s11","Chaque leçon apprise est classée par zone. Trasséo I A en tire des notes conceptuelles, qui répondent aux besoins réels des communautés.")]
d=json.load(open("vo.json"))
for key,t in L:
    s,sr=k.create(t,voice="ff_siwis",speed=1.0,lang="fr-fr"); s=np.asarray(s,dtype=np.float32)
    idx=np.where(np.abs(s)>0.01)[0]; s=s[max(0,idx[0]-1200):idx[-1]+2400]
    sf.write(f"vo_{key}.wav",s,sr); d[key]=len(s)/sr; print(key, round(d[key],2))
json.dump(d,open("vo.json","w"))
