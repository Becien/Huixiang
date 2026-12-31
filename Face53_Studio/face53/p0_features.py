"""Registered rest-space identity controls for the original anime mouth and nose.

Human53's closed mouth includes an integrated thin lip-line / lining in Face;
its nose graphic is a separate narrow island in the same mesh. Work in metres
with a continuous displacement field across all of these surfaces, never
weld points, paint a line, add geometry, change materials or make a posed smile.
"""
import numpy as np

IDS=('mouth.width','mouth.height','mouth.projection','mouth.cornerY','nose.length','nose.tipLift')

# Native source has unsplit 1351-index face. The following stable-ID mapping
# was registered against frozen E seam-derived landmarks, not guessed by
# current position; max correspondence error 0.001397 mm (export precision).
_RAW_SIG='f5c3bfd9bd9edf9ffc01a1f591048cef6ffa87092d79f208eeb564a8ecc37b50'
_RAW_CORNERS=(27,5)
_RAW_MIDLINE=(100,129,100,101,130,129)
_RAW_LIP_ROLES=(32,35,38,35,21,23,30,23,17,14,11,14,10,1,0,1)
_RAW_GRAPHIC=(139,137,136,135,138,141,142,140)
_RAW_TIP=605
_RAW_ROOT=613

def _raw_register(lm,mesh,q):
    W,H,L,eZ=(lm[k] for k in ('W','H','lower','eZ'))
    mats={s.name:i for i,s in enumerate(mesh.materials)}
    if not {'AK_Features','AK_Complexion'} <= mats.keys():raise ValueError('Raw native mouth/nose materials not registered')
    members={k:set(v for p in mesh.polygons if p.material_index==mats[k] for v in p.vertices) for k in ('AK_Features','AK_Complexion')}
    if not set(_RAW_CORNERS+_RAW_MIDLINE+_RAW_LIP_ROLES+_RAW_GRAPHIC)<=members['AK_Features'] or not {_RAW_TIP,_RAW_ROOT}<=members['AK_Complexion']:
        raise ValueError('Raw native feature material membership mismatch')
    corners=list(_RAW_CORNERS); central=np.array(_RAW_MIDLINE,dtype=int)
    liploop=q[np.array(_RAW_LIP_ROLES)]; M=float(q[corners[1],0]-q[corners[0],0]);my,mz=map(float,np.median(q[central,1:3],axis=0))
    tip=q[_RAW_TIP];root=q[_RAW_ROOT];graphic=q[np.array(_RAW_GRAPHIC)]
    if not (0.04*W<M<0.25*W and lm['chin']<mz<tip[2]<root[2]<eZ+.10*L):
        raise ValueError('Raw native face features outside semantic registration envelope')
    if not (np.max(abs(graphic[:,0]))<.025*W and graphic[:,2].min()>mz and np.max(abs(q[central,0]))<.02*W):
        raise ValueError('Raw native graphic/midline alignment invalid')
    lm['mouthZ']=float(np.mean(liploop[:,2]))
    # Base nose fields formerly use the most anterior graphic point; preserve
    # that landmark role, separately from true skin-tip ID used by local fields.
    lm['nose']=graphic[np.argmin(graphic[:,1])].copy()
    pivot=np.array((0.,float(root[1]),float(tip[2])-.07*L))
    lm['p0_features']=dict(M=M,mouth_y=my,mouth_z=mz,mouth_corners=corners,mouth_midline=central,
        lip_loops=liploop,nose_graphic=graphic,nose_tip=tip,nose_tip_idx=_RAW_TIP,
        nose_root=root,nose_root_idx=_RAW_ROOT,nose_pivot=pivot,registration='native53_raw_indexed_v1')
    return lm['p0_features']

