"""Two-stage, rest-relative chest bone adjustments with the actual expanded rig.

Native size/morph and 53-bone replay are calculated first. Then relative
movement of the four recovered chest bones is composed with the adjusted bind
pose; its measured skin weights move only their influenced Body vertices.
Never use legacy-folded weights for this second stage. No raw source morph or
weights in the source FBX are changed by the four new controls.
"""
import numpy as np
from .state import CHEST_POSE_FIELDS,_read
BONES=('LeftInnerBreast','LeftOuterBreast','RightInnerBreast','RightOuterBreast')
# These amplitudes describe the editor itself, not the source reference game's
# units; the implementation is independently verified against actual meshes.
ANGLE_DEG=12.
SPACING_DEG=12.
HORIZONTAL_M=.015
VERTICAL_M=.020

def values(preset):
    a,s,h,v=(_read(preset,k) for k in CHEST_POSE_FIELDS)
    return np.asarray([(a-50.)/50.,(s-50.)/50.,(h-50.)/50.,(v-50.)/50.],float)

def rotation(axis,theta):
    u=np.asarray(axis,float);u/=np.linalg.norm(u)
    x,y,z=u;skew=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3)+np.sin(theta)*skew+(1.-np.cos(theta))*(skew@skew)

def maximum_detail(source,preset,pose):
    """Linear part of native LBS on just the local detail-supported vertices.
    Shape driver compensates uniform height so 100 is exactly 6 mm.
    Pivots are fit WITHOUT this localized control; its changes never leak
    beyond the three rings or move the rest skeleton.
    """
    body=source['meshes']['Body'];d=body['deltas']['CK_Detail_Big'];ii=np.flatnonzero(np.any(d!=0,axis=1))
    linear=body['object_matrix'][:3,:3]
    start=d[ii]@linear.T*160./preset['values']['CustomizeHeight']
    mat=pose['bone_matrices'][:53]@source['bind_inv'][:53]
    idx=body.get('legacy_bone_indices',body['bone_indices'])[ii];w=body.get('legacy_bone_weights',body['bone_weights'])[ii]
    result=np.zeros_like(d,dtype=np.float64)
    for j in range(4):result[ii]+=np.einsum('nij,nj->ni',mat[idx[:,j],:3,:3],start)*w[:,j,None]
    return result

