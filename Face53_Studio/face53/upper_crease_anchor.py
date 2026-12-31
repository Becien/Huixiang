"""Prototype: bind only genuine native upper crease ribbons to anterior skin triangles.
No character-target data. Correct the source eyelid graphic, not the actual free lashes.
"""
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
def components(t,n):
    # Components are original triangle graph incidence, never inferred by normals
    # or a guessed count alone. No Python package beyond numpy/Blender needed.
    adj=[set() for _ in range(n)];labels=np.full(n,-1,int)
    for a,b,c in t:adj[a].update((b,c));adj[b].update((a,c));adj[c].update((a,b))
    k=0
    for i in range(n):
        if labels[i]>=0:continue
        stack=[i];labels[i]=k
        while stack:
            a=stack.pop()
            for j in adj[a]:
                if labels[j]<0:labels[j]=k;stack.append(j)
        k+=1
    return labels
def norms(x):return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-15)
def frame(tri):
    e1=norms(tri[:,1]-tri[:,0]);n=norms(np.cross(e1,tri[:,2]-tri[:,0]));e2=norms(np.cross(n,e1));return np.stack((e1,e2,n),axis=1)
def coord(q,tri):
    a=tri[:,0];u=tri[:,1]-a;v=tri[:,2]-a;e=q-a
    uu=np.einsum('ij,ij->i',u,u);vv=np.einsum('ij,ij->i',v,v);uv=np.einsum('ij,ij->i',u,v)
    eu=np.einsum('ij,ij->i',e,u);ev=np.einsum('ij,ij->i',e,v);D=uu*vv-uv*uv
    if np.any(D<1e-20):raise ValueError('Degenerate native skin support triangle')
    b=(eu*vv-ev*uv)/D;c=(ev*uu-eu*uv)/D;return np.column_stack((1-b-c,b,c))
def bind(fq,ft,skin_mask,lq,lt,feature_mask,upper):
    prim=ft[np.asarray(skin_mask,bool)];tree=BVHTree.FromPolygons(fq,prim,all_triangles=True)
    labels=components(lt,len(lq));selected=[]
    for cc in np.unique(labels):
        member=labels[lt[:,0]]==cc
        if np.any(feature_mask[member]) and not np.all(feature_mask[member]):raise ValueError('Unrecognized mixed lash materials')
        if np.all(feature_mask[member]):
            ids=np.flatnonzero(labels==cc);p=lq[ids];sg=np.sign(np.median(p[:,0]));up=upper[int(sg>0)]
            # Topological and semantic checks; only approved original two thin upper ribbons.
            if len(ids)!=19 or np.sum(member)!=17 or not abs(sg)==1:raise ValueError('Unknown native eyelid crease component')
            if np.max(np.linalg.norm(p[:,None,:]-up[None,:,:],axis=2).min(1))>.028:raise ValueError('Crease outside upper eyelid domain')
            selected.extend(ids)
    idx=np.array(sorted(selected),dtype=int)
    if len(idx)!=38:raise ValueError('Need two genuine native crease ribbons')
    pts=lq[idx];hits=[];faces=[];modes=[]
    for p in pts:
        h,n,i,dist=tree.ray_cast(Vector([float(p[0]),float(p[1]-.040),float(p[2])]),Vector((0,1,0)),.08)
        if h is None:raise ValueError('Missing anterior skin under eyelid crease')
        if abs(h.y-p[1])>.006:raise ValueError('Eyelid crease support unexpectedly distant')
        if n.y>-.1:raise ValueError('Backfacing or oblique unexpected eyelid skin')
        hits.append(np.asarray(h));faces.append(i)
    tri=prim[np.asarray(faces)];resttri=fq[tri];hits=np.array(hits)
    bar=coord(hits,resttri)
    if np.any(bar<-.002) or np.any(bar>1.002):raise ValueError('Invalid crease barycentrics')
    rest_support=np.einsum('ni,nij->nj',bar,resttri);offset=lq[idx]-rest_support
    restF=frame(resttri);local=np.einsum('nij,nj->ni',restF,offset)
    return dict(ids=idx,tri=tri,bar=bar,local=local,rest=fq.copy(),lash_rest=lq.copy(),hits=rest_support)
def apply(b,fnew,lnew):
    if np.array_equal(fnew,b['rest']):return lnew.copy()
    tri=fnew[b['tri']];sup=np.einsum('ni,nij->nj',b['bar'],tri);frm=frame(tri)
    p=sup+np.einsum('ni,nij->nj',b['local'],frm)
    ans=lnew.copy();ans[b['ids']]=p
    return ans