def register(lm,records):
    from .morph import _world, _boundaries, _stable_toposig
    o,r,a,m=next(t for t in records if t[1]=='face')
    q=_world(a,m);x,y,z=q.T
    if _stable_toposig(o.data)==_RAW_SIG:return _raw_register(lm,o.data,q)
    W,H,L,eZ=(lm[k] for k in ('W','H','lower','eZ'))
    loops=_boundaries(o.data,q)
    # Source-specific, geometrically identified lip seams. Four tiny open loops
    # on the two sides of the closed mouth, two in each lip edge.
    mz=lm['mouthZ']
    lips=[p for p in loops if len(p)==4 and np.max(abs(p[:,0]))<.12*W
          and abs(float(p[:,2].mean())-mz)<.012*L]
    if len(lips)!=4:
        raise ValueError('Human53 mouth registration expected four near-contact lip boundaries')
    liploop=np.concatenate(lips);lip_y=float(np.median(liploop[:,1]))
    # The outermost mouth-corner lies past those aperture micro-boundaries.
    mat0='AK_Features';mat1='AK_Complexion'
    mats={s.name:i for i,s in enumerate(o.data.materials)}
    if not {mat0,mat1} <= mats.keys():raise ValueError('Human53 mouth/nose source materials not registered')
    members={k:np.unique([v for p in o.data.polygons if p.material_index==mats[k] for v in p.vertices]) for k in (mat0,mat1)}
    fp=members[mat0]
    onlip=fp[(np.abs(z[fp]-mz)<.013*L)&(y[fp]<lip_y+.02*W)&(np.abs(x[fp])<.105*W)]
    corners=[onlip[np.argmin(x[onlip])],onlip[np.argmax(x[onlip])]]
    M=float(x[corners[1]]-x[corners[0]])
    if not (.075*W < M < .15*W):raise ValueError('Mouth width registration failed')
    central=onlip[np.abs(x[onlip])<.065*M]
    if len(central)<2:raise ValueError('No lip midline')
    my=float(np.median(y[central]))
    mz=float(np.median(z[central]))
    complexions=members[mat1]
    tipz=float(lm['nose'][2])
    # A narrow painted nose island approximately 11 mm long. It is NOT a
    # nostril or an entire duplicate nose. The nearby underlying skin tip is
    # a second landmark in upper-face material.
    patches=[p for p in loops if len(p)==8 and (abs(p[:,0]).max()<.009*W)
             and p[:,2].min()>mz+.12*L and p[:,2].max()<eZ-.18*L]
    if len(patches)!=1:
        raise ValueError('Expected original anime nasal graphic attachment')
    skin_tip=complexions[(np.abs(x[complexions])<.012*W)&(abs(z[complexions]-tipz)<.04*L)]
    tip_i=skin_tip[np.argmin(y[skin_tip])]
    tip=q[tip_i];tipz=float(tip[2])
    rootset=complexions[(np.abs(x[complexions])<.003*W)&(z[complexions]>tipz+.12*L)&(z[complexions]<eZ)&(y[complexions]<-.13*W)]
    root_i=rootset[np.argmax(y[rootset])];root=q[root_i]
    if not (.14*L<root[2]-tip[2]<.45*L):raise ValueError('Unrecognized nasal root profile')
    # The rotation support is inside the anterior nose, slightly below/behind
    # skin tip. Its depth derives from the measured tip-root protrusion.
    pivot=np.array((0.,float(root[1]),tipz-.07*L))
    lm['p0_features']=dict(M=M,mouth_y=my,mouth_z=mz,mouth_corners=corners,mouth_midline=central,
        lip_loops=liploop,nose_graphic=patches[0],nose_tip=tip,nose_tip_idx=int(tip_i),
        nose_root=root,nose_root_idx=int(root_i),nose_pivot=pivot)
    return lm['p0_features']

