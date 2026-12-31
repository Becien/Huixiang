"""Small rest-pose accessory follow. Bind and topology stay fixed.
Use the nearest skin triangle for lash roots, not a frontal ray through a socket.
A ray is valid for a brow only when its original and new surface gaps are checked.
"""
import itertools
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

TRACK=('Brows','Lashes','Eye_L','Eye_R')

def _tree(p,t):return BVHTree.FromPolygons(p.tolist(),t.tolist(),all_triangles=True,epsilon=0.)

def _ray(tree,point):
    p=tree.ray_cast((float(point[0]),-500.,float(point[2])),(0.,1.,0.),1200.)
    if p[0] is None:raise ValueError('眉毛下方缺少皮面投影。')
    return p[0],p[2]

def _strain(x,y,t):
    a=x[t];b=y[t]
    r=a[:,1]-a[:,0];s=a[:,2]-a[:,0]
    n=np.cross(r,s);l=np.linalg.norm(r,axis=1);area=np.linalg.norm(n,axis=1)
    if min(l.min(),area.min())<1e-10:raise ValueError('附件存在退化三角面。')
    tx=b[:,1]-b[:,0];ty=b[:,2]-b[:,0]
    m=np.cross(tx,ty);size=np.linalg.norm(m,axis=1)
    e=tx/l[:,None]
    f=(ty-e*((r*s).sum(1)/l)[:,None])/(area/l)[:,None]
    sing=np.linalg.svd(np.stack((e,f),1),compute_uv=False)
    cos=((n*m).sum(1)/(area*np.maximum(size,1e-10))).min()
    ar=size/area
    return dict(peak_mm=float(np.max(np.linalg.norm(y-x,axis=1))),singular=[float(sing.min()),float(sing.max())],
                area=[float(ar.min()),float(ar.max())],cos=float(cos))

def _float(p):
    return (p*.001).astype(np.float32).astype(float)*1e3

