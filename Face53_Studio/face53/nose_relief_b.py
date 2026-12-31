"""Experimental nasal height mode B: fixed in-plane lattice, depth transport.

This evaluator is pure with respect to Blender data: callers omit the A
nose.vertical displacement from proposals, evaluate the OTHER sliders from the
persisted rest, call evaluate_b, reconcile/guard, then commit. The only write
inside this function is replacing the Face proposal array after all local checks.
No fallback to A, no geometry/material/UV edits, no hardcoded E vertex indices.
Nasal graphic is an independent island and is deliberately reattached separately.
"""
from collections import defaultdict
import math
import numpy as np

METHOD='B_RELIEF_RESAMPLE'
CAUTION='实验方案：保持主面壳 X/Z 排布，只改变深度；原低模鼻尖可能分档跳变、出现阴影或形状损失。鼻描线片按实际鼻尖单独重贴。不自动切回 A。'
def _fail(s): raise ValueError('鼻高 B（固定投影重采样）未写入：'+str(s))
def _xyz(a,m):return a.astype(np.float64)@m[:3,:3].T + m[:3,3]
def _nearest_ids(rest,pts,tol=.006):
    if len(pts)==0:_fail('标志点为空')
    d=np.linalg.norm(rest[:,None,:]-pts[None,:,:],axis=2)
    idx=np.argmin(d,axis=0)
    if float(np.max(d[idx,np.arange(len(idx))]))>tol:_fail('标志点未正确注册')
    return idx
def _cross2(a,b):return a[...,0]*b[...,1]-a[...,1]*b[...,0]
def _shot(q,ts,uv):
    """Anterior ray in a 2.5D triangle chart, float64 millimetres; inf=uncovered."""
    pts=q[ts];a=pts[:,0][:,[0,2]];b=(pts[:,1]-pts[:,0])[:,[0,2]];d=(pts[:,2]-pts[:,0])[:,[0,2]]
    det=_cross2(b,d);valid=np.abs(det)>1e-10;safe=np.where(valid,det,1.)
    out=[]
    for i in range(0,len(uv),256):
        dr=uv[i:i+256,None,:]-a[None,:,:]
        u=_cross2(dr,d)/safe;v=_cross2(b,dr)/safe
        hit=(u>=-1e-7)&(v>=-1e-7)&(u+v<=1+1e-7)&valid
        y=pts[:,0,1]+u*(pts[:,1,1]-pts[:,0,1])+v*(pts[:,2,1]-pts[:,0,1])
        out.append(np.min(np.where(hit,y,np.inf),axis=1))
    return np.concatenate(out) if out else np.empty(0)
def _mark_island(mesh,tri,mat,rest,lm):
    names=[m.name for m in mesh.materials if m]
    if not {'AK_Features','AK_Complexion'}<=set(names):_fail('缺少已注册的原脸部材质语义')
    mf=next(i for i,m in enumerate(mesh.materials) if m and m.name=='AK_Features')
    mc=next(i for i,m in enumerate(mesh.materials) if m and m.name=='AK_Complexion')
    ft=tri[mat==mf];skin=tri[mat==mc]
    if not len(ft) or not len(skin):_fail('缺少鼻图形或面壳三角面')
    # Find only the component(s) belonging to the actual registered boundary,
    # never assume #26–33 or depend on FBX edge enumeration.
    _,inv=np.unique(np.round(rest*1000).astype(np.int64),axis=0,return_inverse=True)
    G=defaultdict(set)
    for ids in inv[ft]:
        for a,b in zip(ids,np.roll(ids,-1)):
            G[a].add(b);G[b].add(a)
    border=_nearest_ids(rest,np.asarray(lm['p0_features']['nose_graphic'])*1000.)
    seed=list(map(int,inv[border])); seen=set();stack=seed.copy()
    while stack:
        a=stack.pop()
        if a in seen:continue
        seen.add(a);stack.extend(G[a]-seen)
    mark=ft[np.all(np.isin(inv[ft],list(seen)),axis=1)]
    if not len(mark):_fail('已登记鼻描线没有独立图形面')
    ids=np.unique(mark)
    if len(ids)>max(128,len(border)*8):_fail('鼻描线区域误匹配到整张面部特征')
    if not np.all(np.isin(inv[border],inv[ids])):_fail('鼻描线边界与独立岛不一致')
    if np.intersect1d(ids,np.unique(skin)).size:_fail('鼻描线与皮肤共享真实顶点，不能独立重贴')
    return ids,mark,skin
