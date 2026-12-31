"""Surface-fit tests used for every accepted geometry change, independent from the render.
Each aperture is the actual canonical boundary loop. Projection rays are sampled
from the *deformed* rim, not from a fixed frontal sketch. No other models supported.
"""
import numpy as np, math
from mathutils.bvhtree import BVHTree
from mathutils import Vector

def inside(points,p):
    a=p;b=np.roll(p,-1,axis=0)
    x,y=points[:,0,None],points[:,1,None];ax,ay=a[:,0],a[:,1];bx,by=b[:,0],b[:,1]
    return np.count_nonzero(((ay>y)!=(by>y)) & (x<((bx-ax)*(y-ay)/(by-ay+1e-18)+ax)),axis=1)%2!=0
def samples(surface,angles=(0.,40.,-40.),detail=1):
    """Returns per-side visible eye fraction, skin/lash/behind hit, aperture leaks.
    surface is list (mesh name, role, world points, triangle indices).
    Register rim face vertex indices independently before calling.
    """
    face,idx=surface['face'],surface['rims'];ret={}
    trees=[(name,role,BVHTree.FromPolygons(q,t,all_triangles=True)) for name,role,q,t in surface['mesh'] if role in ('face','eye','lash')]
    for ang in angles:
        st,ct=math.sin(math.radians(ang)),math.cos(math.radians(ang));a=np.array([ct,st,0.]);direction=np.array([-st,ct,0.]);dr=Vector(direction)
        for side,ind in enumerate(idx):
            xyz=face[ind]; poly=np.c_[xyz@a,xyz[:,2]]; cen=poly.mean(0); pr=(poly-cen)*.86+cen
            lo,hi=pr.min(0),pr.max(0)
            xx,yy=np.meshgrid(np.linspace(lo[0],hi[0],15*detail),np.linspace(lo[1],hi[1],11*detail))
            grid=np.c_[xx.ravel(),yy.ravel()];grid=grid[inside(grid,pr)]
            h=dict(eye=0,lash=0,face_occlusion=0,miss_or_backface=0)
            for u,z in grid:
                p=u*a-direction*.45;p[2]=z;src=Vector(p);near='miss_or_backface';best=float('inf')
                for name,role,bvh in trees:
                    hit,n,i,d=bvh.ray_cast(src,dr)
                    if hit is not None and d<best:
                        best=d;near=role if role!='face' else ('face_occlusion' if n.dot(dr)<0 else 'miss_or_backface')
                h[near]+=1
            ret[f'{ang:g}/{side}']=h
    return ret
def prepare(lm,items,outputs=None):
    """Create entirely in memory; no mutation of scene. Outputs must match item order."""
    face=None;surfs=[]
    for i,(ob,role,a,m,ds) in enumerate(items):
        ob.data.calc_loop_triangles()
        t=np.array([tr.vertices[:] for tr in ob.data.loop_triangles],dtype=np.int32)
        g=a if outputs is None else outputs[i][1]
        q=g.astype(np.float64)@m[:3,:3].T+m[:3,3];surfs.append((ob.name,role,q,t))
        if role=='face':
            face=q;rest=a.astype(np.float64)@m[:3,:3].T+m[:3,3]
            ri=[np.argmin(np.linalg.norm(rest[None,:,:]-e['points'][:,None,:],axis=2),axis=1) for e in lm['eyes']]
    return dict(face=face,rims=ri,mesh=surfs)
def check(lm,items,outputs):
    # Reject newly uncovered holes and catastrophic eyelid self-occlusion. The
    # count/fraction thresholds account for samples lying close to a modeled rim
    # and the rearwards eye not meant to be exposed at oblique views.
    if '_guard_baseline' not in lm:lm['_guard_baseline']=samples(prepare(lm,items))
    base=lm['_guard_baseline'];actual=samples(prepare(lm,items,outputs))
    bad=[]
    for k,row in actual.items():
        r=base[k];n=sum(row.values());n0=sum(r.values())
        if n==0:bad.append(k+':folded aperture');continue
        leak=row['miss_or_backface']/n;r0=r['miss_or_backface']/max(1,n0)
        if row['miss_or_backface']>r['miss_or_backface'] and leak>max(.025,r0+.02):
            bad.append(k+':eye surface hole')
        if row['eye']/n+0.45<r['eye']/max(1,n0):
            bad.append(k+':excessive new skin occlusion')
    if bad:raise ValueError('眼眶与眼片适配校验未通过：'+', '.join(bad)+'。请减小组合幅度。未写入。')
    return actual


DENSE_ANGLES=(0.,30.,-30.,55.,-55.)
def check_dense(lm,items,outputs):
    """Strict additional dense per-view coverage gate before any write.

    Never relax the existing coarse gate. Where original raw geometry has
    zero misses (verified reference templates), even one new miss rejects.
    For a pre-existing raw miss, do not allow increased miss count on that
    view/side; report baseline alongside candidate rather than silently hide it.
    """
    if '_guard_dense_baseline' not in lm:
        lm['_guard_dense_baseline']=samples(prepare(lm,items),angles=DENSE_ANGLES,detail=2)
    base=lm['_guard_dense_baseline'];actual=samples(prepare(lm,items,outputs),angles=DENSE_ANGLES,detail=2);bad=[]
    for k,row in actual.items():
        if not sum(row.values()) or row['miss_or_backface']>base[k]['miss_or_backface']:
            bad.append(f"{k}: {row['miss_or_backface']} misses vs {base[k]['miss_or_backface']} neutral")
    if bad:raise ValueError('高密度眼眶五视覆盖未通过：'+', '.join(bad)+'。请减小叠加幅度。未写入。')
    return {'samples':sum(sum(x.values()) for x in actual.values()),'leak':sum(x['miss_or_backface'] for x in actual.values()),'baseline_leak':sum(x['miss_or_backface'] for x in base.values()),'rays':actual}
