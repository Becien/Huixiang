"""Semantic section cage on a registered native head. No character-target data.

The five height sections and four angular sectors derive from the live native
rest's anatomical landmarks. Each control gives a bilateral smooth volume
field, not a vertex handle or projection-based screen edit. Shared base
features remain pinned. Width moves only the lateral axis; depth moves only the
anterior/posterior axis. Forehead brow follows the same field when affected.
"""
import numpy as np
BANDS=('chinShoulder','jawBody','buccal','malar','forehead','templeTop')
SECTORS=('medial','anterior','side','posterolateral')
AXES={s:('depth',) if s=='medial' else ('width','depth') for s in SECTORS}
IDS=tuple(f'shell.{b}.{s}.{a}' for b in BANDS for s in SECTORS for a in AXES[s])

def register(lm,records):
    # Physical section centers in actual rest. Lower contour segments follow
    # chin/mouth/socket distances, upper ones the brow/cranial transition.
    f=lm['p0_features'];chin,L,H,W,eZ=map(lambda k:float(lm[k]),('chin','lower','H','W','eZ'))
    mZ=float(f['mouth_z']);low=min(p['lower'][:,2].mean() for p in lm['eyes']);high=max(p['upper'][:,2].mean() for p in lm['eyes']);
    # Centers remain ordered when eye and mouth native identity controls change.
    z=np.array((chin+.075*L,.48*chin+.52*mZ,.50*mZ+.50*low,low+.20*(high-low),high+.22*L,high+.73*L))
    if np.any(np.diff(z)<.004):raise ValueError('Shell anatomical section order not registered')
    # Use symmetric physical support widths and overlapping C2 kernels. These
    # do not use old-model contour/point coordinates; only current source rest.
    left=z-np.r_[chin-.27*L,z[:-1]];right=np.r_[z[1:],z[-1]+.50*L]-z
    radii=1.60*np.maximum(left,right)
    # Source rest cross-sectional axis estimated from registered crown geometry.
    from .morph import _world
    o,r,a,m=next(r for r in records if r[1]=='face');q=_world(a,m)
    top=q[(q[:,2]>chin+.60*H)&(q[:,2]<chin+.86*H)]
    if len(top)<20:raise ValueError('Missing source cranial radial reference section')
    yc=float((top[:,1].min()+top[:,1].max())/2)
    feature_points=np.unique([i for poly in o.data.polygons if o.data.materials[poly.material_index].name=='AK_Features' for i in poly.vertices])
    if len(feature_points)<50:raise ValueError('Missing registered native mouth/nose attachment points')
    # Actual separate ear surface contact support. Pin every source face
    # triangle that can directly support an ear vertex within 2.5 mm, and
    # every face vertex equally near the true ear mesh. Holding all three
    # vertices preserves its point/barycentric contact, not only nearest point.
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    ear=lm.get('_p3_context_scene',bpy.context.scene).objects.get('PointedEars')
    if ear is None or ear.type!='MESH':raise ValueError('Missing actual native PointedEars attachment surface')
    earxyz=_world(np.array([v.co[:] for v in ear.data.vertices]),np.asarray(ear.matrix_world,float))
    o.data.calc_loop_triangles();tri=np.array([tr.vertices[:] for tr in o.data.loop_triangles],int)
    f_bvh=BVHTree.FromPolygons(q,tri,all_triangles=True)
    e_bvh=BVHTree.FromPolygons(earxyz,[p.vertices[:]for p in ear.data.polygons],all_triangles=False)
    ear_near=[f_bvh.find_nearest(Vector(pt))for pt in earxyz]
    near_face_tri=[int(v[2]) for v in ear_near if v[0] is not None and v[3]<=.0025]
    near_face_vert=[i for i,pt in enumerate(q) if e_bvh.find_nearest(Vector(pt),.0025)[0] is not None]
    if not near_face_tri or not near_face_vert:raise ValueError('Missing verified native ear contact zone')
    ear_points=np.unique(np.r_[tri[near_face_tri].ravel(),np.asarray(near_face_vert,int)])
    if len(ear_points)<12:raise ValueError('Native ear attachment contact incomplete')
    lm['p3_shell']=dict(ear_root=q[ear_points],ear_root_ids=ear_points,ear_near_verts=len([v for v in ear_near if v[0] is not None and v[3]<=.0025]),features=q[feature_points],z=z,radii=radii,yc=yc,halfW=.5*W,depthR=float((top[:,1].max()-top[:,1].min())/2),angles=np.radians((0.,31.,67.,106.)),angle_r=np.radians((37.,42.,44.,49.)))