def _clip_triangle(p,r):
    """Exact convex 2D polygon intersection up to 1e-10 mm numerical tolerance."""
    r=np.asarray(r); sign=1 if _cross2(r[1]-r[0],r[2]-r[0])>0 else -1
    poly=list(p)
    for a,b in zip(r,np.roll(r,-1,axis=0)):
        if not poly:break
        edge=b-a;arr=[]
        for p0,p1 in zip(poly,[*poly[1:],poly[0]]):
            f0=sign*_cross2(edge,p0-a);f1=sign*_cross2(edge,p1-a)
            in0=f0>=-1e-10;in1=f1>=-1e-10
            if in0:arr.append(p0)
            if in0!=in1 and abs(f0-f1)>1e-15:arr.append(p0+(p1-p0)*(f0/(f0-f1)))
        poly=arr
    if len(poly)<3:return np.empty((0,2))
    poly=np.asarray(poly)
    if abs(np.sum(_cross2(poly,np.roll(poly,-1,axis=0))))*.5<1e-8:return np.empty((0,2))
    return poly
def _y_at(p3,xz):
    p=p3[:,[0,2]];e=p[1]-p[0];f=p[2]-p[0];det=_cross2(e,f)
    if abs(det)<1e-10:return np.full(len(xz),np.nan)
    u=_cross2(xz-p[0],f)/det;v=_cross2(e,xz-p[0])/det
    return p3[0,1]+u*(p3[1,1]-p3[0,1])+v*(p3[2,1]-p3[0,1])
def _mark_gap(mesh,mark,skin):
    """Exact min forward clearance on all overlapping piecewise-linear triangles.
    Overlap min occurs at a polygon vertex since Y_skin−Y_mark is affine.
    """
    st=mesh[skin];sx=st[:,:,[0,2]];lo=sx.min(axis=1);hi=sx.max(axis=1)
    mind=np.inf;maxd=-np.inf;overlap=0
    for g in mesh[mark]:
        gx=g[:,[0,2]]
        choices=np.flatnonzero(np.all(hi>=gx.min(axis=0)-1e-9,axis=1)&np.all(lo<=gx.max(axis=0)+1e-9,axis=1))
        for k in choices:
            poly=_clip_triangle(gx,sx[k])
            if not len(poly):continue
            gy=_y_at(g,poly);sy=_y_at(st[k],poly)
            if not np.isfinite(gy).all() or not np.isfinite(sy).all():continue
            gap=sy-gy;mind=min(mind,float(gap.min()));maxd=max(maxd,float(gap.max()));overlap+=1
    # Exact overlap pairs handle minima, ray grid certifies original finite coverage.
    gs=mesh[mark];test=np.vstack([gs.reshape(-1,3),gs.mean(axis=1),
        np.vstack([(gs[:,0]*(1-u-v)+gs[:,1]*u+gs[:,2]*v) for u in np.linspace(0,1,9) for v in np.linspace(0,1-u,9)])])
    forward=_shot(mesh,skin,test[:,[0,2]])
    if overlap==0 or not np.isfinite(forward).all():_fail('鼻描线部分脱离皮肤投影覆盖')
    # Other depth graph hits may lie on the back of the head. Only the
    # anterior sample is meaningful as a maximum visible standoff.
    return mind,float(np.max(forward-test[:,1])),overlap
