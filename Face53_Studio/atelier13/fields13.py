"""Reusable Face53 R13 deformation fields. No role names, scans, per-character deltas or matching code.
All input positions are actual statically baked world millimetres. Positive depth means forward (-Y).
"""
import numpy as np
from numpy.linalg import norm
from functools import lru_cache
from pathlib import Path

VERSION='13.0e'
ORAL_AXES=('mouth.width','mouth.height','mouth.projection','mouth.cornerY','mouth.mentolabialProjection')
def smooth(a,b,x):
    s=np.clip((x-a)/(b-a),0.,1.);return s*s*(3.-2*s)
def tetra_bound(q,t,region):
    return np.unique(t[np.asarray(region)])
def surface_system(q,t):
    from scipy.sparse import coo_matrix
    xyz=q[t]
    D=xyz[:,1]-xyz[:,0];E=xyz[:,2]-xyz[:,0]
    area2=norm(np.cross(D,E),axis=1)
    if not np.all(area2>1.e-9):raise ValueError('源网格存在零面积。')
    mass=np.maximum(.05,np.bincount(t.ravel(),weights=np.repeat(area2/6,3),minlength=len(q)))
    a,b,c=[t[:,i]for i in range(3)]
    ii=np.r_[a,b,c];jj=np.r_[b,c,a];kk=np.r_[c,a,b]
    cot=np.sum((q[ii]-q[kk])*(q[jj]-q[kk]),axis=1)/np.tile(area2,3)*.5
    K=coo_matrix((np.r_[cot,cot,-cot,-cot],(np.r_[ii,jj,ii,jj],np.r_[ii,jj,jj,ii])),shape=(len(q),len(q))).tocsr()
    return mass,K
def bound(q,t,weight,hard):
    """Reusable screened bending extension. Hard rows are exact boundary constraints."""
    from scipy.sparse import diags
    from scipy.sparse.linalg import splu
    mass,K=surface_system(q,t);M=diags(mass);inv=diags(1./mass)
    H=(M+weight*weight*.35*K+weight**4*.07*(K.T@inv@K)).tocsr()
    free=np.flatnonzero(~hard);lock=np.flatnonzero(hard)
    lu=splu(H[free][:,free].tocsc())
    C=H[free][:,lock]
    def apply(v):
        b=v.reshape(len(q),-1)
        dst=b.copy()
        dst[free]=lu.solve(np.ascontiguousarray(b[free]*mass[free,None]-C@b[lock]))
        return dst.reshape(v.shape)
    return apply
def phys_rings(M):
    r0=np.asarray(M['loops'][1]);r1=M['mirror'][r0]
    if set(r1)!=set(M['loops'][0]):raise ValueError('无完整对侧眼缘。')
    return np.stack([M['used'][r1],M['used'][r0]])
def eye_modes(q,M):
    """A compact 3-D eye boundary frame: common opening and local bends at named points."""
    rings=phys_rings(M);v=q[rings[1]]
    h=abs(v[:,0]);outer=int(np.argmax(h))
    if abs(h[0]-h.min())>2.0 or outer<10 or outer>18:raise ValueError('当前眼眶内外角与原始登记不符。')
    # Frozen intrinsic phase. The false continuity through the opposite corner is never interpolated.
    first=np.arange(0,15);second=np.r_[0,np.arange(25,13,-1)]
    ref=M['ref'][M['loops'][1]]
    station=[]
    for part in (first,second):
        d=np.r_[0,np.cumsum(norm(np.diff(ref[part],axis=0),axis=1))]
        station.append(d/d[-1])
    dims=len(q)
    def vector(a,axis): 
        z=np.zeros((dims,3))
        for side,row in zip((-1,1),rings):
            z[row,axis]=a*(side if axis==0 else -1. if axis==1 else 1.)
        return z
    # True changes in opening, not independent upper/lower vertical translations.
    X=(v[:,0]-v[:,0].mean())/np.ptp(v[:,0])
    Z=(v[:,2]-.5*(v[:,2].max()+v[:,2].min()))/np.ptp(v[:,2])
    z=vector(20*Z,2)
    cols={'eye.growth':z,'eye.fan':vector(9.*X,0),'eye.depthSweep':vector(8.*X,1),
          'eye.crestLean':vector(8.*Z,0),'eye.capPitch':vector(7.*Z,1)}
    # Arc anchor offsets vary smoothly; all are public dimensions with signed positions.
    for ids,s,tag in zip((first,second),station,('lower','upper')):
        for pct in (12,38,62,88):
            phase=pct/100
            width=.225
            weight=np.maximum(0,1-abs((s-phase)/width))**2*(1+2*np.minimum(1.,abs((s-phase)/width)))
            weight*=smooth(0.,.10,s)*smooth(1.,.90,s)
            val=np.zeros(26);val[ids]=weight
            for i,d in enumerate(('x','y','z')):
                cols['curve.'+tag+'.'+str(pct)+'.'+d]=vector(val*3.8,i)
    # Separate the two physical corner transitions, including the mid-station in depth.
    for label,phase in (('inner',0.),('outer',1.)):
        value=np.zeros(26)
        for ids,s in zip((first,second),station):value[ids]=smooth(.26,.0,abs(s-phase))
        for i,d in enumerate(('x','y','z')):
            cols['corner.'+label+'.'+d]=vector(4.8*value,i)
    return cols
