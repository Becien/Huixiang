"""Exact interior overlap in head-frontal chart, local upper-lid crease only.
No new geometry. Convex linear inequalities, minimize smooth per-vertex relief;
weights and distances in mm internally. Source clearance per original graphic
triangle, not a claim that every makeup/eyelid in general must be separated.
"""
import numpy as np
from .crease_qp import solve_qp
def bary(P,T):
 a=T[1]-T[0];b=T[2]-T[0];D=a[0]*b[1]-a[1]*b[0];q=P-T[0]
 c=(a[0]*q[...,1]-a[1]*q[...,0])/D;b=(q[...,0]*b[1]-q[...,1]*b[0])/D
 return np.stack([1-b-c,b,c],axis=-1)
def clip(T,S):
 # Convex clipping by source triangle barycentric halfspaces works either winding.
 p=T.copy();Bs=bary(p,S)
 for i in range(3):
  if not len(p): return p
  d=bary(p,S)[:,i];j=np.roll(np.arange(len(p)),1);d0=d[j];inside=d>=-1e-9;prev=d0>=-1e-9;op=[]
  for k in range(len(p)):
   if inside[k]!=prev[k]:
    v=p[j[k]]+d0[k]/(d0[k]-d[k])*(p[k]-p[j[k]]);op.append(v)
   if inside[k]:op.append(p[k])
  p=np.asarray(op)
 return p
def ins(h,q,tri):
 # h = array of skin triangles. Clip actual triangles in head chart, and compute
 # exact extrema of linear depth at all polygon vertices, not only at mesh verts.
 T=h[:,:,[0,2]];D=(T[:,1,0]-T[:,0,0])*(T[:,2,1]-T[:,0,1])-(T[:,1,1]-T[:,0,1])*(T[:,2,0]-T[:,0,0])
 t=q[tri];s=t[:,[0,2]];lo=np.min(s,axis=0);hi=np.max(s,axis=0)
 ids=np.flatnonzero(np.all(np.max(T,axis=1)>=lo-1e-11,axis=1)&np.all(np.min(T,axis=1)<=hi+1e-11,axis=1)&(D>1e-12)&(h[:,:,1].min(axis=1)<=t[:,1].max()+.012)&(h[:,:,1].max(axis=1)>=t[:,1].min()-.012))
 if abs(np.linalg.det(np.array([s[1]-s[0],s[2]-s[0]])))<1e-14:raise ValueError('Crease triangle orthogonal to frontal chart')
 out=[]
 for k in ids:
  pp=clip(s,T[k])
  if len(pp)<3:continue
  br=bary(pp,s);fs=bary(pp,T[k]);out.extend(zip(br,1000*(fs@h[k,:,1]-br@t[:,1])))
 
 return out
def measure(ftris,l,t):
 return np.array([min((d for _,d in ins(ftris,l,ids)), default=np.inf) for ids in t])
def solve(anchors,fq,skintri,lt,feature,proposed):
 ids=anchors['ids'];orig=anchors['lash_rest'];base=anchors['rest'];ft=skintri
 if np.array_equal(fq,base):return proposed.copy(),dict(zero=True)
 # Preserve the existing exact candidate when trilinear out-of-plane rest margin
 # remains valid.  Small source positive margins are kept; native intended
 # deep penetration, if any, is not "fixed" on unmodified source shape.
 tt=lt[feature];reference=anchors.get('gaps')
 if reference is None:reference=measure(base[ft],orig,tt);anchors['gaps']=reference
 target=np.clip(reference,0,.20)
 proposed_gaps=measure(fq[ft],proposed,tt)
 if not np.any(proposed_gaps < np.minimum(reference,0)-.00025):return proposed.copy(),dict(active=False,min_source=reference.min(),min_before=proposed_gaps.min())
 from .upper_crease_anchor import apply,components
 label=components(lt,len(proposed));which=label[tt[:,0]];at_risk=proposed_gaps<np.minimum(reference,0)-.00025
 active_groups=np.unique(which[at_risk]);taking=np.isin(which,active_groups)
 tt=tt[taking];target=target[taking];ids=ids[np.isin(label[ids],active_groups)]
 ans=apply(anchors,fq,proposed);ans[:,0]=proposed[:,0];ans[:,2]=proposed[:,2];keep=np.ones(len(ans),bool);keep[ids]=False;ans[keep]=proposed[keep];h=fq[ft]
 L={v:i for i,v in enumerate(ids)};edges=sorted({tuple(sorted((L[i],L[j]))) for ti in tt for i,j in zip(ti,np.roll(ti,-1))});B=np.zeros((len(edges),len(ids)));B[np.arange(len(edges)),[i for i,j in edges]]=1;B[np.arange(len(edges)),[j for i,j in edges]]=-1
 H=np.eye(len(ids))+4*B.T@B
 rows=[];limits=[]
 for k,ti in enumerate(tt):
  local=[L[i]for i in ti]
  for br,gap in ins(h,ans,ti):
   # positive x[j] = forward relief in mm; skin_y - lash_y increases.
   if gap>target[k]+.01:continue
   row=np.zeros(len(ids));row[local]=np.maximum(0,br);rows.append(row);limits.append(target[k]-gap+.01)
 if rows:
  M=np.array(rows);b=np.array(limits);v=solve_qp(H,M,b)
  if np.min(M@v-b)<-.0005:raise ValueError('Unsafe native crease skin contact solve')
  ans[ids,1]-=v/1000
 else:v=None
 final=measure(h,ans,tt)
 if np.any(final<target-.001):raise ValueError('Skin clearance verification failed')
 return ans,dict(active=True,source=reference.tolist(),before=proposed_gaps.tolist(),after=final.tolist(),max_advance_mm=0 if v is None else v.max(),max_total_mm=(np.linalg.norm(proposed[ids]-ans[ids],axis=1)*1000).max())