def extend(q,role,lm,deltas,backing=None):
    from .morph import ramp, bell
    if role not in ('face','brow'):return
    s=lm['p3_shell'];W,L=lm['W'],lm['lower'];x,y,z=q.T;ax=abs(x);theta=np.arctan2(ax/s['halfW'],(s['yc']-y)/s['depthR'])
    # Hard anchors are based on real registered features; gradual falloff is
    # measured in source metres, independent from topology density.
    eye=np.concatenate([p['points'] for p in lm['eyes']]);ed=np.min(np.linalg.norm(q[:,None,:]-eye[None,:,:],axis=2),axis=1)
    eyeprotect=ramp(ed,.035*W,.12*W)
    neck=np.min(np.linalg.norm(q[:,None,:]-lm['neck'][None,:,:],axis=2),axis=1)
    protect=ramp(neck,.012*W,.19*W)*eyeprotect
    f=lm['p0_features'];my,mz,M=f['mouth_y'],f['mouth_z'],f['M'];nose=f['nose_tip'];root=f['nose_root']
    # Protect whole integrated oral/feature seam, not only the visible line.
    oral=(1-ramp(ax,.85*M,1.45*M))*bell(z,mz,.16*L)*ramp(y,my+.24*W,my+.045*W)
    nasal=ramp(ax,.16*W,.042*W)*ramp(z,mz+.05*L,nose[2]-.10*L)*ramp(z,root[2]+.22*L,root[2]+.015*L)*ramp(y,root[1]+.18*W,root[1]+.05*W)
    fd=np.min(np.linalg.norm(q[:,None,:]-s['features'][None,:,:],axis=2),axis=1)
    protect*=(1-oral)*(1-nasal)*ramp(fd,.025*W,.105*W)
    # Hold separate ear-root surfaces and the posterior scalp. Angles above
    # theta 139° vanish, so rear cranium and nape are not translated.
    eY=np.mean([e['ymid'] for e in lm['eyes']]);u=ax/W;v=(z-lm['chin'])/L
    earLock=1-ramp(u,.25,.40)*ramp(y,eY+.035*W,eY+.22*W)*ramp(z,lm['eZ']-.79*L,lm['eZ']-.27*L)*ramp(z,lm['eZ']+.40*L,lm['eZ']+.10*L)
    ear_dist=np.min(np.linalg.norm(q[:,None,:]-s['ear_root'][None,:,:],axis=2),axis=1)
    ear_support=attachment_support(q,lm)
    protect*=ear_support*earLock*ramp(theta,np.radians(149),np.radians(115))
    # Smooth sign through central meridian for width. Depth remains even.
    sign=np.sign(x)*ramp(ax,0,.08*W)
    # Ranges ~5 mm per axial station on native-sized head; compact support
    # and overlap permit soft combinations rather than abrupt section seams.
    for b,center,zR in zip(BANDS,s['z'],s['radii']):
        support=protect*bell(z,center,zR)
        for sec,theta0,tr in zip(SECTORS,s['angles'],s['angle_r']):
            mask=support*bell(theta,theta0,tr)
            for axis in AXES[sec]:
                key=f'shell.{b}.{sec}.{axis}';d=deltas[key]
                if axis=='width':d[:,0]+=.037*W*sign*mask
                else:d[:,1]+=-.043*W*mask


def attachment_support(q,lm):
    """One continuous source-relative contact mask with disjoint eye anchors.

    At every real ear attachment triangle vertex the field is identically 0.
    At the true eye aperture and its first support band it is 1. A smooth
    multiplicative union, not min/max clipping, blends the two domains.
    """
    from .morph import ramp
    s=lm['p3_shell'];W=lm['W']
    de=np.min(np.linalg.norm(q[:,None,:]-s['ear_root'][None,:,:],axis=2),axis=1)
    eyes=np.concatenate([p['points'] for p in lm['eyes']]);dr=np.min(np.linalg.norm(q[:,None,:]-eyes[None,:,:],axis=2),axis=1)
    base=ramp(de,.012*W,.115*W)
    keepEye=(1-ramp(dr,.045*W,.12*W))*ramp(de,.005*W,.035*W)
    return base+(1-base)*keepEye

def protect_fields(q,role,lm,deltas):
    """Run after ALL displacement creation, including ± calibrated chin."""
    if role!='face':return
    w=attachment_support(q,lm)
    for key,d in deltas.items():
        if not key.startswith('shell.'):d*=w[:,None]