def _local_strain(q,B,tri,edges):
    moved=np.linalg.norm(B-q,axis=1)>1e-8
    t=tri[np.any(moved[tri],axis=1)]
    e=edges[np.any(moved[edges],axis=1)]
    if not len(t):return {'min_normal_cos':1.,'min_area_ratio':1.,'max_area_ratio':1.,'min_edge_ratio':1.,'max_edge_ratio':1.,'moved_vertices':0}
    norm=lambda p: np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]])
    N0=norm(q);N=norm(B);s0=np.linalg.norm(N0,axis=1);s=np.linalg.norm(N,axis=1);v=s0>1e-5
    ratio=s[v]/s0[v];cos=np.sum(N[v]*N0[v],axis=1)/(s[v]*s0[v]+1e-20)
    el=lambda p:np.linalg.norm(p[e[:,0]]-p[e[:,1]],axis=1)
    E=el(q);ne=el(B);fac=ne[E>1e-5]/E[E>1e-5]
    if not np.isfinite(ratio).all() or not np.isfinite(cos).all() or np.any(ratio<.05) or np.any(cos<=0):_fail('局部面法向翻转或面积低于原来的5%；请减小鼻高/其它参数')
    if len(fac) and np.min(fac)<.05:_fail('局部边过度压缩；请减小鼻高/其它参数')
    return dict(min_normal_cos=float(cos.min()),min_area_ratio=float(ratio.min()),max_area_ratio=float(ratio.max()),min_edge_ratio=float(fac.min()),max_edge_ratio=float(fac.max()),moved_vertices=int(moved.sum()))
def _skin_cross(q,B,tri,markids):
    """Because B keeps X/Z fixed, crossings between triangle depth graphs can be
    tested in immutable X/Z overlap polygons. Do not count existing intersections,
    co-incident imported seam triangles or adjacency sharing only an edge.
    This is strictly local to changed skin; no unrelated body collision claims.
    """
    ti=tri[~np.any(np.isin(tri,markids),axis=1)]
    old=q[ti];new=B[ti];xz=old[:,:,[0,2]]
    lo=xz.min(axis=1);hi=xz.max(axis=1); ymin=np.minimum(old[:,:,1].min(1),new[:,:,1].min(1));ymax=np.maximum(old[:,:,1].max(1),new[:,:,1].max(1))
    moved=np.flatnonzero(np.max(abs(new-old),axis=(1,2))>1e-8);checked=set();overlaps=0
    for i in moved:
        pairs=np.flatnonzero(np.all(hi>=lo[i]-1e-10,axis=1)&np.all(lo<=hi[i]+1e-10,axis=1)&(ymin<=ymax[i]+1e-8)&(ymax>=ymin[i]-1e-8))
        for j in pairs:
            if i==j:continue
            key=tuple(sorted((int(i),int(j))))
            if key in checked:continue
            checked.add(key)
            poly=_clip_triangle(xz[i],xz[j])
            if not len(poly):continue
            D0=_y_at(old[i],poly)-_y_at(old[j],poly);D1=_y_at(new[i],poly)-_y_at(new[j],poly)
            if not np.isfinite(D0).all() or not np.isfinite(D1).all():continue
            overlaps+=1
            # Tolerate ≤0.004mm numerical seam overlap in the FBX.
            tol=.004
            # New crossing OR order swap of previously disjoint depth charts.
            old_lo=float(D0.min());old_hi=float(D0.max());new_lo=float(D1.min());new_hi=float(D1.max())
            # Coincident current pair with equal displacement is not a new crossing.
            if max(abs(old_lo),abs(old_hi))<=tol:
                if new_lo < -tol and new_hi>tol:_fail('重合表皮局部射线深度重新交叉')
                continue
            if (old_lo>=-tol and new_lo<-tol) or (old_hi<=tol and new_hi>tol):
                _fail('重采样产生新的面壳深度交叉或交换，请减小滑块')
    return overlaps
