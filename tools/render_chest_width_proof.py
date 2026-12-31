"""Same-scale technical X/Z wire projection of one local shape region."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Face53_Studio'))
from atelier13.native_preview import evaluate,source
from native53.state import NativeState
m=source()['meshes']['Body'];raw=m['rest'];env=np.clip(m['deltas']['CK_BustBreadth'][:,1]/.0034,0,1)
mask=(raw[:,0]>0)&(env>.20)
t=m['triangles'];edges=t[mask[t].all(1)][:,[[0,1],[1,2],[2,0]]].reshape(-1,2);edges=np.unique(np.sort(edges,axis=1),axis=0)
results=[]
for k in (0,50,100):
 s=NativeState();s.set_controls({'CustomizeBoobs':100,'Bust.Depth':50,'Bust.OuterWidth':k})
 p=evaluate(s.preset)[0]['Body'];results.append((k,p))
lo=np.min([p[mask][:,[0,2]].min(0) for _,p in results],axis=0);hi=np.max([p[mask][:,[0,2]].max(0) for _,p in results],axis=0)
span=hi-lo;scale=min(400/span[0],450/span[1])
im=Image.new('RGB',(1510,665),'#20242c');draw=ImageDraw.Draw(im);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',22);sub=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',15);small=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',13)
draw.text((20,12),'Independent lateral shape: one-side indexed support (volume 100, depth 50)',font=font,fill='white')
draw.text((20,44),'Same orthographic X/Z projection, crop and scale. Wire only; no textures. Width is measured at envelope > 0.20.',font=sub,fill='#b9c6d6')
for j,(key,p) in enumerate(results):
 x0=32+500*j;y0=135
 xy=np.column_stack((x0+(p[:,0]-lo[0])*scale,y0+(hi[1]-p[:,2])*scale))
 for x in np.arange(np.ceil(lo[0]/10)*10,hi[0]+1,10):
  xx=x0+(x-lo[0])*scale;draw.line((xx,y0,xx,y0+span[1]*scale),fill='#363c48')
 for z in np.arange(np.ceil(lo[1]/10)*10,hi[1]+1,10):
  yy=y0+(hi[1]-z)*scale;draw.line((x0,yy,x0+span[0]*scale,yy),fill='#363c48')
 for a,b in edges: draw.line((tuple(xy[a]),tuple(xy[b])),fill='#6d9bb3')
 x=xy[mask,0];a,b=x.min(),x.max();y=y0+span[1]*scale+24
 draw.line((a,y,b,y),fill='#f5cc73',width=3)
 for xx in (a,b):draw.line((xx,y-7,xx,y+7),fill='#f5cc73',width=3)
 draw.text((x0,90),f'Width slider: {key}',font=font,fill='white')
 draw.text((x0,y+10),f'Transverse extent: {np.ptp(p[mask,0]):.2f} mm',font=sub,fill='#f5cc73')
 draw.text((x0,635),'Grid spacing: 10 mm',font=small,fill='#b9c6d6')
im.save(sys.argv[1])
