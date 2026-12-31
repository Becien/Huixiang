"""Fail-closed extension gating for optional native attachments.

Native original (72) controls already deform these source objects via their own
CK fields. This module only governs the additional Face53 controls. Until a
verified continuous attachment warp is available, do not move the nearby skin
under enabled optional meshes. Never hide or alter the user's native choices.
"""
import math
import hashlib
import numpy as np

REST='.face53_optional_rest_v1'
SIGN='face53_optional_rest_signature_v1'
INIT='face53_optional_initialized_v1'

def _optional_rest(context,o,face_row):
    """Persist source optional coordinates before *any* extension edit."""
    from .morph import _read, _stable_toposig
    me=o.data;attr=me.attributes.get(REST);stored=me.get(SIGN);ts=_stable_toposig(me)
    if (attr is None)!=(stored is None):raise ValueError(o.name+': optional rest data missing or corrupt')
    if attr is None:
        if context.scene.get(INIT):raise ValueError(o.name+': registered optional rest missing; refusing to rebind')
        face,_,a,_,_=face_row
        if not np.array_equal(_read(face.data.vertices,'co'),a):raise ValueError(o.name+': untrusted optional rest on already deformed face')
        buf=_read(me.vertices,'co');attr=me.attributes.new(REST,'FLOAT_VECTOR','POINT');attr.data.foreach_set('vector',buf.ravel())
        stored=ts+':'+hashlib.sha256(buf.tobytes()).hexdigest();me[SIGN]=stored
    if attr.data_type!='FLOAT_VECTOR' or attr.domain!='POINT' or len(attr.data)!=len(me.vertices):raise ValueError(o.name+': corrupt optional source rest')
    a=_read(attr.data,'vector');sig=ts+':'+hashlib.sha256(a.tobytes()).hexdigest()
    if sig!=stored:raise ValueError(o.name+': optional topology/rest mismatch')
    return a

def _rest_all(context,items):
    row=next(row for row in items if row[1]=='face');result={}
    for o in context.scene.objects:
        if o.type=='MESH' and o.get('native53_role',o.name) in ('DarkCircle','Fangs'):result[o.name]=_optional_rest(context,o,row)
    if result:context.scene[INIT]=True
    return result

def bind_optional(context,lm,items):
    """Return parameter->reason for visible DarkCircle/Fangs attachments.

    items are completed (object,role,rest,matrix,local_fields) bind rows. Use
    actual source fields rather than guessed control names; consider all
    possible additive displacements as a conservative per-vertex reach bound.
    Geometry with nonzero support in the optional part's padded envelope is
    not yet attachment-safe. Controls with identically zero nearby face
    support (e.g. iris scale) remain available. Disabled native parts impose
    no restriction. Does not modify any mesh or object visibility.
    """
    from .morph import _world, PARAM_IDS
    face,_,a,m,ds=next(row for row in items if row[1]=='face')
    rest_by_name=_rest_all(context,items)
    q=_world(a,m);tol=1e-8;raw={};reach=np.zeros(len(q))
    for k in PARAM_IDS:
        if k not in ds:continue
        v=np.linalg.norm(ds[k]@m[:3,:3].T,axis=1)
        if k=='jaw.chinRadius' and '_chinRadiusNegative' in ds:v=np.maximum(v,np.linalg.norm(ds['_chinRadiusNegative']@m[:3,:3].T,axis=1))
        if k in ('orbit.tilt','nose.tipLift'):
            v*=math.sin(math.radians(10));rad='_tilt_radial' if k=='orbit.tilt' else '_tipLift_radial'
            if rad in ds:v+=(1-math.cos(math.radians(10)))*np.linalg.norm(ds[rad]@m[:3,:3].T,axis=1)
        raw[k]=v;reach+=v
    # Use all triangle vertices if ANY vertex can enter the padded optional
    # envelope; affine surface interpolation lies within the triangle.
    face.data.calc_loop_triangles();tri=np.asarray([t.vertices[:] for t in face.data.loop_triangles],int)
    disabled={};details={}
    for o in context.scene.objects:
        name=o.get('native53_role',o.name)
        if o.type!='MESH' or name not in ('DarkCircle','Fangs') or o.hide_render:continue
        co=rest_by_name[o.name];pts=_world(co,np.asarray(o.matrix_world,float));pad=.008 if name=='DarkCircle' else .004
        # Axis-aligned per-triangle sweep envelope encloses even arbitrary
        # sums of permitted linear fields and exact bounded rotations.
        V=q[tri];R=reach[tri][...,None];lo=np.min(V-R,axis=1);hi=np.max(V+R,axis=1)
        plo=pts.min(0)-pad;phi=pts.max(0)+pad
        nearby=tri[np.all((lo<=phi)&(hi>=plo),axis=1)]
        ix=np.unique(nearby.ravel())
        hits=[k for k,v in raw.items() if len(ix) and np.any(v[ix]>tol)]
        # Resampled B moves relief nonlinearly rather than the bounded A field;
        # conservatively block nose.vertical when its region may overlap either
        # attachment. Other methods remain selectable with zero nose slider.
        if name=='DarkCircle' and 'nose.vertical' not in hits:hits.append('nose.vertical')
        for k in hits:
            why=f'{name} 已启用；未验证该新增参数在其接触区域的附着重算。原生参数仍可正常使用。'
            disabled[k]=(disabled[k]+'；'+why) if k in disabled else why
        details[name]={'candidate_face_triangles':int(len(nearby)),'candidate_face_vertices':int(len(ix)),'blocked':hits,'padding_mm':pad*1000}
    lm['_optional_attachment_gates']=details
    return disabled

