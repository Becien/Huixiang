"""Standalone regression of the ACTUAL preview data/slider and provenance. No FBX writes."""
from pathlib import Path
import sys,json,base64,hashlib
import numpy as np
R=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(R))
from native53.body_topology import plan,directions,V1_COUNT as N,CENTERS,AMPLITUDES,INSET_M,A,weight_rings,round_positions
from native53.state import NativeState,default_preset
from atelier13.native_preview import source,evaluate
def unit(v):return v/np.linalg.norm(v,axis=-1,keepdims=True)
def test():
 z=np.load(R/'assets/native_source/preview_geometry.npz')
 p=z['Body__rest'];t=z['Body__triangles'];pl=plan(t);q=source()['meshes']['Body']
 assert len(p)==N and len(q['rest'])==N+70 and len(pl.tri)==len(t)+140
 assert np.array_equal(q['rest'][:N],p)
 # Original IDs, triangles, skin, and all 275 shape keys still mean the same thing except the two edited masks.
 src=source();assert sum(len(m['deltas']) for m in src['meshes'].values())==275
 for k,d in q['deltas'].items():
  if k in AMPLITUDES:continue
  assert np.array_equal(d[:N],z['Body__'+k]) and np.array_equal(d[N:],pl.points(d[:N])[N:])
 for k in ('bone_indices','bone_weights'):
  assert np.array_equal(q.get('legacy_'+k,q[k])[:N],z['Body__'+k])
 assert np.max(abs(q['bone_weights'].sum(1)-1))<2e-6
 assert np.array_equal(q['triangles'][~pl.affected[pl.parent]],t[~pl.affected])
 m=pl.spokes;dirs=directions(p,t)
 assert np.max(abs(q['rest'][N:N+18]-pl.points(p)[N:N+18]+INSET_M*np.array([dirs[c] for c,b in m[:18]])))<1e-7
 # Every inner ring is a closed 9-edge loop; no missing incident edges or new nonmanifold edges.
 for c in CENTERS:
  start=set(np.flatnonzero(m[:,0]==c)+N);ff=pl.tri[(pl.tri==c).any(1)]
  assert len(ff)==9 and len(set(ff.ravel())-{c})==9 and set(ff.ravel())-{c}==start
 assert len(np.unique(np.sort(pl.tri,axis=1),axis=0))==len(np.unique(np.sort(t,axis=1),axis=0))+140
 rings=weight_rings(t,pl)
 affected=sorted(set(sum((list((c,*sum(rr,()))) for c,rr in rings.items()),[])))
 sel=np.isin(pl.tri,affected).any(1)
 # Compare surface normals in the same pose at slider 0, not an unrelated body
 # shape. Cross products must retain positive orientation and nonzero area.
 def normals(pos,tr):pp=pos[tr];return unit(np.cross(pp[:,1]-pp[:,0],pp[:,2]-pp[:,0]))
 proof={};expected=np.zeros(N+70)
 for c,(inner,second,third,fourth) in rings.items():
  expected[[c,*inner]]=1.;expected[list(second)]=.9;expected[list(third)]=.2
 assert len(affected)==124 and np.count_nonzero(expected)==90
 key='CK_Detail_Big';amp=AMPLITUDES[key]
 mask=np.linalg.norm(q['deltas'][key],axis=1)/amp
 assert np.allclose(mask,expected) and np.all(q['deltas']['CK_Detail_Small']==0)
 for c,rr in rings.items():
  ids=np.array([c,*sum(rr,())]);assert np.allclose(q['deltas'][key][ids],amp*expected[ids,None]*dirs[c],atol=1e-8)
 # Verify bilateral mirror of every supported coordinate and its displacement.
 left=np.array([CENTERS[0],*sum(rings[CENTERS[0]],())]);right=np.array([CENTERS[1],*sum(rings[CENTERS[1]],())]);mirror=np.array([-1,1,1])
 distances=np.linalg.norm(q['rest'][left,None,:]*mirror-q['rest'][right,:],axis=-1)
 matched=right[np.argmin(distances,axis=1)]
 assert len(np.unique(matched))==len(right) and distances.min(1).max()<5e-6
 assert np.allclose(expected[left],expected[matched])
 assert np.allclose(q['deltas'][key][left]*mirror,q['deltas'][key][matched],atol=1e-8)
 # In the local tangent-plane projection the region remains a single sheet.
 # Strictly interior crossings of independent edges are an additional failure,
 # beyond positive face-normal and area checks. Adjacent edge endpoints allowed.
 def patch_projection(xyz,c,rr):
  n=dirs[c];u=unit(np.cross([0,0,1],n));v=np.cross(n,u);xy=xyz@np.column_stack((u,v))
  tt=pl.tri[np.isin(pl.tri,[c,*sum(rr,())]).all(1)]
  a=xy[tt[:,1]]-xy[tt[:,0]];b=xy[tt[:,2]]-xy[tt[:,0]]
  cross=lambda a,b:a[...,0]*b[...,1]-a[...,1]*b[...,0]
  assert np.min(cross(a,b))>0
  edges=np.unique(np.sort(tt[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
  i,j=np.triu_indices(len(edges),1);i,j=i[np.all(edges[i,:,None]!=edges[j,None,:],axis=(1,2))],j[np.all(edges[i,:,None]!=edges[j,None,:],axis=(1,2))]
  a,b=xy[edges[i,0]],xy[edges[i,1]];c,d=xy[edges[j,0]],xy[edges[j,1]]
  assert not np.any((cross(b-a,c-a)*cross(b-a,d-a)<-1e-9)&(cross(d-c,a-c)*cross(d-c,b-c)<-1e-9))
 cosmin=1.;area_min=float('inf');max_err=0.;cases=[]
 for height in (120,160,200):
  for boob in (0,50,100,150):
   st=NativeState(default_preset());st.set_controls({'CustomizeHeight':height,'CustomizeBoobs':boob,'CustomizeNipple':0})
   positions,_=evaluate(st.preset);rest=positions['Body'];refnorm=normals(rest,pl.tri[sel])
   for val in (0,25,50,100):
    st.set_controls({'CustomizeNipple':val});positions,_=evaluate(st.preset);xyz=positions['Body'];offset=xyz-rest
    diff=np.linalg.norm(offset,axis=1);err=float(np.max(abs(diff-expected*val*.06)))
    max_err=max(max_err,err)
    assert err<.001,(boob,val,err)
    pp=xyz[pl.tri[sel]];area=np.linalg.norm(np.cross(pp[:,1]-pp[:,0],pp[:,2]-pp[:,0]),axis=1)*.5
    dot=np.sum(normals(xyz,pl.tri[sel])*refnorm,axis=1)
    cosmin=min(cosmin,float(dot.min()));area_min=min(area_min,float(area.min()))
    assert area.min()>.01 and dot.min()>0,(boob,val,dot.min(),area.min())
    for c,rr in rings.items():patch_projection(xyz,c,rr)
    cases.append({'heightCm':height,'size':boob,'value':val,'centerMm':float(diff[CENTERS[0]]),'minNormalDot':float(dot.min()),'minAreaMm2':float(area.min())})
 # Actual size endpoint circle statistics, measured in its own oriented tangent plane.
 roundness=[]
 from native53.shape_driver import evaluate as shape_evaluate
 for size in (0,50,100,150):
  st=NativeState(default_preset());st.set_controls({'CustomizeBoobs':size,'CustomizeNipple':0})
  p0=q['rest'].copy()
  for k,v in shape_evaluate(st.preset)['mesh_weights']['Body'].items():
   if k not in AMPLITUDES and v:p0+=q['deltas'][k]*v/100.
  p1=round_positions(q,p0)
  for c,rr in rings.items():
   tr=p0[pl.tri[(pl.tri==c).any(1)]];n=unit(np.cross(tr[:,1]-tr[:,0],tr[:,2]-tr[:,0]).sum(0));u=unit(np.cross([0,0,1],n));v=np.cross(n,u);axes=np.column_stack((u,v))
   for index,ring in enumerate(rr):
    a=(p0[list(ring)]-p0[c])@axes;b=(p1[list(ring)]-p1[c])@axes
    ra=np.linalg.norm(a,axis=1);rb=np.linalg.norm(b,axis=1);cv0=ra.std()/ra.mean();cv1=rb.std()/rb.mean()
    if index<3:assert cv1<cv0+1e-10
    else:assert np.array_equal(p0[list(ring)],p1[list(ring)])
    angle=np.sort(np.arctan2(b[:,1],b[:,0]));angle=np.diff(np.r_[angle,angle[0]+2*np.pi]);roundness.append({'volume':size,'center':c,'ring':index+1,'radiusCVBefore':float(cv0),'radiusCVAfter':float(cv1),'angleGapStdDegAfter':float(np.degrees(angle.std()))})
 proof.update(roundness=roundness,weights=[1,1,.9,.2,0],projectionEdgeCrossings=0,maxDisplacementErrorMm=max_err,actualCases=cases,localMinimumTriangleAreaMm2=area_min)
 # The *active* atlas is built from the actual render path, not the untouched raw UV list.
 atlas=json.loads((R/'atelier13/viewport_uv.json').read_text('utf8'))['Body']
 i=np.frombuffer(base64.b64decode(atlas['indices']),'<u2').reshape(-1,3)
 assert np.array_equal(i,q['triangles'])
 uv=np.frombuffer(base64.b64decode(atlas['uv']),'<f4');assert uv.size==6*len(i)
 proof.update(originalVertices=N,vertices=len(q['rest']),triangles=len(t),newTriangles=len(i),newLoop=[9,9,26,17],support=90,insetMm=INSET_M*1000,
  originalBodyMorphs=len(q['deltas']),avatarOriginalMorphs=275,localWorstNormalDot=float(cosmin))
 print(json.dumps(proof,ensure_ascii=False,indent=2))
if __name__=='__main__':test()
