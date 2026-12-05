# Voix off anglaise (Kokoro, voix « af_heart »). Écrit vo_en_<plan>.wav et vo-en.json.
import json
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro
# Modèle : kokoro-v1.0.onnx et voices-v1.0.bin (github.com/thewh1teagle/kokoro-onnx, release model-files-v1.0)
k = Kokoro("/tmp/kok/kokoro-v1.0.onnx", "/tmp/kok/voices-v1.0.bin")
L = [
 ("s1", "Late reports. Data scattered across Excel files. Complaints left unanswered."),
 ("s2", "Meet Trasséo: monitoring and evaluation for your projects, from the project document to the final report."),
 ("s3", "Import your project document. Trasséo builds the logframe, the indicators and the budget."),
 ("s4", "For every activity, Trasséo A.I. proposes terms of reference. Your team reviews, then approves."),
 ("s5", "In the field, your agents enter data on their phones, even without a connection."),
 ("s6", "Communities reach you by WhatsApp or SMS. Trasséo sorts the complaints, and flags sensitive cases right away."),
 ("s7", "The dashboard tracks your indicators and budget in real time, with a clear summary for your donors."),
 ("s8", "Have a question? Ask your project: every answer cites its sources."),
 ("s11", "Every lesson learned is tagged by area. Trasséo A.I. turns them into concept notes that meet the real needs of communities."),
 ("s9", "French and English. Works offline. G.D.P.R. compliant. Word, PDF and Excel exports."),
 ("s10", "Trasséo. Less paperwork, more impact. Try it free, at traceo dot led initiatives dot com."),
]
d = {}
for key, t in L:
    s, sr = k.create(t, voice="af_heart", speed=1.0, lang="en-us")
    s = np.asarray(s, dtype=np.float32)
    idx = np.where(np.abs(s) > 0.01)[0]
    s = s[max(0, idx[0] - 1200):idx[-1] + 2400]
    sf.write(f"vo_en_{key}.wav", s, sr)
    d[key] = len(s) / sr
    print(key, round(d[key], 2))
json.dump(d, open("vo-en.json", "w"))
