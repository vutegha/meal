import json, sys, numpy as np, soundfile as sf, subprocess
from scipy.signal import resample_poly
FMT=sys.argv[1]
import os
EN=os.environ.get('VLANG','fr')=='en'
SUF='-en' if EN else ''
VOP='vo_en_' if EN else 'vo_'
tl=json.load(open(f'timeline-{FMT}{SUF}.json')); total=tl['total']; SR=48000
subprocess.run(['python3','music.py',str(total),f'music-{FMT}{SUF}.wav'],check=True)
mus,_=sf.read(f'music-{FMT}{SUF}.wav'); n=len(mus)
vo=np.zeros(n); duck=np.zeros(n)
srt=[]
texts=json.load(open('vo_texts_en.json' if EN else 'vo_texts.json'))
for sc in tl['scenes']:
    k=sc['key']; s,sr=sf.read(f'{VOP}{k}.wav'); s=resample_poly(s,2,1)  # 24k -> 48k
    st=int((sc['start']+0.5)*SR); e=min(n,st+len(s)); vo[st:e]+=s[:e-st]; duck[max(0,st-int(0.3*SR)):min(n,e+int(0.4*SR))]=1
    srt.append((sc['start']+0.5, sc['start']+0.5+len(s)/SR, texts[k]))
# lissage de l'enveloppe de ducking
k=int(0.25*SR); duck=np.convolve(duck,np.ones(k)/k,mode='same')
gain=0.32*(1-duck)+0.12*duck
vo=vo/np.max(np.abs(vo))*0.9
out=mus*gain[:,None]+vo[:,None]
out/=max(1,np.max(np.abs(out))/0.97)
sf.write(f'audio-{FMT}{SUF}.wav',out.astype(np.float32),SR)
def ts(x): h=int(x//3600); m=int(x%3600//60); s=x%60; return f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s-int(s))*1000)):03d}"
with open(f'sous-titres-{FMT}{SUF}.srt','w') as f:
    for i,(a,b,t) in enumerate(srt,1): f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
