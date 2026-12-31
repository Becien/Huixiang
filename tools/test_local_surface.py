"""Standalone regression of the ACTUAL preview data/slider and provenance. No FBX writes."""
from pathlib import Path
import sys,json,base64,hashlib
import numpy as np
R=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(R))
from native53.body_topology import plan,directions,V1_COUNT as N,CENTERS,AMPLITUDES,INSET_M,A
from native53.state import NativeState,default_preset
from atelier13.native_preview import source,evaluate
def unit(v):return v/np.linalg.norm(v,axis=-1,keepdims=True)
def test():
 z=np.load(R/'assets/native_source/preview_geometry.npz')
 p=z['Body__rest'];t=z['Body__triangles'];pl=plan(t);q=source()['meshes']['Body']
 assert len(p)==N and len(q['rest'])==N+18 and len(pl.tri)==len(t)+36
 assert np.array_equal(q['rest'][:N],p)
 # Original IDs, triangles, skin, and all 275 shape keys still mean the same thing except the two edited masks.
 src=source();assert sum(len(m['deltas']) for m in src['meshes'].values())==275
 for k,d in q['deltas'].items():
  if k in AMPLITUDES:continue
  assert np.array_equal(d[:N],z['Body__'+k]) and np.array_equal(d[N:],pl.points(d[:N])[N:])
 for k in ('bone_indices','bone_weights'):
  assert np.array_equal(q[k][:N],z['Body__'+k])
 assert np.max(abs(q['bone_weights'].sum(1)-1))<2e-6
 assert np.array_equal(q['triangles'][~pl.affected[pl.parent]],t[~pl.affected])
 m=pl.spokes;dirs=directions(p,t)
 assert np.max(abs(q['rest'][N:]-pl.points(p)[N:]+INSET_M*np.array([dirs[c] for c,b in m])))<1e-7
 # Every inner ring is a closed 9-edge loop; no missing incident edges or new nonmanifold edges.
 for c in CENTERS:
  start=set(np.flatnonzero(m[:,0]==c)+N);ff=pl.tri[(pl.tri==c).any(1)]
  assert len(ff)==9 and len(set(ff.ravel())-{c})==9 and set(ff.ravel())-{c}==start
 assert len(np.unique(np.sort(pl.tri,axis=1),axis=0))==len(np.unique(np.sort(t,axis=1),axis=0))+36
 sel=np.isin(pl.tri,list(CENTERS)+m[:,1].tolist()+list(range(N,N+18))).any(1)
 # Per-triangle normal compared with its reference normal; no local turnover at rest or extremes.
 def normals(pos,tr):pp=pos[tr];return unit(np.cross(pp[:,1]-pp[:,0],pp[:,2]-pp[:,0]))
 proof={}
 for key,amp in AMPLITUDES.items():
  old=z['Body__'+key]
  mask=np.linalg.norm(q['deltas'][key],axis=1)/abs(amp)
  assert np.count_nonzero(mask)==38 and np.allclose(mask[list(CENTERS)],1) and np.allclose(mask[N:],.8) and np.allclose(mask[m[:,1]],.3)
  assert np.all((unit(q['deltas'][key][N:])*np.sign(amp)*[dirs[c] for c,b in m]).sum(1)>.999999)
  proof[key]={'oldCenterMm':float(1000*np.linalg.norm(old[CENTERS[0]])),'fullMagnitudeMm':[round(abs(amp)*1000*x,3) for x in [1,.8,.3]]}
 refnorm=normals(p,t)[pl.parent][sel]
 cosmin=1
 for s in [0,30,50,70,100]:
  st=NativeState(default_preset());st.set_controls({'CustomizeNipple':s})
  positions,_=evaluate(st.preset);xyz=positions['Body']/1000
  dot=np.sum(normals(xyz,pl.tri[sel])*refnorm,axis=1)
  cosmin=min(cosmin,dot.min());assert dot.min()>.01,(s,dot.min())
 # The *active* atlas is built from the actual render path, not the untouched raw UV list.
 atlas=json.loads((R/'atelier13/viewport_uv.json').read_text('utf8'))['Body']
 i=np.frombuffer(base64.b64decode(atlas['indices']),'<u2').reshape(-1,3)
 assert np.array_equal(i,q['triangles'])
 uv=np.frombuffer(base64.b64decode(atlas['uv']),'<f4');assert uv.size==6*len(i)
 proof.update(originalVertices=N,vertices=len(q['rest']),triangles=len(t),newTriangles=len(i),newLoop=[9,9],support=38,insetMm=INSET_M*1000,
  originalBodyMorphs=len(q['deltas']),avatarOriginalMorphs=275,localWorstNormalDot=float(cosmin))
 print(json.dumps(proof,ensure_ascii=False,indent=2))
if __name__=='__main__':test()
