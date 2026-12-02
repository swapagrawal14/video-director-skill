import numpy as np, sys
from PIL import Image, ImageFilter, ImageDraw
F=Image.open('film/skullF.png').convert('RGB'); Z=Image.open('cut/zyg_raw.png')
def edges(g):
    g=np.asarray(g.convert('L').filter(ImageFilter.GaussianBlur(1.5))).astype(float)
    return np.hypot(np.gradient(g,axis=0),np.gradient(g,axis=1))
EF=edges(F)
best=(-1,)
for s in np.arange(0.30,0.40,0.01):
    z=Z.resize((int(Z.width*s),int(Z.height*s)),Image.LANCZOS); al=np.asarray(z.getchannel('A')).astype(float)/255
    ez=np.hypot(np.gradient(al,axis=0),np.gradient(al,axis=1))
    h,w=ez.shape
    for y in range(560,660,3):
        for x in range(800,880,3):
            sc=(EF[y:y+h,x:x+w]*ez).sum()/ (ez.sum()+1e-6)
            if sc>best[0]: best=(sc,s,x,y)
print(best)
sc,s,x,y=best
z=Z.resize((int(Z.width*s),int(Z.height*s)),Image.LANCZOS)
o=F.copy().convert('RGBA'); al=z.getchannel('A'); e=al.filter(ImageFilter.FIND_EDGES)
red=Image.new('RGBA',z.size,(255,0,0,255)); o.paste(red,(x,y),e)
o.crop((700,500,1100,1000)).save('out/fit.png')
open('cut/zyg_fit.txt','w').write(f'{s} {x} {y}')
