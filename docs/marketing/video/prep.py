from PIL import Image
import numpy as np
P='/mnt/project-files/meal/'
def is_banner(px): r,g,b=px[:3]; return r>248 and 238<g<250 and 222<b<238 or (abs(r-193)<12 and abs(g-154)<12 and abs(b-101)<12)
def remove_banner(path, out, probe_x, x_from=0, max_y=1200):
    im=Image.open(path).convert('RGB'); a=np.array(im)
    rows=[y for y in range(min(max_y,a.shape[0])) if is_banner(a[y,probe_x])]
    if rows:
        # bloc contigu, avec la marge du bas du bandeau
        y0,y1=rows[0],rows[-1]
        # étendre tant que la couleur reste celle du fond du bandeau
        while y1+1<a.shape[0] and tuple(a[y1+1,probe_x][:3])==tuple(a[y1,probe_x][:3]): y1+=1
        part=a[:, x_from:]
        newpart=np.concatenate([part[:y0], part[y1+1:], np.full((y1+1-y0,)+part.shape[1:], 248, dtype=part.dtype)],axis=0)
        a=a.copy(); a[:, x_from:]=newpart
        print(out, 'bandeau', y0, y1)
    else: print(out,'aucun bandeau')
    Image.fromarray(a).save(out)
# desktop récents (2x, barre latérale ~ 2*?)
def sidebar_w(path):
    a=np.array(Image.open(path).convert('RGB'))
    y=10
    for x in range(100,a.shape[1]):
        if is_banner(a[y,x]): return x
    return 0
for src,dst in [('raw/logframe.png','shots/cadre-logique.png'),('raw/dash.png','shots/tableau-de-bord.png'),('raw/site.png','shots/site.png'),
                (P+'avancement-generation/1-tdr-avancement.png','shots/tdr.png'),(P+'tri-plaintes/2-registre-proposition.png','shots/plaintes.png'),
                (P+'demander-au-projet/1-demander-au-projet.png','shots/demander.png')]:
    sw=sidebar_w(src); w=Image.open(src).width
    remove_banner(src,dst,probe_x=int(w*0.6),x_from=sw)
remove_banner(P+'tri-plaintes/3-registre-mobile.png','shots/whatsapp-mobile.png',probe_x=40)
Image.open('raw/m-form.png').save('shots/saisie-mobile.png')