def extend(q,role,lm,deltas,backing=None):
    from .morph import ramp,bell,sm
    f=lm['p0_features'];W,H,L=(lm[k] for k in ('W','H','lower'))
    x,y,z=q.T;ax=np.abs(x)
    # By definition the six local identity controls exclude eye/brow/lash
    # attachments. No jaw or neck transforms are part of these controls.
    if role not in ('face','oral'):return
    my,mz,M=(f[k] for k in ('mouth_y','mouth_z','M'));tip=f['nose_tip'];root=f['nose_root'];pivot=f['nose_pivot']
    # Vertical support is separate from opening a mouth: inner and outer lip
    # layers use exactly the same field and their UV-seam duplicates move
    # together. Far chin and nose end remain locked.
    horizontal=ramp(ax,1.70*M,.60*M)
    midz=ramp(z,lm['chin']+.018*L,mz-.090*L)*ramp(z,mz+.176*L,mz+.044*L)
    sleeve=ramp(y,my+.175*W,my+.040*W) # extends behind visible lips through near oral cavity; fades to zero before nape
    support=horizontal*midz*sleeve
    width_depth=ramp(y,my+.165*W,my+.035*W)
    # Wider mouth = larger closed fissure, not jaw-wide opening. Deep oral
    # backing is attenuated more than the seam (there are no separate teeth
    # objects in the exported template, so no invented per-tooth controls).
    deltas['mouth.width'][:,0]+=.22*x*horizontal*midz*width_depth
    height_profile=ramp(z,lm['chin']+.018*L,mz-.070*L)*ramp(z,mz+.190*L,mz+.014*L)
    height_mask=ramp(ax,2.02*M,.65*M)*height_profile*sleeve
    deltas['mouth.height'][:,2]+=.016*H*height_mask
    deltas['mouth.projection'][:,1]-=.020*W*support
    corners=sm(ax/(.5*M))*ramp(ax,1.45*M,.67*M)
    deltas['mouth.cornerY'][:,2]+=.07*M*corners*midz*sleeve

    if role!='face':return
    # P1 vertical nasal-position identity independent of length: one entire
    # measured root, bridge, tip and source graphic move with identical Z
    # translation. The lips, face contour and eye sockets are hard-excluded.
    # Endpoints use the canonical source distances (not learned legacy sliders).
    graphic_low=float(f['nose_graphic'][:,2].min())
    npos_x=ramp(ax,.116*W,.042*W)
    npos_y=ramp(y,root[1]+.148*W,root[1]+.018*W)
    npos_z=(ramp(z,mz+.035*L,graphic_low-.013*L)
            *ramp(z,root[2]+.270*L,root[2]+.021*L))
    deltas['nose.vertical'][:,2]+=.025*H*npos_x*npos_y*npos_z

    # Length has its own nose-root-anchored Z field. The undersurface and
    # nearby philtrum fade back to the unchanged closed-mouth band. Restrict
    # the X envelope short of the inner eye corner and never introduce holes.
    base_x=ramp(ax,.116*W,.025*W)
    # broad skin support depth, not an isolated tip vertex translation
    anterior=ramp(y,tip[1]+.17*W,tip[1]+.035*W)
    w_length=base_x*anterior*ramp(z,mz+.072*L,tip[2]-.045*L)*ramp(z,root[2],tip[2])
    deltas['nose.length'][:,2]-=.030*H*w_length

    # Upward rotation about a support position behind the tip. The support
    # radius fades smoothly across the nasal wings and bridge; the original
    # nose graphic and outer shell both follow this same spatial map. Parent
    # evaluates theta exactly from normalized input (10 degrees at abs 1).
    wy=ramp(y,root[1]+.010*W,tip[1]+.025*W)
    wx=ramp(ax,.096*W,.018*W)
    wz=ramp(z,tip[2]-.14*L,tip[2]-.025*L)*ramp(z,tip[2]+.145*L,tip[2]+.015*L)
    w=wx*wy*wz
    dY=y-pivot[1];dZ=z-pivot[2]
    deltas['nose.tipLift'][:,1]+=dZ*w
    deltas['nose.tipLift'][:,2]-=dY*w
    radial=deltas.setdefault('_tipLift_radial',np.zeros_like(q,dtype=float))
    radial[:,1]+=dY*w;radial[:,2]+=dZ*w
