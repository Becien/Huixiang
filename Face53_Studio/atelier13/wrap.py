"""Pose-independent accessory placement using the live skin, triangle IDs and measured original contacts."""
import itertools,math
import numpy as np
from numpy.linalg import norm
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix,diags,eye
from scipy.linalg import solve
from mathutils import Vector
from . import transfer as tr
from . import sheet13
from .transfer import geo,require,groups,f32
from contour12 import attachments as AT

def meshcheck(a,t):
    g=geo(a,t)
    return {(i,j)for i,j in g.overlap(g)if i<j and not np.any(t[i][:,None]==t[j][None,:])}
def relation(a,ta,b,tb):
    return set(geo(a,ta).overlap(geo(b,tb)))
def apply_lips(base,new,T,M,surface_test=None):
    idx=M['groups']
    supported=np.flatnonzero(idx<2)
    inside=np.unique(T[supported]);mouth=M['mouth']
    old=base['Face'];p=new['Face']
    # A common rigid carrier on the internal parts is preserved after storage.
    if np.max(np.ptp((p-old)[inside],axis=0))>.002:
        return dict(rigid=False)
    masks=[np.flatnonzero(idx==10),supported]
    used=np.isin(idx,(0,1,10))
    t=T[used]
    before=meshcheck(old,t)
    h=geo(p,T[idx==10])
    q0=old[mouth].mean(0);q1=p[mouth].mean(0)
    ref=old[inside]-q0
    y=ref[:,1];z=ref[:,2]
    # Keep the closed mouth as a coherent unit, pitching the internal seam
    # with the lower jaw when the lower exterior has moved posteriorly.
    best=1.e10;besttrial=None;memo={}
    cut=t[np.all(np.isin(t,inside),axis=1)]
    prevlocal=meshcheck(old,cut)
    outer=geo(old,T[idx==10]);inside0=geo(old,T[idx<2])
    allowed=set(outer.overlap(inside0))
    moves=[(0.,0.,0.,1.)]
    # Start with a proper rigid pitch, followed by small positive-volume
    # affine options only if the mouth or cheek surface would intersect.
    for lean in (.025,.05,.075,.10,.125,.15,.175,.20,.225,.25,.28,.32,.36,.40):
        c=float(np.sqrt(1.-lean*lean))
        moves.append((lean,lean,c-1,c))
        moves.extend([(lean,lean,0.,1.-.23*lean),(lean,lean*.6,0.,1.-.23*lean),(lean,0.,0.,1.-.23*lean)])
    moves.extend([(lean,lean*f,b,1.-.23*lean)for b in (.055,.11,.165,.22)
        for lean in (0.,.05,.1,.15,.185,.22,.26)for f in (.0,.6,1.)])
    moves.extend([(a,a,0.,1.)for a in (-.025,-.05,-.1,-.15)])
    for lean,roll,stretch,vertical in moves:
        if best==0:break
        # Positive-volume affine transport. No trimming, per-face hiding or offsetting the measured landmarks.
        lin=np.array([[1.,0.,0.],[0.,1.+stretch,-lean],[0.,roll,vertical]])
        target=ref@lin.T+q1
        trial=p.copy();trial[inside]=f32(target)
        if not sheet13.valid(sheet13.stretch(old,trial,T[idx<2])):continue
        # Face is stored in metres at 32 bits. Minimise contact ambiguity from rounding.
        gross=relation(trial,T[idx==10],trial,T[idx<2])-allowed
        if len(gross)>8:continue
        if surface_test is not None and not surface_test(trial):continue
        for shift in (0.,.00001,-.00001,.00003,-.00003,.00006,-.00006,.00011,-.00011,.0002,-.0002,.00033,-.00033):
            trial[inside]=f32(target+[0,shift,shift*.51])
            inc=meshcheck(trial,cut)-prevlocal
            if inc:continue
            initial_pairs=relation(trial,T[idx==10],trial,T[idx<2])-allowed
            initial_pairs={(a,b)for a,b in initial_pairs if set(T[idx==10][a]).isdisjoint(T[idx<2][b])}
            if initial_pairs:continue
            if meshcheck(trial,t)-before:continue
            besttrial=trial.copy();best=0
            memo=dict(rigid=bool(norm(lin.T@lin-np.eye(3))<1.e-7),matrix=lin.tolist(),pitch_shear=lean,shift_mm=shift,vertical_scale=float(lin[2,2]),oral_points=len(inside))
            tent=base['Fangs']-q0
            new['Fangs']=f32(tent@lin.T+q1+[0,shift,shift*.51])
            break
    if besttrial is not None:
        new['Face']=besttrial
        return memo
    return dict(rigid=True,unresolved=True)