def bind_follow(context,lm,items):
    """Bind DarkCircle to actual outer-skin triangles using original offset.

    Return True only if all original projected contact samples lie on the skin
    and are separated. This is experimental until follow proposal validates.
    Fangs retain conservative gates: a pointwise warp could shear rigid teeth.
    """
    from .morph import _world
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    face,_,a,m,ds=next(row for row in items if row[1]=='face'); q=_world(a,m)
    face.data.calc_loop_triangles();tri=np.asarray([t.vertices[:] for t in face.data.loop_triangles if face.data.materials[t.material_index].name in ('AK_Complexion','AK_Skin')],int)
    bvh=BVHTree.FromPolygons([Vector(p) for p in q],tri.tolist(),all_triangles=True)
    rest_by_name=_rest_all(context,items)
    records={}
    lm['_native_optional_follow']={}
    for o in context.scene.objects:
        if o.type!='MESH' or o.get('native53_role',o.name)!='DarkCircle' or o.hide_render:continue
        a0=rest_by_name[o.name];m0=np.asarray(o.matrix_world,float);p=_world(a0,m0); picks=[]; bary=[]; offsets=[]
        for v in p:
            hit,n,i,d=bvh.ray_cast(Vector((float(v[0]),-.5,float(v[2]))),Vector((0,1,0)),1.)
            if hit is None:return False
            h=np.array(hit);t=tri[i];s=q[t];A=(s[1:]-s[0]).T;coef=np.linalg.lstsq(A,h-s[0],rcond=None)[0];w=np.r_[1-coef.sum(),coef]
            if np.min(w)<-.00005 or not (.0001<h[1]-v[1]<.004):return False
            picks.append(t);bary.append(w);offsets.append(v-h)
        o.data.calc_loop_triangles();ot=np.array([x.vertices[:] for x in o.data.loop_triangles],int)
        gap,count=_projected_gap(p[ot],q[tri])
        if not count or gap<.0001:return False
        records[o.name]={'object':o,'rest':a0,'matrix':m0,'points':p,'skin':tri,'picks':np.asarray(picks),'bary':np.asarray(bary),'offsets':np.asarray(offsets),'tri':ot,'face_rest':q.copy()}
    lm['_native_optional_follow']=records
    return True

