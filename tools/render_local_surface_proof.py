"""Orthographic source-derived wireframe; color indicates actual morph-mask value."""
from pathlib import Path
from sys import path,argv
import numpy as np
from PIL import Image,ImageDraw,ImageFont
R=Path(__file__).resolve().parents[1]/'Face53_Studio';path.insert(0,str(R))
from native53.body_topology import plan,directions,V1_COUNT,CENTERS,weight_rings
from atelier13.native_preview import source
z=np.load(R/'assets/native_source/preview_geometry.npz');base=z['Body__rest'];tri=z['Body__triangles'];pl=plan(tri)
new=source()['meshes']['Body'];out=Path(argv[1]);c=CENTERS[0];norm=directions(base,tri)[c]
side=np.cross([0,0,1],norm);side/=np.linalg.norm(side);up=np.cross(norm,side)
ff=[i for i,row in enumerate(tri) if c in row];ring=set(tri[ff].ravel());rings=weight_rings(tri,pl);near=np.isin(tri,[c,*sum(rings[c][1:],())]).any(1)
W,H=1480,650;can=Image.new('RGB',(W,H),'#14202a');d=ImageDraw.Draw(can)
fonts=Path('/usr/share/fonts/truetype/dejavu')
def font(size):
 try:return ImageFont.truetype(str(fonts/'DejaVuSans.ttf'),size)
 except OSError:return ImageFont.load_default()
def label(pos,s,sz,col='#efede7'):d.text(pos,s,font=font(sz),fill=col)
label((34,20),'02   /   LOCAL SURFACE',26,'#7ad6c7');label((34,62),'Vertex 11295   |   source mesh and three-ring editable support',34)
s=.91*200/max(np.max(np.abs((base[list(rings[c][2])]-base[c])@side)), np.max(np.abs((base[list(rings[c][2])]-base[c])@up)))
colpal={1:'#fb7f7d',.9:'#f8cc77',.2:'#78dbd3'}
for j,(pos,T,S) in enumerate([(base,tri,near),(new['rest'],new['triangles'],near[pl.parent])]):
 pane=Image.new('RGB',(690,410),'#24343e');dd=ImageDraw.Draw(pane)
 pr=np.column_stack(((pos-base[c])@side*s+345,203-(pos-base[c])@up*s))
 for a,b,e in T[S]:
  pts=[tuple(pr[i]) for i in (a,b,e,a)];dd.line(pts,fill='#718792',width=2)
 if j:
  normwt=np.linalg.norm(new['deltas']['CK_Detail_Big'],axis=1)/.010
  for a,b,e in T[np.isin(T,list(range(V1_COUNT,V1_COUNT+18))).any(1)]:
   for k,l in [(a,b),(b,e),(e,a)]:
    if k>=V1_COUNT and l>=V1_COUNT:
     dd.line([tuple(pr[k]),tuple(pr[l])],fill='#fb7f7d',width=4)
  for i in sorted(set(T[S].ravel())):
   weight=round(float(normwt[i]),1)
   if weight in colpal:
    x,y=pr[i];r=8 if i==c else 5
    dd.ellipse((x-r,y-r,x+r,y+r),fill=colpal[weight])
 else:
  x,y=pr[c];dd.ellipse((x-7,y-7,x+7,y+7),fill='#fb7f7d')
 x0=34+j*720;can.paste(pane,(x0,129));label((x0,556),['Original  /  9 spokes','Revision  /  closed 9-point support loop'][j],24)
label((34,605),'Mid-edge loop inset 0.22 mm',20,'#a9bbc4')
for x,t,k in [(430,'Center + ring 1 = 1.0',1),(947,'Ring 2 0.9',.9),(1180,'Ring 3 0.2',.2)]:label((x,607),t,20,colpal[k])
can.save(out)
