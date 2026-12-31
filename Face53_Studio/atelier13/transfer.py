"""Whole-head attachment binding in millimetres, using actual anatomy and triangle support."""
import numpy as np,itertools,math
from numpy.linalg import norm
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.interpolate import RBFInterpolator
from contour12 import attachments as AT
from face53 import guard as oldguard
from . import fields13
def geo(p,t):
    return BVHTree.FromPolygons(p.tolist(),t.tolist(),all_triangles=True)
def f32(x):
    return np.asarray(x*.001,dtype=np.float32).astype(float)*1000.
def groups(q,t):
    g=coo_matrix((np.ones(t.size),(t.ravel(),np.roll(t,1,axis=1).ravel())),shape=(len(q),len(q)))
    n,idx=connected_components(g,directed=False)
    return [np.flatnonzero(idx==i)for i in range(n)]
def require(test,message):
    if not test:raise ValueError(message)
def added(old,new,tris,*,allpairs=True):
    A={k:geo(x,tris[k])for k,x in old.items()}
    B={k:geo(x,tris[k])for k,x in new.items()}
    ans={}
    for i,j in itertools.combinations(A.keys(),2):
        if 'Body' in (i,j) and 'Face' not in (i,j):continue
        if not allpairs and 'Face' not in (i,j):continue
        m=set(B[i].overlap(B[j]))-set(A[i].overlap(A[j]))
        if m:ans[i+'/'+j]=sorted(m)
    for k in A:
        if k in ('PointedEars','Body'):continue
        v=tris[k]
        m=set(B[k].overlap(B[k]))-set(A[k].overlap(A[k]))
        r=[(i,j) for i,j in m if i<j and set(v[i]).isdisjoint(v[j])]
        if r:ans[k+'/self']=sorted(r)
    return ans
def planar(tree,p):
    hit=tree.ray_cast((float(p[0]),-600.,float(p[2])),(0.,1.,0.),1200.)
    if hit[0] is not None:return float(hit[0].y)
    return None
def ray_correspondence(tree,p,v,t,pts):
    out=pts.copy();mask=np.zeros(len(pts),bool)
    for j,x in enumerate(pts):
        hit=tree.ray_cast((float(x[0]),-600.,float(x[2])),(0.,1.,0.),1200.)
        if hit[0] is None or abs(hit[0].y-x[1])>24.:continue
        idx=t[hit[2]];w=bary(p[idx],np.asarray(hit[0]))
        out[j]=x+w@(v[idx]-p[idx]);mask[j]=True
    return out,mask
def bary(tri,p):
    x=tri[1]-tri[0];y=tri[2]-tri[0];v=p-tri[0]
    w=np.linalg.lstsq(np.column_stack([x,y]),v,rcond=None)[0]
    return np.r_[1.-w.sum(),w]
def push_map(p,v,t,pts):
    h=geo(p,t)
    values=[];dist=[]
    for x in pts:
        pos,_,j,length=h.find_nearest(Vector(x))
        a=t[j]
        values.append(x+bary(p[a],np.array(pos))@(v[a]-p[a]))
        dist.append(length)
    return np.array(values),np.array(dist)
def orient(p,t):
    pts=p[t];a=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
    return a/np.maximum(1e-12,norm(a,axis=1))[:,None]
def quantize(points,ref):
    raw=f32(points)
    raw[np.max(abs(points-ref),axis=1)<1.e-9]=ref[np.max(abs(points-ref),axis=1)<1.e-9]
    return raw