def propose_follow(lm,proposals,values):
    """Return validated but uncommitted (object, local coordinates) rows.

    Preserve original anterior offset after barycentric surface transport.
    Independent projected overlap clipping over ALL triangle interiors is
    required; unsafe candidates raise and must not commit any mesh changes.
    """
    from .morph import _world
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    _,_,a,m=next(row for row in proposals if row[1]=='face');q=_world(a,m);out=[];report={}
    for name,r in lm.get('_native_optional_follow',{}).items():
        p=np.sum(q[r['picks']]*r['bary'][:,:,None],axis=1)+r['offsets']
        keep=(not any(values.values()) or np.array_equal(q,r['face_rest']))
        if keep:p=r['points'].copy()
        elif not np.isfinite(p).all():raise ValueError(name+': invalid optional contact proposal')
        t=r['tri'];old=r['points'];N=np.cross(old[t[:,1]]-old[t[:,0]],old[t[:,2]]-old[t[:,0]]);N1=np.cross(p[t[:,1]]-p[t[:,0]],p[t[:,2]]-p[t[:,0]]);sz=np.linalg.norm(N,axis=1);good=sz>1e-11
        if np.any(np.sum(N[good]*N1[good],axis=1)<=0) or np.any(np.linalg.norm(N1[good],axis=1)<.05*sz[good]):raise ValueError(name+': overlay foldover; extension edit rejected')
        gap,count=_projected_gap(p[t],q[r['skin']]);
        if count==0 or gap<.0001:raise ValueError(name+f': overlay-skin separation insufficient ({1000*gap:.4f}mm); extension edit rejected')
        mat=r['matrix'];local=np.ascontiguousarray((p-mat[:3,3])@np.linalg.inv(mat[:3,:3]).T,dtype=np.float32)
        if keep:local=r['rest'].copy()
        out.append((r['object'],local));report[name]={'minimum_skin_gap_mm':float(gap*1000),'triangle_overlap_pairs':count,'moved_vertices':int((np.linalg.norm(p-old,axis=1)>1e-8).sum())}
    return out,report

def _projected_gap(overlay,skin):
    """Exact minimum anterior interval on projected triangle overlap polygons."""
    def cross(a,b):return a[0]*b[1]-a[1]*b[0]
    def clip(subject,tri):
        sg=np.sign(cross(tri[1]-tri[0],tri[2]-tri[0]));poly=list(subject)
        if not sg:return []
        for a,b in zip(tri,np.roll(tri,-1,axis=0)):
            if not poly:break
            old=poly[-1];od=sg*cross(b-a,old-a);out=[]
            for cur in poly:
                cd=sg*cross(b-a,cur-a)
                if (cd>=-1e-12)!=(od>=-1e-12):out.append(old+(cur-old)*od/(od-cd))
                if cd>=-1e-12:out.append(cur)
                old=cur;od=cd
            poly=out
        return poly
    def plane(t):return np.linalg.solve(np.column_stack((t[:,[0,2]],np.ones(3))),t[:,1])
    sx=skin[:,:,[0,2]];lo=sx.min(1);hi=sx.max(1);gap=np.inf;count=0
    valid=np.abs(np.cross(sx[:,1]-sx[:,0],sx[:,2]-sx[:,0]))>1e-12
    for t in overlay:
        tx=t[:,[0,2]]
        if abs(cross(tx[1]-tx[0],tx[2]-tx[0]))<1e-12:continue
        tp=plane(t)
        for j in np.flatnonzero(valid&np.all((lo<=tx.max(0))&(hi>=tx.min(0)),axis=1)):
            p=np.asarray(clip(tx,sx[j]))
            if len(p)<3:continue
            if abs(sum(cross(a,b)for a,b in zip(p,np.roll(p,-1,axis=0))))<1e-14:continue
            g=np.column_stack((p,np.ones(len(p))))@(plane(skin[j])-tp);gap=min(gap,float(np.min(g)));count+=1
    return gap,count

