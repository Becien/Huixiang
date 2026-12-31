"""Independent experimental local post-stage after an exact old114 proposal.
No second p5 solve. No target data. No source modification or mesh commit here.
"""
import numpy as np
from face53 import morph,skin_regularity,native_optional
from . import p7_mentolabial_projection as p7
AXIS=p7.AXIS
def register_stage(lm,items):
    # lm and items are the original successfully registered native source.
    # Do not re-register original114 or modify their optional coverage maps.
    rec=[(o,r,a,m)for o,r,a,m,d in items]
    p7.register(lm,rec)
    if 'p7_mentolabial'not in lm:return None
    return lm['p7_mentolabial']
def _b_chart(lm,items):
    from face53.nose_relief_b import _mark_island
    ob,role,a,m,ds=next(row for row in items if row[1]=='face')
    rest=morph._world(a,m)*1000.;me=ob.data;me.calc_loop_triangles()
    tri=np.asarray([tr.vertices[:]for tr in me.loop_triangles],int)
    mat=np.array([me.polygons[tr.polygon_index].material_index for tr in me.loop_triangles])
    g,mark,skin=_mark_island(me,tri,mat,rest,lm)
    f=lm['p0_features'];c0=rest[int(f['nose_tip_idx'])];W=lm['W']*1000.;L=lm['lower']*1000.
    xy=rest[skin].mean(axis=1);z0=lm['mouthZ']*1000.;ez=lm['eZ']*1000.
    local=skin[(abs(xy[:,0]-c0[0])<.25*W)&(xy[:,2]>z0-.05*L)&(xy[:,2]<ez+.25*L)]
    return np.unique(np.r_[g,local.ravel()])
def evaluate(lm,items,base_proposals,base_values,method,value,extra_b_indices=()):
    """base_proposals are exact existing OFF/ON output from original114.
    Return validated full proposed arrays, never write objects. Caller can commit atomically.
    """
    value=float(value)
    if not np.isfinite(value) or abs(value)>1:raise ValueError('mentolabialProjection expects [-1,1]')
    if set(base_values)&{AXIS}:raise ValueError('Base must contain only original114')
    ps=[(o,r,np.array(a,copy=True),m)for o,r,a,m in base_proposals]
    if value==0:return ps,[],dict(status='neutral_exact_original114')
    if 'p7_mentolabial'not in lm:raise ValueError(lm.get('_disabled_parameters',{}).get(AXIS,'Independent region not source-registered'))
    source=lm['p7_mentolabial'];fi=next(i for i,row in enumerate(items)if row[1]=='face');ob,role,a,m,ds=items[fi]
    d=source['field'].copy()
    from face53.p3_shell_sections import attachment_support
    d*=attachment_support(source['q'],lm)[:,None]
    support=np.flatnonzero(np.any(abs(d)>1e-12,axis=1));outside=np.setdiff1d(np.arange(len(d)),support)
    if not len(support):raise ValueError('No useful actual source support')
    if method=='B_RELIEF_RESAMPLE' and base_values.get('nose.vertical',0):
       chart=np.union1d(_b_chart(lm,items),np.asarray(extra_b_indices,dtype=int))
       if np.intersect1d(support,chart).size:raise ValueError('New groove support overlaps actual B nose chart; rejected, not mixed')
    else:chart=np.empty(0,int)
    bo,br,ba,bm=ps[fi]
    local=d@np.linalg.inv(m[:3,:3]).T
    proposed=(ba.astype(np.float64)+value*local).astype(np.float32)
    ps[fi]=(bo,br,proposed,bm)
    values=base_values|{AXIS:value}
    # Exact same full actual triangle/ocular/crease/optional guard as production
    # combined validator. It may reconcile preexisting accessory states; require
    # all unrelated geometry remains exactly unchanged before allowing adoption.
    G=morph._validate_combined_trial(lm,items,ps,values)
    bs=base_proposals[fi][2]
    if not np.array_equal(ps[fi][2][outside],bs[outside]):raise ValueError('Post-stage changed geometry outside independent support')
    for i,row in enumerate(ps):
        if i!=fi and not np.array_equal(row[2],base_proposals[i][2]):raise ValueError('Post-stage drifted unrelated part')
    if len(chart) and not np.array_equal(ps[fi][2][chart],bs[chart]):raise ValueError('B chart geometry changed')
    od,rd=native_optional.propose_follow(lm,ps,values);of,rf=native_optional.propose_fangs(lm,ps,values)
    reg=skin_regularity.measure(lm,items,[(ob,out)for ob,r,out,m in ps])
    return ps,od+of,dict(status='local_source_post_stage_no_global_resmoothing',guard=G,regularity=reg,source_support_count=int(len(support)),protected_B_count=int(len(chart)),max_motion_mm=float(np.max(np.linalg.norm((ps[fi][2]-bs)@m[:3,:3].T,axis=1))*1000),source_meta={k:v for k,v in source.items()if k not in ('q','field','lock')})