def compose(source,preset,pose,body_world,basis=False,detail=None):
    """Return adjusted bind world/local matrices and weighted evaluated positions.
    The old 53-bind rig has no valid chest attachment bones, so explicitly
    refuse any non-neutral new bone control rather than silently deform morphs.
    """
    knob=values(preset)
    if detail is None:detail=np.zeros_like(body_world)
    fraction=0. if basis else preset['values']['CustomizeNipple']/100.
    if basis or not np.any(knob):return pose,body_world+fraction*detail
    if source['rig_profile']!='human89':
        raise ValueError('此配方含胸骨调节参数，需要使用89骨；旧53骨无法执行。')
    idx=source['bone_index'];old=pose['bone_matrices'];body=source['meshes']['Body']
    influences={}
    for name in BONES:
        i=idx[name];w=np.where(body['bone_indices']==i,body['bone_weights'],0.).sum(1)
        active=np.flatnonzero(w>0.)
        influences[i]=(active,w[active])
    support=np.zeros(len(body_world),bool)
    for active,_ in influences.values():support[active]=True
    triangles=body['triangles'][support[body['triangles']].any(1)]
    def cross(q):
        t=q[triangles];return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    raw=[cross(body_world),cross(body_world+detail)];rawlen=[np.linalg.norm(x,axis=1) for x in raw]
    good=[x>1.e-12 for x in rawlen]
    # Check both endpoints of the localized control, independent of its actual
    # value; no rest bone or nonlocal vertex changes merely by its adjustment.
    sides=source['meshes']['Body']['rest'][:,0]
    # High-envelope material points must remain on their own side. This guards
    # the combined widened geometry + inward mirrored bone translations. Do not
    # alter a pre-existing baseline point (or tighten outside the authored local
    # area); prevent added crossing, by scaling the bones rather than vertices.
    envelope=np.clip(body['deltas']['CK_BustBreadth'][:,1]/.0034,0.,1.)
    separated=(envelope>.20)&(np.abs(sides)>.001)
    side_sign=np.sign(sides[separated])
    minimum_x=[np.minimum(.0005,q[separated,0]*side_sign) for q in (body_world,body_world+detail)]
    from .body_topology import CENTERS
    # At zero volume there are no chest skin weights, including the local
    # detail orientation. Follow the central material vertex's actual combined
    # chest mass rather than rotating a weightless local feature.
    center_mass={int(np.sign(sides[c])):float(np.sum(body['bone_weights'][c]*np.isin(body['bone_indices'][c],[idx[n] for n in BONES]))) for c in CENTERS}
    # Full-range movement first. Extreme body shapes may need a reduced common
    # gain to avoid flipping/deleting triangles; keep the actual applied pose
    # and evaluated mesh exactly coupled at every gain (not vertex clamping).
    def candidate(gain):
        new=old.copy();adjusted_detail=detail.copy();angle,spacing,horizontal,vertical=knob*gain
        for sign,prefix in ((1.,'Left'),(-1.,'Right')):
            inner,outer=(idx[prefix+x] for x in ('InnerBreast','OuterBreast'))
            rot=rotation([0,0,1],sign*np.deg2rad(SPACING_DEG*spacing))@rotation([1,0,0],-np.deg2rad(ANGLE_DEG*angle))
            mask=(sides*sign)>0
            f=center_mass[int(sign)]
            detail_rot=rotation([0,0,1],sign*f*np.deg2rad(SPACING_DEG*spacing))@rotation([1,0,0],-f*np.deg2rad(ANGLE_DEG*angle))
            adjusted_detail[mask]=detail[mask]@detail_rot.T
            move=np.array([sign*HORIZONTAL_M*horizontal,0.,VERTICAL_M*vertical])
            new[inner,:3,:3]=rot@old[inner,:3,:3];new[inner,:3,3]=old[inner,:3,3]+move
            new[outer]=new[inner]@np.linalg.solve(old[inner],old[outer])
        total=np.zeros_like(body_world)
        for i,(active,w) in influences.items():
            t=new[i]@np.linalg.inv(old[i]);q=body_world[active]
            total[active]+=((q@t[:3,:3].T+t[:3,3])-q)*w[:,None]
        result=body_world+total;okay=np.isfinite(result).all()
        for k,q in enumerate((result,result+adjusted_detail)):
            norm=cross(q);nl=np.linalg.norm(norm,axis=1)
            dot=np.sum(raw[k]*norm,axis=1)/np.maximum(1.e-30,rawlen[k]*nl)
            okay=okay and bool(np.all(dot[good[k]]>=.18)) and bool(np.all(nl[good[k]]>=.15*rawlen[k][good[k]]))
            okay=okay and bool(np.all(q[separated,0]*side_sign>=minimum_x[k]-1.e-9))
        return new,result+fraction*adjusted_detail,okay
    gain=1.;new,result,okay=candidate(gain)
    if not okay:
        # Find a non-folding interval connected to the original bind. The
        # accepted result is always re-evaluated with the original 89 weights.
        high=1.;low=0.
        for _ in range(12):
            mid=(high+low)*.5
            _,_,valid=candidate(mid)
            if valid:low=mid
            else:high=mid
        gain=max(0.,low-.001)
        new,result,okay=candidate(gain)
        if not okay:raise ValueError('胸骨变换无法保持局部网格方向，请减小调整。')
    lp=pose['bone_local'].copy()
    for name in BONES:
        i=idx[name];j=source['parent_indices'][i];lp[i]=np.linalg.solve(new[j],new[i])
    report={'gain':float(gain),'limited':bool(gain<1.),'requested':[float(x) for x in knob*np.array([ANGLE_DEG,SPACING_DEG,HORIZONTAL_M*1000,VERTICAL_M*1000])],
            'actual':[float(x) for x in gain*knob*np.array([ANGLE_DEG,SPACING_DEG,HORIZONTAL_M*1000,VERTICAL_M*1000])],
            'units':['degrees','degrees','millimeters per side','millimeters'],'changedVertices':int(np.count_nonzero(np.linalg.norm(result-body_world-fraction*detail,axis=1)>1.e-12))}
    return {**pose,'bone_matrices':new,'bone_local':lp,'chest_pose':report},result