def bind_fangs(context,lm,items):
    """Independent rigid-tooth candidate. Fit each side's local mouth patch; never shear individual teeth."""
    from .morph import _world
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    face,_,a,m,ds=next(row for row in items if row[1]=='face');q=_world(a,m)
    face.data.calc_loop_triangles();alltri=np.asarray([t.vertices[:] for t in face.data.loop_triangles],int)
    tri=np.asarray([t.vertices[:] for t in face.data.loop_triangles if face.data.materials[t.material_index].name=='AK_Features'],int)
    bvh=BVHTree.FromPolygons([Vector(p) for p in q],tri.tolist(),all_triangles=True)
    rest_by_name=_rest_all(context,items)
    lm['_native_fangs_follow']={}
    for o in context.scene.objects:
        if o.type!='MESH' or o.get('native53_role',o.name)!='Fangs' or o.hide_render:continue
        a0=rest_by_name[o.name];m0=np.asarray(o.matrix_world,float);p=_world(a0,m0);groups=[]
        o.data.calc_loop_triangles();ot=np.asarray([x.vertices[:] for x in o.data.loop_triangles],int)
        if len(p)!=12 or not all(np.sum(p[:,0]*sg>0)==6 for sg in (-1,1)):return False
        for sg in (-1,1):
            ids=np.flatnonzero(p[:,0]*sg>0);hits=[];ws=[]
            for v in p[ids]:
                h,n,i,d=bvh.find_nearest(Vector(v));
                if h is None or d>.003:return False
                t=tri[i];s=q[t];coef=np.linalg.lstsq((s[1:]-s[0]).T,np.array(h)-s[0],rcond=None)[0]
                hits.append(t);ws.append(np.r_[1-coef.sum(),coef]);
            hits=np.array(hits);ws=np.array(ws);patch=np.sum(q[hits]*ws[:,:,None],axis=1)
            if np.linalg.matrix_rank(patch-patch.mean(0),tol=1e-6)<2:return False
            groups.append((ids,hits,ws,patch))
        ftree=BVHTree.FromPolygons([Vector(v) for v in q],alltri.tolist(),all_triangles=True);ttree=BVHTree.FromPolygons([Vector(v) for v in p],ot.tolist(),all_triangles=True)
        if ftree.overlap(ttree):return False # no preexisting unresolved intersection acceptance
        lm['_native_fangs_follow'][o.name]={'object':o,'matrix':m0,'rest':a0,'points':p,'face_rest':q.copy(),'face_tri':alltri,'tri':ot,'groups':groups}
    return True

def propose_fangs(lm,proposals,values):
    from .morph import _world
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    _,_,a,m=next(row for row in proposals if row[1]=='face');q=_world(a,m);out=[];report={}
    for name,r in lm.get('_native_fangs_follow',{}).items():
        old=r['points'];p=old.copy();keep=(not any(values.values()) or np.array_equal(q,r['face_rest']));resid=[]
        if not keep:
            for ids,hits,ws,patch in r['groups']:
                patch1=np.sum(q[hits]*ws[:,:,None],axis=1);c=patch.mean(0);c1=patch1.mean(0)
                u,s,v=np.linalg.svd((patch-c).T@(patch1-c1));R=u@v
                if np.linalg.det(R)<0:u[:,-1]*=-1;R=u@v
                resid.extend(np.linalg.norm((patch-c)@R+c1-patch1,axis=1).tolist());p[ids]=(old[ids]-c)@R+c1
        if resid and max(resid)>.00035:raise ValueError(name+': mouth patch too distorted for rigid fang attachment')
        ftree=BVHTree.FromPolygons([Vector(v) for v in q],r['face_tri'].tolist(),all_triangles=True);ttree=BVHTree.FromPolygons([Vector(v) for v in p],r['tri'].tolist(),all_triangles=True)
        if ftree.overlap(ttree):raise ValueError(name+': fang-skin triangle collision; extension edit rejected')
        near=np.array([ftree.find_nearest(Vector(v))[3] for v in p]);
        if near.min()<.00006 or near.max()>.003:raise ValueError(name+': fang clearance invalid')
        mat=r['matrix'];local=r['rest'].copy() if keep else np.ascontiguousarray((p-mat[:3,3])@np.linalg.inv(mat[:3,:3]).T,dtype=np.float32)
        out.append((r['object'],local));report[name]={'minimum_surface_gap_mm':float(near.min()*1000),'maximum_surface_gap_mm':float(near.max()*1000),'patch_fit_max_mm':float(max(resid)*1000) if resid else 0.,'moved_vertices':int((np.linalg.norm(p-old,axis=1)>1e-8).sum())}
    return out,report