def shift_values(steps):
    return [0.]+[s*j for j in steps for s in (-1.,1.)]
def move_group(item,tri,group,delta):
    out=item.copy();out[group]=f32(item[group]+[0.,delta,0.])
    return out
def component_targets(ob,old,now,tri,groups,attached):
    targets=[]
    for name,ids in attached:
        t=tri[name][ids] if ids is not None else tri[name]
        targets.append((geo(old[name],t),geo(now[name],t)))
    return targets
def subtri(t,ids):return np.flatnonzero(np.isin(t[:,0],ids))
def allowed_shift(name,ids,old,new,tri,targets,options):
    active=tri[name][subtri(tri[name],ids)]
    ref=geo(old[name],active)
    avoid=[(set(ref.overlap(a)),b) for a,b in targets]
    for dy in options:
        candidate=move_group(new[name],active,ids,dy)
        tree=geo(candidate,active)
        if any(set(tree.overlap(other))-pr for pr,other in avoid):continue
        new[name]=candidate;return float(dy)
    return None
def finish_eyes(old,new,t,rings):
    info={}
    for name in ('Eye_L','Eye_R'):
        k=name
        ring,ids,border,_=rings[name]
        V=t[name];T=t['Face']
        patch=V[subtri(V,ids)]
        A=geo(old['Face'],T);B=geo(new['Face'],T)
        accepted=set(A.overlap(geo(old[name],patch)))
        free=np.setdiff1d(ids,border)
        # Recess only the non-boundary interior, keeping all 26 rim anchors.
        saved=new[name].copy();found=False
        for amount in (0.,.03,.09,.18,.29,.42,.6,.9,1.3,1.8,2.5,3.5,5.,7.):
            maybe=move_group(saved,patch,free,amount)
            if amount:maybe=f32(sheet13.regularize(old[name],maybe,patch,border))
            added=set(B.overlap(geo(maybe,patch)))-accepted
            if not added and sheet13.valid(sheet13.stretch(old[name],maybe,patch)):
                new[name]=maybe;found=True;break
        info[k]={'cap_mm':float(amount) if found else None}
        # Iris and highlight islands form one optical subassembly.
        interior=np.setdiff1d(np.arange(len(old[name])),ids)
        targets=component_targets(name,old,new,t,None,[('Face',None),(name,subtri(V,ids))])
        move=allowed_shift(name,interior,old,new,t,targets,shift_values((.02,.04,.08,.12,.18,.24,.32,.4,.5,.7,.9,1.15,1.5,2.,2.6,3.4)))
        info[k]['inner_mm']=move
        m=norm(new[name][border]-new['Face'][ring],axis=1)
        info[k]['rim_gap']=float(m.max())
    # The original optional dark-circle sheets are behind the skin when switched off.
    q=old['DarkCircle'];T=t['DarkCircle'];s=geo(old['Face'],t['Face']);b=geo(new['Face'],t['Face'])
    patch=new['DarkCircle']
    for ids in groups(q,T):
        name='Eye_L' if q[ids,0].mean()>0 else 'Eye_R'
        targets=component_targets('DarkCircle',old,new,t,None,[('Face',None),(name,None)])
        d=allowed_shift('DarkCircle',ids,old,new,t,targets,shift_values((.01,.02,.04,.08,.12,.20,.32,.45,.60,.84,1.,1.3,1.7,2.,2.5,2.8,3.,3.2,3.4,3.5,3.6,3.7)))
        info[name]['dark_mm']=d
    return info
def place_lash(old,new,t):
    q=old['Lashes'];T=t['Lashes']
    items=groups(q,T);detail=[]
    # Anchor the main stroke first, then lower line, crease, and tips.
    rigid=[]
    for ids in sorted(items,key=len,reverse=True):
        name='Eye_L' if q[ids,0].mean()>0 else 'Eye_R'
        extra=[('Face',None),(name,None),('Brows',None)]
        if rigid:extra.append(('Lashes',subtri(T,np.concatenate(rigid))))
        targets=component_targets('Lashes',old,new,t,None,extra)
        dy=allowed_shift('Lashes',ids,old,new,t,targets,[0.,-.0001,-.001,-.002,-.004,-.008,-.015,-.025,-.04,-.06,-.09,-.12,-.15,-.19,-.23,-.30,-.39,-.48,-.6,-.8,-1.0,-1.25,-1.5,-1.8])
        detail.append((int(ids[0]),dy))
        rigid.append(ids)
    return detail
