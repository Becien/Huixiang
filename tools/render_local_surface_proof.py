"""Same-camera actual source-derived ring comparison against accepted R3."""
from pathlib import Path
import sys,subprocess,types,json
import numpy as np
from PIL import Image,ImageDraw,ImageFont
R=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(R))
from native53.body_topology import plan,directions,CENTERS,round_positions
from atelier13.native_preview import source
from native53.state import NativeState
from native53.shape_driver import evaluate
# Frozen R3 topology from Git; current native size weights on both surfaces.
old=types.ModuleType('r3_frozen_body_topology');sys.modules[old.__name__]=old
exec(subprocess.check_output(['git','show','2fa68d9:Face53_Studio/native53/body_topology.py']).decode(),old.__dict__)
z=np.load(R/'assets/native_source/preview_geometry.npz');m=source()['meshes']['Body'];canonical={k:z['Body__'+k] for k in ('rest','triangles','triangle_material','bone_indices','bone_weights')};canonical['deltas']={k[len('Body__'):]:z[k] for k in z.files if k.startswith('Body__CK_')};previous=old.migrate(canonical)
st=NativeState();st.set_controls({'CustomizeBoobs':100,'CustomizeNipple':0});w=evaluate(st.preset)['mesh_weights']['Body']
def pose(mesh):
 p=mesh['rest'].copy()
 for k,val in w.items():
  if 'Detail_' not in k and val:p+=val/100*mesh['deltas'][k]
 return p
p0=pose(previous);p1=pose(m);p2=round_positions(m,p1);c=CENTERS[0]
raw=p1[m['triangles'][(m['triangles']==c).any(1)]];n=np.cross(raw[:,1]-raw[:,0],raw[:,2]-raw[:,0]).sum(0);n/=np.linalg.norm(n);u=np.cross([0,0,1],n);u/=np.linalg.norm(u);v=np.cross(n,u);rr=m['round_rings'][c];rr0=old.weight_rings(canonical['triangles'],old.plan(canonical['triangles']))[c]
size=700;canvas=Image.new('RGB',(2*size,760),'#18242d');d=ImageDraw.Draw(canvas);font=lambda n:ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',n)
d.text((25,14),'R4  /  actual topology comparison at size 100, identical orthographic camera',font=font(26),fill='white')
scale=270/max(np.max(np.abs((p1[list(rr[-1])]-p1[c])@u)),np.max(np.abs((p1[list(rr[-1])]-p1[c])@v)))
colors=['#ff817f','#ffd084','#69d4c8','#8b9ba6']
for j,(p,surf,rings,title) in enumerate([(p0,previous,rr0,'R3 / before'),(p2,m,rr,'R4 / four closed loops')]):
 t=surf['triangles'];xy=np.column_stack(((p-p1[c])@u*scale+size/2+j*size,(p-p1[c])@(-v)*scale+370));near=t[np.isin(t,[c,*sum(rings,())]).any(1)]
 for f in near:d.line([tuple(xy[i]) for i in (*f,f[0])],fill='#778795',width=2)
 for i,ring in enumerate(rings):
  edge=t[:,[[0,1],[1,2],[2,0]]].reshape(-1,2);edge=np.unique(np.sort(edge[np.isin(edge,ring).all(1)],axis=1),axis=0)
  for a,b in edge:d.line([tuple(xy[a]),tuple(xy[b])],fill=colors[i],width=4)
  for a in ring:
   x,y=xy[a];d.ellipse((x-4,y-4,x+4,y+4),fill=colors[i])
 x,y=xy[c];d.ellipse((x-6,y-6,x+6,y+6),fill=colors[0]);d.text((j*size+25,65),title,font=font(24),fill='white')
 for i,ring in enumerate(rings):
  rad=np.linalg.norm((p[list(ring)]-p[c])@np.column_stack((u,v)),axis=1);cv=100*rad.std()/rad.mean();d.text((j*size+25,645+i*24),f'Ring {i+1}: {len(ring)} vertices, radius CV {cv:.3f}%',fill=colors[i],font=font(18))
canvas.save(sys.argv[1])