def change(base,tri,desired,M,*,variant='smooth',offset=0.):
    p=base['Face'];q=desired.copy();T=tri['Face']
    group=M['groups']
    oral=np.unique(T[np.isin(group,[0,1])]);nasal=np.unique(T[group==2])
    skin=T[group==10]
    mouth=p[M['mouth']].mean(0)
    rims=fields13.phys_rings(M)
    source=geo(p,skin);target=geo(q,skin)
    # The small nose graphic is not a free-moving geometric control.
    for idx in nasal:
        hit,_,i,d=source.find_nearest(Vector(p[idx]))
        v=skin[i]
        newpos=bary(p[v],np.array(hit))@q[v]
        q[idx]=newpos+(p[idx]-np.asarray(hit))
    dmouth=(q-p)[M['mouth']].mean(0)
    # Treatment is only applied to the new fields with a common carrier.
    mov=q[oral]-p[oral]
    if np.max(np.ptp(mov,axis=0))<1.e-6:
        # Preserve the true shared lip and its internal geometry in single precision.
        dmouth=np.round(dmouth*65536./1000.)*1000./65536.
        q[oral]=p[oral]+dmouth
    result={k:x.copy() for k,x in base.items()}
    result['Face']=q
    result['Fangs']=base['Fangs']+dmouth
    support=fields13.anatomy(p,dict(PointedEars=base['PointedEars'],t_PointedEars=tri['PointedEars']),M)
    root=M['used'][support['ear']]
    for side in (-1,1):
        active=root[p[root,0]*side>0]
        pos=(q-p)[active]
        if len(pos):
            at=base['PointedEars'][:,0]*side>0
            c=p[active].mean(0);d=q[active].mean(0)
            U,_,V=np.linalg.svd((p[active]-c).T@(q[active]-d))
            rot=U@V
            error=norm((p[active]-c)@rot+d-q[active],axis=1).max()
            if np.linalg.det(rot)>.99 and error<.0001:
                result['PointedEars'][at]=(base['PointedEars'][at]-c)@rot+d
    result['PointedEars']=quantize(result['PointedEars'],base['PointedEars'])
    # A local 2-D material chart represents displacement, never a target shape.
    trends={}
    for name,ring in zip(('Eye_R','Eye_L'),rims):
        eye=base[name];a=p[ring];b=q[ring];d=b-a
        vals=cKDTree(eye).query(a)
        require(max(vals[0])<.001 and len(set(vals[1]))==26,'眼片与实际26点眼缘不相合。')
        center=np.mean(a[:,[0,2]],axis=0)
        def span_matrix(points):return np.column_stack((points[:,[0,2]]-center,np.ones(len(points))))
        # Extrapolate the narrow overscan border using a least-squares affine fit
        # and the residuals over the measured ring in head space.
        D=span_matrix(a)
        affine=np.linalg.lstsq(D,d,rcond=None)[0]
        fun=RBFInterpolator(a[:,[0,2]],d-D@affine,kernel='thin_plate_spline',smoothing=.035)
        def extended(x,affine=affine,fun=fun,center=center):
            A=np.column_stack((x[:,[0,2]]-center,np.ones(len(x))))
            return x+A@affine+fun(x[:,[0,2]])
        at=extended(eye)
        active=groups(eye,tri[name])
        patch=next(ids for ids in active if vals[1][0] in ids)
        require(len(patch)==65,'眼片组件身份异常。')
        if variant=='affine':at=eye+span_matrix(eye)@affine
        if variant in ('smooth','mixed','project','blend','ray'):
            # Keep the iris art coherent with an affine eye center rather than
            # inheriting local lid wiggles.
            inner=np.setdiff1d(np.arange(len(eye)),patch)
            # Iris, highlights and their second side must share a single
            # positive affine. Per-island strain clipping would separate them.
            center3=eye[inner].mean(0)
            L=np.eye(3)
            L[[0,2],:]+=affine[:2]
            U,S,V=np.linalg.svd(L)
            if np.linalg.det(U@V)<=0:raise ValueError('眼片整体翻转')
            S=S.clip(.738,1.322)
            if S[0]*S[1]>1.49:S[:2]*=np.sqrt(1.49/(S[0]*S[1]))
            if S[1]*S[2]<.65:S[1:]*=np.sqrt(.65/(S[1]*S[2]))
            shift=span_matrix(center3[None])[0]@affine
            at[inner]=(eye[inner]-center3)@((U*S)@V)+center3+shift
        if variant in ('project','blend','ray'):
            projected,valid=ray_correspondence(source,p,q,skin,eye)
            o=np.intersect1d(np.flatnonzero(valid),patch)
            new=projected[o]
            at[o]=new if variant!='blend' else .18*at[o]+.82*new
        at[vals[1]]=b
        at[patch,1]+=offset
        result[name]=at
        trends[name]=(ring,patch,vals[1],extended)
    # Per-vertex skin contact in the true local rest surface transports untextured add-ons.
    for name in ('Brows','Lashes','DarkCircle'):
        pts=base[name];pose,dist=push_map(p,q,skin,pts)
        if variant in ('project','blend','ray'):
            projected,valid=ray_correspondence(source,p,q,skin,pts)
            if name in ('DarkCircle','Brows'):pose[valid]=projected[valid]
            if name=='Lashes' and variant=='ray':pose[valid]=projected[valid]
        if name=='Brows':
            for i,x in enumerate(pts):
                a=planar(source,x);b=planar(target,pose[i])
                if a is not None and b is not None:pose[i,1]=b+x[1]-a
        else:
            for side,(ring,patch,idx,ex)in trends.items():
                ids=np.flatnonzero(pts[:,0]*(1 if side=='Eye_L' else -1)>0)
                if name=='Lashes' and variant in ('smooth','affine','mixed'):
                    ga=ex(pts[ids]);w=np.clip(dist[ids]/6.,0.,1.)
                    pose[ids]=ga if variant=='smooth' else pose[ids]*(1-w[:,None])+ga*w[:,None]
                if name=='DarkCircle' and variant=='smooth':
                    pose[ids]=ex(pts[ids])
        result[name]=pose
    for key in result:
        if key not in ('PointedEars','Body'):result[key]=quantize(result[key],base[key])
    return result,trends
def coverage_report(base,new,tri,M):
    def prepare(x):
        mesh=[(k,role,x[k]*.001,tri[k])for k,role in [('Face','face'),('Eye_L','eye'),('Eye_R','eye'),('Lashes','lash')]]
        return dict(face=x['Face']*.001,rims=fields13.phys_rings(M),mesh=mesh)
    a=prepare(base);b=prepare(new)
    def one(angles,detail):
        old=oldguard.samples(a,angles,detail)
        now=oldguard.samples(b,angles,detail)
        def failed(k):
            st=old[k];v=now[k];n=sum(v.values());n0=max(1,sum(st.values()))
            if not n:return True
            if detail==2:return v['miss_or_backface']>st['miss_or_backface']
            return (v['miss_or_backface']>st['miss_or_backface'] and v['miss_or_backface']/n>max(.025,st['miss_or_backface']/n0+.02)) or v['eye']/n+.45<st['eye']/n0
        return dict(bad=[k for k in old if failed(k)],base=old,result=now)
    small=one((0.,40.,-40.),1);dense=one(oldguard.DENSE_ANGLES,2)
    return dict(passed=not small['bad'] and not dense['bad'],small=small,dense=dense)