def evaluate_b(lm,items,proposals,value):
    """Call ONLY on incoming Face proposal excluding all nose.vertical A motion.

    Returns a JSON-compatible diagnostic. If invalid, raises ValueError and no
    proposal is committed. At zero returns a literal no-op. Other objects remain
    exactly unchanged. Caller is responsible for normal final global guards.
    """
    if isinstance(value,(bool,np.bool_)) or not isinstance(value,(int,float,np.number)) or not math.isfinite(value) or abs(value)>1:_fail('参数必须在 [-1,1]')
    value=float(value)
    if not value:return {'method':METHOD,'value':0.,'desired_tip_shift_mm':0.,'actual_tip_shift_mm':0.,'quantization_error_mm':0.,'main_surface_max_XZ_mm':0.,'caution':CAUTION}
    hit=[i for i,row in enumerate(items) if row[1]=='face']
    if len(hit)!=1:_fail('未注册唯一 Face 对象')
    j=hit[0];o,role,a,m,ds=items[j];po,pr,p,pm=proposals[j]
    if po!=o or pr!=role or p.shape!=a.shape or not np.array_equal(m,pm):_fail('输入 proposal 与受控 Face 不一致')
    rest=_xyz(a,m)*1000.;q=_xyz(p,m)*1000.
    if not np.isfinite(q).all():_fail('其它滑块结果不是有效几何')
    f=lm.get('p0_features')
    if not f or 'nose_tip_idx' not in f or 'nose_graphic' not in f:_fail('鼻部标志点未登记')
    me=o.data;me.calc_loop_triangles();tri=np.asarray([t.vertices[:] for t in me.loop_triangles],dtype=int)
    mat=np.array([me.polygons[t.polygon_index].material_index for t in me.loop_triangles])
    edges=np.asarray([e.vertices[:] for e in me.edges],dtype=int)
    g,mark,skin=_mark_island(me,tri,mat,rest,lm)
    # Use intended scalar shift from registered support envelope. It affects the
    # sampling chart ONLY, and never gets added as an actual output Z delta.
    if 'nose.vertical' not in ds:_fail('鼻高位置权重未登记')
    shift=(np.asarray(ds['nose.vertical'],float)@m[:3,:3].T)*1000.
    if np.max(abs(shift[:,:2]))>1e-6:_fail('鼻高参考场不是独立 Z 标量场')
    h=(.59*math.tanh(value/.59) if value<0 else value)*shift[:,2]
    target=q.copy();target[:,2]+=h
    W=float(lm['W'])*1000.;L=float(lm['lower'])*1000.
    ti=int(f['nose_tip_idx']);c0=rest[ti]
    xy=rest[skin].mean(axis=1);mouth=float(lm['mouthZ'])*1000.;ez=float(lm['eZ'])*1000.
    skin=skin[(abs(xy[:,0]-c0[0])<.25*W)&(xy[:,2]>mouth-.05*L)&(xy[:,2]<ez+.25*L)]
    if len(skin)<20:_fail('鼻部图表不完整')
    src_ids=np.unique(skin)
    # The same nose region is chosen from registered rest topology for all
    # comparisons. It need not contain the exact original tip vertex after other edits.
    cand=src_ids[(abs(rest[src_ids,0]-c0[0])<.04*W)&(rest[src_ids,2]>c0[2]-.20*L)&(rest[src_ids,2]<c0[2]+.20*L)]
    if len(cand)<6:_fail('鼻尖周围局部采样不足')
    tip=lambda Q: int(cand[np.argmin(Q[cand,1])])
    it=tip(q);targettip=tip(target)
    before=q[it];desired=float(target[targettip,2]-before[2])
    # Ensure the mapping remains valid on the chart that is carrying the relief.
    u=q[skin][:,:,[0,2]];v=target[skin][:,:,[0,2]]
    do=_cross2(u[:,1]-u[:,0],u[:,2]-u[:,0]);dn=_cross2(v[:,1]-v[:,0],v[:,2]-v[:,0])
    if np.any((abs(do)>.00008)&(do*dn < -.000001)):_fail('目标图表折返，不能重采样')
    orig_y=_shot(q,skin,q[src_ids][:,[0,2]])
    tar_y=_shot(target,skin,q[src_ids][:,[0,2]])
    mask=np.isfinite(orig_y)&np.isfinite(tar_y)&(abs(orig_y-q[src_ids,1])<=.006)
    ids=src_ids[mask];B=q.copy()
    dy=tar_y[mask]-orig_y[mask]
    if not np.isfinite(dy).all():_fail('重采样出现无效深度')
    # Maintain coincident FBX UV/normal split points. Only groups with a true
    # sample change are propagated. Preserve the pre-existing microscopic seam.
    _,inv=np.unique(np.round(q*1000).astype(np.int64),axis=0,return_inverse=True)
    for k in np.unique(inv[ids][abs(dy)>1e-8]):
        vals=dy[inv[ids]==k]
        if np.ptp(vals)>.005:_fail('同位置的深度样本不一致')
        members=np.flatnonzero(inv==k)
        if np.intersect1d(members,g).size:_fail('鼻描线与皮肤意外重合')
        B[members,1]+=float(np.median(vals))
    # Protect the registered aperture/lip/neck anchors from chart bleed.
    rim=np.vstack([np.asarray(eye['points']) for eye in lm['eyes']])
    anchors=np.vstack([rim,np.asarray(lm['neck']),np.asarray(f['lip_loops'])])*1000.
    anchorids=_nearest_ids(rest,anchors)
    if np.max(abs(B[anchorids]-q[anchorids]))>1e-7:_fail('重采样越过眼、唇或颈部已登记固定点')
    ia=tip(B);actual=float(B[ia,2]-before[2])
    # Preserve original projected marker-to-skin gap, but move the marker's
    # height to the actually achieved physical nose tip. It is the lone Z exception.
    basegap=_shot(q,skin,q[g][:,[0,2]])-q[g,1]
    B[g,2]=q[g,2]+actual
    B[g,1]=_shot(B,skin,B[g][:,[0,2]])-basegap
    if not np.isfinite(B).all():_fail('鼻描线不能重贴到有效皮肤表面')
    oldgap,oldmax,_=_mark_gap(q,mark,skin);mingap,maxgap,checks=_mark_gap(B,mark,skin)
    if mingap<-.004:_fail(f'鼻描线陷入皮肤 {abs(mingap):.3f}mm')
    # Large standoff is undesirable; no automatic offset lifting that hides penetration.
    if maxgap>max(oldmax+1.0,1.5):_fail('鼻描线不合理浮离皮肤')
    st=_local_strain(q,B,tri,edges);overlap=_skin_cross(q,B,tri,g)
    # Float32 roundtrip follows caller convention. The world X/Z change for
    # the main shell must remain only numerical noise in actual stored proposal.
    loc=np.ascontiguousarray(((B/1000.-m[:3,3])@np.linalg.inv(m[:3,:3]).T).astype(np.float32))
    Qactual=_xyz(loc,m)*1000.;main=np.setdiff1d(np.arange(len(B)),g)
    xz_delta=float(np.max(abs((Qactual[main]-q[main])[:,[0,2]])))
    if xz_delta>.002:_fail(f'面壳 X/Z 意外位移 {xz_delta:.4f}mm')
    # Preserve bit-identical local coords of unaffected vertices.
    touched=np.any(abs(B-q)>1e-8,axis=1);loc[~touched]=p[~touched]
    ep=_nearest_ids(rest,np.concatenate([eye['lower'] for eye in lm['eyes']])*1000.)
    lipmid=_nearest_ids(rest,np.asarray(f['lip_loops'])*1000.)
    eyez=float(np.mean(q[ep,2]));lipz=float(np.mean(q[lipmid,2]));r=lambda z:float(2*(z-lipz)/(eyez-lipz)-1) if abs(eyez-lipz)>1e-5 else None
    # The caller commits after normal global safety checks.
    proposals[j]=(o,role,loc,m)
    return dict(method=METHOD,value=value,experimental=True,desired_tip_shift_mm=desired,actual_tip_shift_mm=actual,
        quantization_error_mm=actual-desired,tip_height_before_mm=float(before[2]),tip_height_after_mm=float(B[ia,2]),
        desired_tip_height_mm=float(target[targettip,2]),tip_depth_before_mm=float(before[1]),tip_depth_after_mm=float(B[ia,1]),
        tip_position_norm_before=r(before[2]),tip_position_norm_after=r(B[ia,2]),tip_vertex_before=it,tip_vertex_after=ia,
        main_surface_max_XZ_mm=xz_delta,registered_nose_mark_vertices=int(len(g)),mark_min_clearance_before_mm=oldgap,
        mark_min_clearance_mm=mingap,mark_max_sampled_anterior_clearance_mm=maxgap,mark_overlap_checks=int(checks),skin_overlap_checks=int(overlap),
        **st,caution=CAUTION)