def adapt(base,new,T,pieces,triangles,*,patches=None):
    oldf,newf=_tree(base,T),_tree(new,T)
    original={k:_tree(pieces[k],triangles[k]) for k in TRACK}
    oldpairs={k:set(oldf.overlap(original[k])) for k in TRACK}
    report={};moved={}
    if np.array_equal(base,new):
        return {k:pieces[k].copy() for k in TRACK},{'follow':False}
    # Brows keep X and Z, and their own measured depth gap, per vertex.
    adj=pieces['Brows'].copy()
    before=[];gaps=[]
    for j,v in enumerate(pieces['Brows']):
        a,_=_ray(oldf,v);b,_=_ray(newf,v)
        if max(abs(a.y-v[1]),abs(b.y-v[1]))>12.:
            raise ValueError('眉下定位不可靠，请减小额部形变。')
        before.append(v[1]-a.y)
        adj[j,1]+=b.y-a.y
    moved['Brows']=_float(adj)
    for p in moved['Brows']:gaps.append(p[1]-_ray(newf,p)[0].y)
    err=float(np.max(np.abs(np.array(gaps)-before)))
    if err>.001:raise ValueError('眉下间距未能保持。')
    report['brow_gap_error_mm']=err
    report['brow_front_clearance_mm']=[float(min(-np.array(gaps))),float(max(-np.array(gaps)))]
    # Coincident rim points sometimes need sub-pixel clearance. Fade the
    # clearance to zero away from the edited region and at lower-eye overlays.
    eyes=('Eye_L','Eye_R')
    neighbors={k:_tree(pts,triangles[k]) for k,pts in pieces.items() if k not in TRACK}
    initial={(k,j):set(original[k].overlap(g)) for k in eyes for j,g in neighbors.items()}
    affected=base[np.linalg.norm(new-base,axis=1)>.001]
    def proximity(x):
        if len(affected)==0:return np.zeros(len(x))
        d=np.min(np.linalg.norm(x[:,None,:]-affected[None,:,:],axis=2),axis=1)
        return np.clip((18.-d)/8.,0,1)
    taper={k:proximity(pieces[k]) for k in eyes}
    for k in eyes:
        if patches is not None:
            taper[k][~np.isin(np.arange(len(taper[k])),patches[k])]=0.
        for j,g in neighbors.items():
            for i,_ in initial[k,j]:taper[k][triangles[k][i]]=0.
            for i,p in enumerate(pieces[k]):
                if g.find_nearest(Vector(p),.03)[0] is not None:taper[k][i]=0.
    clearance=(0.,.001,.002,.003,.005,.008,.010) if patches is None else (0.,.00002,.00004,.00008,.00012,.0002,.0003,.00045,.0006,.0008,.00092)
    for eye_shift in clearance:
        cards={k:_float(pieces[k]+taper[k][:,None]*[0.,eye_shift,0.]) for k in eyes}
        trees={k:_tree(p,triangles[k]) for k,p in cards.items()}
        if any(set(newf.overlap(trees[k]))-oldpairs[k] for k in eyes):continue
        if any(set(trees[k].overlap(g))-initial[k,j] for k in eyes for j,g in neighbors.items()):continue
        moved.update(cards)
        break
    else:raise ValueError('眼片与面壳或眼周附件接触增加。请降低额角精修量。')
    report['eye_clearance_mm']=eye_shift
    # Lash transport only near the host. The barycentric displacement is
    # evaluated in the rest surface rather than treating both eye holes as filled.
    q=pieces['Lashes'];t=triangles['Lashes']
    proposal=q.copy();distances=[]
    for i,p in enumerate(q):
        contact,n,k,d=oldf.find_nearest(Vector(p))
        distances.append(d)
        if d>=2. or np.max(abs(new[T[k]]-base[T[k]]))<=1e-7:continue
        where=T[k];a=tuple(map(Vector,base[where]));b=tuple(map(Vector,new[where]))
        dv=np.asarray(barycentric_transform(contact,*a,*b)-contact)
        fraction=min(1.,max(0.,(d-.5)/1.5))
        proposal[i]+=dv*(1.-fraction*fraction*(3.-2.*fraction))
    fixed={k:_tree(p,triangles[k]) for k,p in moved.items()}
    lash_old={k:set(original['Lashes'].overlap(original[k])) for k in fixed}
    for offset in (0.,.001,.002,.005,.010,.015,.020,.030,.040,.055,.070,.080,.095,.10):
        lash=_float(proposal-[0.,offset,0.]);tree=_tree(lash,t)
        if set(newf.overlap(tree))-oldpairs['Lashes']:continue
        if any(set(tree.overlap(o))-lash_old[k] for k,o in fixed.items()):continue
        moved['Lashes']=lash;report['lash_clearance_mm']=offset
        break
    if 'Lashes' not in moved:raise ValueError('睫根与眼片或皮面出现新的相交，已拒绝该组合。')
    root=np.asarray(distances)<.15
    nearest=np.array([newf.find_nearest(Vector(p))[3] for p in moved['Lashes']])
    report['root_samples']=int(sum(root))
    report['lash_near_gap_growth_mm']=float(np.max((nearest-distances)[root],initial=0))
    if report['lash_near_gap_growth_mm']>.20:raise ValueError('睫根离肤过多，已拒绝。')
    by={}
    for k,v in moved.items():
        a=_strain(pieces[k],v,triangles[k]);lo,hi=a['singular'];sm,lg=a['area']
        if lo<.70 or hi>1.35 or sm<.6 or lg>1.55 or a['cos']<=0:
            raise ValueError('附件出现拉伸或折面 '+k+str(a))
        by[k]=a
    report['geometry']=by;report['follow']=True
    return moved,report

def validate(before,after,triangles):
    a={k:_tree(p,triangles[k]) for k,p in before.items()}
    b={k:_tree(p,triangles[k]) for k,p in after.items()}
    pairs={}
    for i,j in itertools.combinations(before,2):
        if i not in TRACK and j not in TRACK:continue
        increase=set(b[i].overlap(b[j]))-set(a[i].overlap(a[j]))
        if increase:pairs[i+'/'+j]=len(increase)
    for k in TRACK:
        t=triangles[k];verts=list(map(set,t))
        inc=set(b[k].overlap(b[k]))-set(a[k].overlap(a[k]))
        count=sum(1 for i,j in inc if i<j and verts[i].isdisjoint(verts[j]))
        if count:pairs[k+'/self']=int(count)
    return pairs