def anatomy(q,parts,M,earpoints=None):
    """Build shared hard support. Only actual native indexing and current attachment geometry are used."""
    from scipy.spatial import cKDTree
    skin=np.asarray(M['used']);t=np.asarray(M['tri']);z=skin[t]
    rims=phys_rings(M)
    full=M['full_tri'];groups=M['groups']
    oral=np.unique(full[np.isin(groups,[0,1])])
    core=np.unique(full[groups==2])
    # Identify the actual 20-point common collar. Keep the separate 12-mm
    # R12 fine-detail mask intact for that mode; the macro layer has transition rows.
    edges=np.sort(np.vstack([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),axis=1)
    ids,num=np.unique(edges,axis=0,return_counts=True)
    seam=np.zeros(len(skin),bool);seam[ids[num==1].ravel()]=True
    seam&=M['collar']
    if seam.sum()!=20:raise ValueError('实际颈环不是20点')
    # The lower occiput shares a handful of diagonals with the cervical
    # transition. Keep the posterior collar fixed at all native head scales.
    back=M['collar'] & ((q[skin,1]-q[M['mouth'],1].mean())>72.)
    locked=np.isin(skin,oral)|seam|back
    if earpoints is None:
        earpoints=parts['PointedEars']
    tissue=parts['PointedEars'][parts['t_PointedEars']]
    # Fold root pinning: expand around both nearby triangle ends, not just anchor vertices.
    ear=np.zeros(len(skin),bool)
    v=cKDTree(earpoints).query(q[skin])[0]
    ear[v<5.0]=True
    near=cKDTree(q[skin]).query(earpoints)[1]
    ear[near[norm(q[skin[near]]-earpoints,axis=1)<7.0]]=True
    if 'extra_ear' in parts:
        ear|=np.isin(skin,parts['extra_ear'])
    ear|=ear[M['mirror']]&M['pair']
    # Preserve the neck joint. Blend upstream of the actual fixed collar.
    locked|=ear
    locked|=M['pair'] & locked[M['mirror']]
    if np.any(locked[M['eyes']]):raise ValueError('保护区覆盖眼缘。')
    return dict(locked=locked,seam=seam,ear=ear,oral=oral,core=core,skin=skin,t=t,rims=rims)
def symmetric(M,delta):
    # Pair displacement only. Never make the underlying head symmetric.
    ids=M['used'];side=ids[M['pair']];mate=ids[M['mirror'][M['pair']]]
    sign=np.array([-1.,1,1])[:,None]
    delta[side]=(delta[side]+delta[mate]*sign)*.5
    return delta
def natural_shapes(q,meta,M):
    """Additional volume and outline controls in a head-local, anatomy-locked chart."""
    skin=meta['skin'];n=len(q)
    ref=M['ref'];m=ref[np.flatnonzero(np.isin(skin,M['mouth']))].mean(0)
    xx,y,z=(ref-m).T;x=abs(xx)
    sign=np.clip(xx/6.,-1,1)
    # Lateral sections change vertical falloff independently of depth and width.
    result={}
    sites=[
      ('tip',4,13,-27,17,16,12,'yz'),
      ('subchin',9,26,-22,26,21,18,'yz'),
      ('jawline',24,17,-16,22,19,16,'xyz'),
      ('jawback',36,32,-10,24,22,20,'xyz'),
      ('corner',46,42,0,23,19,19,'xyz'),
      ('buccal',39,12,11,25,20,24,'xyz'),
      ('malar',51,20,26,25,20,24,'xyz'),
      ('outer',61,33,39,26,23,25,'xyz'),
      ('nasal',15,3,23,18,20,24,'xyz'),
      ('liptop',11,-4,9,15,14,14,'yz'),
      ('liplow',10,2,-8,15,13,10,'yz'),
      ('bridge',7,-7,43,21,20,24,'xy'),
      ('forehead',20,-10,75,28,22,23,'yz'),
      ('temple',53,5,81,35,28,30,'xyz'),
      ('side',68,21,68,27,22,28,'xyz'),
      ('brow',36,-6,75,22,16,17,'xyz')]
    for label,a,b,c,rx,ry,rz,axes in sites:
        d=((x-a)/rx)**2+((y-b)/ry)**2+((z-c)/rz)**2
        w=np.exp(-d*1.15)*smooth(66.,46.,y)
        for ax in axes:
            v=np.zeros_like(q);v[skin,'xyz'.index(ax)]=w*5.5*(sign if ax=='x'else -1. if ax=='y'else 1.)
            result['volume.'+label+'.'+ax]=v
    return result
def build(q,chart,parts,M):
    # Only attributes and material indices of the known source are allowed here.
    if q.shape!=(1351,3)or not np.array_equal(chart['tri'],M['full_tri']):raise ValueError('面壳拓扑已改变。')
    from scipy.spatial import cKDTree
    g=anatomy(q,parts,M)
    skin,t,rings=g['skin'],g['t'],g['rims']
    name=[str(k) for k in chart['keys'] if k not in ORAL_AXES]
    order=[list(chart['keys']).index(k) for k in name]
    src=chart['fields'][order].transpose(1,2,0).astype(float).copy()
    # Match the canonical angular basis (one slider unit represents ten degrees).
    for k in ('orbit.tilt','nose.tipLift'):
        if k in name:src[:,:,name.index(k)]*=np.pi/18.
    hard=g['locked'];rlock=hard.copy();rlock[M['eyes']]=True
    eye_fields=eye_modes(q,M);regional=natural_shapes(q,g,M)
    more=list(eye_fields)+list(regional)
    extra=np.stack(list(eye_fields.values())+list(regional.values()),axis=2)
    extra[skin[hard]]=0.
    extra[rings.ravel(),:,len(eye_fields):]=0.
    movement=src.copy()
    # Don't propagate or amplify the legacy mouth response of a remote eye or jaw axis.
    movement[g['oral']]=0.;movement[skin[hard]]=0.
    carrier=np.zeros((3,len(name)))
    for k in ('face.height','face.midLowerSplit'):
        if k not in name:continue
        j=name.index(k)
        carrier[1:,j]=np.mean(src[M['mouth'],1:,j],axis=0)
        movement[g['oral'],:,j]=carrier[:,j]
    # Front-side definition of the two very similar lower shell profile bands.
    xyz= M['ref']-M['ref'][np.isin(skin,M['mouth'])].mean(0)
    for i,k in enumerate(name):
        if k.startswith('shell.chinShoulder.'):movement[skin,:,i]*=(1.04*smooth(1.,-18.,xyz[:,2]))[:,None]
        if k.startswith('shell.jawBody.'):movement[skin,:,i]*=(1.04*smooth(-30.,-10.,xyz[:,2]))[:,None]
    # Regularization is based on physical edge lengths and mass. No target skin used.
    outer=bound(q[skin],t,8.2,rlock);inside=bound(q[skin],t,14.5,rlock)
    eyeidx=[i for i,k in enumerate(name) if k.startswith(('orbit.','rim.','lid.','midface.'))]
    mainidx=[i for i in range(len(name))if i not in eyeidx]
    old=movement[skin]
    old[:,:,mainidx]=outer(old[:,:,mainidx])
    old[:,:,eyeidx]=inside(old[:,:,eyeidx])
    movement[skin]=old
    ext=extra[skin];k=len(eye_fields)
    ext[:,:,:k]=bound(q[skin],t,24.,rlock)(ext[:,:,:k])
    ext[:,:,k:]=outer(ext[:,:,k:])
    extra[skin]=ext
    # Add a coherent two-dimensional facial frame control on the whole oral
    # assembly, rather than displacing individual inner-wall vertices.
    x,y,z=xyz.T
    front=smooth(56.,4.,y)*smooth(170.,90.,z)
    front[hard]=0.;front[np.isin(skin,g['oral'])]=1.
    carrier_field=bound(q[skin],t,19.,hard)(front)
    block=np.zeros((len(q),3,4))
    block[skin,1,0]=-6.0*carrier_field
    block[skin,2,1]=-8.0*carrier_field
    block[g['oral'],1,0]=-6.;block[g['oral'],2,1]=-8.
    low=smooth(10.,-13.,z)*smooth(8.,31.,y)*smooth(55.,38.,abs(x))
    for j,i in enumerate([1,2],start=2):
        b=low*5.
        b[hard]=0.
        block[skin,i,j]=outer(b)*(-1. if i==1 else 1.)
    more+=['frame.projection','frame.drop','frame.undersideForward','frame.undersideLift']
    extra=np.concatenate((extra,block),axis=2)
    movement=symmetric(M,movement);extra=symmetric(M,extra)
    movement[g['oral']]=carrier
    extra[g['oral']]=0.
    extra[g['oral'],1,-4]=-6.;extra[g['oral'],2,-3]=-8.
    # Move the actual root and scalp together. Every support point gets
    # the same translation as its own ear. Keep the ear mesh rigid.
    edge=np.zeros((len(q),3,3))
    pp=q[skin];L=np.sign(pp[:,0])
    dist=cKDTree(pp[g['ear']]).query(pp)[0]
    falloff=smooth(53.,0.,dist)*smooth(14.,49.,abs(pp[:,0]))
    falloff[rlock]=0.;falloff[g['ear']]=1.
    follow=bound(pp,t,18.8,rlock)(falloff)
    edge[skin,0,0]=follow*L*6.4
    edge[skin,1,1]=-follow*5.
    edge[skin,2,2]=follow*6.
    edge=symmetric(M,edge)
    extra=np.concatenate((extra,edge),axis=2)
    more+=['seat.width','seat.forward','seat.lift']
    # An actual bilateral rotation around the A/P axis, with its radial
    # component retained. A horizontal translation cannot widen the temples
    # while keeping the cheek roots on the same surface.
    center_x=np.mean(abs(pp[g['ear'],0]));center_z=np.mean(pp[g['ear'],2])
    xx=pp[:,0]-L*center_x;zz=pp[:,2]-center_z
    radial=np.zeros_like(q)
    rr=np.stack([xx,np.zeros_like(zz),zz],1)*falloff[:,None]
    radial[skin]=bound(pp,t,18.8,rlock)(rr)
    radial=symmetric(M,radial[:,:,None])[:,:,0]
    radial[skin[g['ear']]]=rr[g['ear']]
    tangent=np.zeros_like(q)
    tangent[skin,0]=L*radial[skin,2];tangent[skin,2]=-L*radial[skin,0]
    extra=np.concatenate((extra,tangent[:,:,None]*(np.pi/18.)),axis=2)
    more+=['seat.flare']
    # Ancillary nasal stroke follows its real host in the attachment postpass.
    movement[g['core']]=0;extra[g['core']]=0
    aux={'_seat_radial':radial}
    for j,op in [('_tilt_radial',inside),('_tipLift_radial',outer),('_chinRadiusNegative',outer)]:
        f=np.zeros_like(q);v=chart[j][skin].copy()
        v[hard]=0.
        f[skin]=op(v)
        aux[j]=symmetric(M,f[:,:,None])[:,:,0]
    return dict(names=name,add=more,src=src,weighted=movement,new=extra,aux=aux,**g)

def evaluator(q,chart,basis,mode,pin_matrix=None,pin_keys=()):
    if mode not in ('A','B','C','D'):raise ValueError('Unknown field variant')
    keys=basis['names'].copy()
    old=mode in ('A','C')
    f=basis['src'] if old else basis['weighted']
    extra_data=chart if old else basis['aux']
    if mode in ('C','D'):
        keys.extend(basis['add'])
        f=np.concatenate((f,basis['new']),axis=2)
    if pin_matrix is not None:
        keys.extend(pin_keys)
        f=np.concatenate((f,pin_matrix),axis=2)
    f=np.ascontiguousarray(f)
    radial={j:extra_data[key] for j,key in [('orbit.tilt','_tilt_radial'),('nose.tipLift','_tipLift_radial')]}
    if 'seat.flare'in keys:radial['seat.flare']=basis['aux']['_seat_radial']
    def evaluate(x):
        xi=x.copy();D=f.copy();delta=np.zeros_like(q)
        for name,offset in radial.items():
            i=keys.index(name);s=np.pi/18.;h=s*x[i]
            xi[i]=np.sin(h)/s;delta+=(np.cos(h)-1.)*offset
            D[:,:,i]=np.cos(h)*f[:,:,i]-s*np.sin(h)*offset
        for name,scale,sign in [('jaw.submandibularLift',.60,-1),('orbit.outerCanthusDepth',.85,1),('rim.lower.75.depth',.75,-1),('lid.upperHeight',.70,1)]:
            if name not in keys:continue
            i=keys.index(name)
            if sign*x[i]>0:xi[i]*=scale;D[:,:,i]*=scale
        i=keys.index('nose.vertical')
        if x[i]<0:
            d=np.tanh(x[i]/.59);xi[i]=.59*d;D[:,:,i]*=1-d*d
        if 'jaw.chinRadius' in keys:
            i=keys.index('jaw.chinRadius')
            if x[i]<0:
                xi[i]=0.;delta-=x[i]*extra_data['_chinRadiusNegative'];D[:,:,i]=-extra_data['_chinRadiusNegative']
        return q+np.einsum('ijk,k->ij',f,xi)+delta,D
    return keys,evaluate