def lash_soft(p,target,radius):
    # The lash roots and overlapping tapered tips occupy the same local chart.
    # A local fit in X,Z eliminates discontinuities between separate patches.
    coords=p[:,(0,2)]
    dif=coords[None,:,:]-coords[:,None,:]
    ww=np.exp(-.5*(dif*dif).sum(2)/radius**2)
    ww[(p[:,0,None]*p[None,:,0])<0]=0.
    X=np.concatenate([np.ones((len(p),len(p),1)),dif],2)
    A=X.transpose(0,2,1)*ww[:,None,:]
    H=A@X+np.diag([0.,.05,.05])
    delta=np.linalg.solve(H,A@(target-p))
    return p+delta[:,0]
def finish_lash(old,new,t,raw):
    ref=old['Lashes'];T=t['Lashes'];pose=new['Lashes'].copy()
    prev=meshcheck(ref,T)
    for distance in (0.,1.6,2.8,4.2,5.6,7.,9.,12.):
        if distance:
            trial=lash_soft(ref,raw,distance)
            target=f32(sheet13.regularize(ref,trial,T,bend=.12))
            if norm(target-raw,axis=1).max()>3.8:continue
        else:target=pose
        if not sheet13.valid(sheet13.stretch(ref,target,T)) or meshcheck(target,T)-prev:continue
        new['Lashes']=target.copy()
        detail=place_lash(old,new,t)
        if all(x[1] is not None for x in detail) and not (meshcheck(new['Lashes'],T)-prev):
            return dict(radius=distance,per_part=detail,max_correction=float(norm(new['Lashes']-raw,axis=1).max()))
        # Try a common offset for each real eye. This keeps the relative
        # depth of a formerly touching lash tip against its main stroke.
        new['Lashes']=target.copy()
        detail=[]
        for sign,name in ((1,'Eye_L'),(-1,'Eye_R')):
            ids=np.flatnonzero(ref[:,0]*sign>0)
            targets=component_targets('Lashes',old,new,t,None,[('Face',None),(name,None),('Brows',None)])
            dy=allowed_shift('Lashes',ids,old,new,t,targets,[-x for x in (.0,.0001,.003,.01,.025,.06,.09,.12,.15,.19,.24,.29,.35,.45,.55,.65,.8,1.,1.25,1.5,1.8)])
            detail.append((int(ids[0]),dy))
        if all(x[1] is not None for x in detail) and not (meshcheck(new['Lashes'],T)-prev):
            return dict(radius=distance,whole=True,per_part=detail,max_correction=float(norm(new['Lashes']-raw,axis=1).max()))
    new['Lashes']=pose
    return dict(unresolved=True,per_part=place_lash(old,new,t))
def fit(old,t,q,M,style='project',offset=.00010,surface_test=None):
    new,regions=tr.change(old,t,q,M,variant=style,offset=offset)
    info={}
    info['corrections']={}
    raw_lashes=new['Lashes'].copy()
    for key in ('Brows','Lashes','DarkCircle','Eye_L','Eye_R'):
        lock=regions[key][2] if key in regions else ()
        moved=f32(sheet13.regularize(old[key],new[key],t[key],lock))
        info['corrections'][key]=float(max(norm(moved-new[key],axis=1)))
        new[key]=moved
    info['mouth']=apply_lips(old,new,t['Face'],M,surface_test)
    info['eyes']=finish_eyes(old,new,t,regions)
    info['lashes']=finish_lash(old,new,t,raw_lashes)
    z=tr.added(old,new,t)
    info['added']={k:len(m)for k,m in z.items()}
    info['pairs']=z
    info['geometry']={k:AT._strain(old[k],new[k],t[k]) for k in ('Eye_L','Eye_R','Lashes','Brows','DarkCircle','Fangs')}
    info['failed_strain']=[k for k,g in info['geometry'].items()if not sheet13.valid(g)]
    info['guard']=tr.coverage_report(old,new,t,M)
    return new,info
