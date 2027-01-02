"""Blender-only, deterministic full-head stage. No reference data or fit objectives."""
from pathlib import Path
import bpy,numpy as np,json
from numpy.linalg import norm
from face53 import common,morph,service
from contour12 import worker as w,attachments
from . import schema,fields13,relax13,transfer as tr,wrap,sheet13,optics,rim_surface
def signature(parts,rig):
    d=w.seal(parts,rig)
    for key in parts:
        if key!='Body':d[key].pop('position',None)
    return d
def coordinates(parts):return {k:w.world(ob)for k,ob in parts.items()}
def digest(parts):return {k:w.digest(w.world(ob))for k,ob in parts.items()}
def face_rows(ob):
    from native53.neck_surface import cage_triangles
    return cage_triangles(ob.data)[0]
def mesh(parts):return {k:face_rows(ob) if k=='Face' else w.triangles(ob) for k,ob in parts.items()}
def chart(context,parts):
    descriptor,items=morph._read_bind(context)
    ob,_,_,m,fields=next(item for item in items if item[1]=='face')
    def world(k):return fields[k]@m[:3,:3].T*1e3 if k in fields else np.zeros((1351,3))
    keys=[k for k in common.IDS if k in fields and k not in descriptor.get('_disabled_parameters',{}) and k!='mouth.mentolabialProjection' and np.max(abs(fields[k]))>1e-10]
    return dict(q=w.world(ob),tri=face_rows(ob),fields=np.stack([world(k)for k in keys]),keys=keys,
        **{k:world(k) for k in ('_tilt_radial','_tipLift_radial','_chinRadiusNegative')})
def attach_zone(v,t):
    q=v['Face'];p=v['PointedEars'];T=t['Face'];Z=t['PointedEars']
    ids=set(w.ear_support(q,T,p,Z));ear=w.bvh(p,Z);face=w.bvh(q,T)
    for b in p:
        hit,_,i,_=face.find_nearest(b,2.5)
        if hit is not None:ids.update(T[i])
    for i,b in enumerate(q):
        if ear.find_nearest(b,2.5)[0] is not None:ids.add(i)
    return np.array(sorted(ids),int)
def rigid_error(plain,changed,roots):
    err=0.
    for sign in (1,-1):
        use=roots[plain['Face'][roots,0]*sign>0]
        ear=plain['PointedEars'][:,0]*sign>0
        old=np.concatenate([plain['Face'][use],plain['PointedEars'][ear]])
        new=np.concatenate([changed['Face'][use],changed['PointedEars'][ear]])
        def center(p):return p-p.mean(0)
        A=center(old);B=center(new)
        U,S,V=np.linalg.svd(A.T@B);R=U@V
        if np.linalg.det(R)<0:raise ValueError('耳根变换发生镜像。')
        err=max(err,float(max(norm(A@R-B,axis=1))))
    return err
def all_contacts(v,after,t):
    new=tr.added(v,after,t)
    # Body is immutable. Verify it against every attachment as well.
    host=tr.geo(v['Body'],t['Body'])
    for k in t:
        if k in ('Body','Face'):continue
        z=set(host.overlap(tr.geo(after[k],t[k])))-set(host.overlap(tr.geo(v[k],t[k])))
        if z:new['Body/'+k]=sorted(z)
    return {k:len(a)for k,a in new.items()}
def verify_source(ordinary):
    scene=bpy.context.scene
    if not scene.get('native53_native_baked') or scene.get('face53_template_id')!=common.TEMPLATE:
        raise ValueError('定型必须基于应用生成的原生模板。')
    if json.loads(scene['native53_native_preset_json'])!=ordinary['native_preset']:raise ValueError('原生参数和模板不一致。')
    if service.read_state(bpy.context)!=common.decode(ordinary['face53_v09']) or service.read_nose_method(bpy.context)!='A_Z_WARP' or service.read_smooth_mode(bpy.context)!='OFF':
        raise ValueError('普通底座参数没有实际生效。')
def head_scale(preset):
    v=preset['values']
    return v['CustomizeHeight']/160.*((1.-.1*(min((v['CustomizeHeight']-120.)/40.,1.25)-1.)) if v['CustomizeAdjustHeight'] else 1.+.2*(v['CustomizeHead']/50.-1.))
def bind(ordinary):
    values=common.decode(ordinary['face53_v09'])
    meta={}
    if any(values.values()) or service.read_state(bpy.context)!=values:
        v,_=w.obtain()
        p=w.world(v['Face']);t=face_rows(v['Face'])
        service.apply(bpy.context,values,True,'A_Z_WARP','OFF')
        a=w.world(v['Face']);after=face_rows(v['Face'])
        if not np.array_equal(t,after):raise ValueError('普通编辑改变了面壳三角剖分。')
        additions=w.internal(w.bvh(a,t),t)-w.internal(w.bvh(p,t),t)
        if additions:raise ValueError('普通底座已引入新的内部接触，请先减小普通层的改动。')
    verify_source(ordinary)
class Head:
    def __init__(self):
        self.parts,self.rig=w.obtain()
        self.M=M=schema.params()
        self.v=v=coordinates(self.parts)
        self.t=t=mesh(self.parts)
        if not np.array_equal(t['Face'],M['full_tri']):
            raise ValueError('头部与颈部交界的实际三角剖分已变。请调整原生头部大小后重试。')
        self.signature=signature(self.parts,self.rig)
        self.base_positions=digest(self.parts)
        self.charts=c=chart(bpy.context,self.parts)
        self.basis=b=fields13.build(v['Face'],c,dict(v,**{'t_'+k:s for k,s in t.items()},extra_ear=attach_zone(v,t)),M)
        from . import paired_field,profile_core,rim_core
        paired_field.extend(v['Face'],b,M,fields13)
        profile_core.extend(v['Face'],b,M,fields13)
        rim_core.extend(v['Face'],b,M,fields13)
        self.keys,self.evaluate=rim_core.evaluator(v['Face'],c,b,fields13)
        if set(self.keys)-set(schema.names()):raise ValueError('存在未登记定型参数。')
        self.smooth=relax13.Smooth(v['Face'],M,b['locked'])
        self.srcskin=v['Face'][M['used']]
        self.oldskin=wrap.meshcheck(self.srcskin,M['tri'])
    def bundle(self,path):
        b=self.basis
        np.savez_compressed(path,keys=np.asarray(self.keys),profile=b['profile'],rim4=b['rim4'],weighted=b['weighted'],new=b['new'],names=np.asarray(b['names']),add=np.asarray(b['add']),**b['aux'])
    def restore(self):
        for k,obj in self.parts.items():
            a=w.world(obj)
            if not np.array_equal(a,self.v[k]):w.write(obj,a,self.v[k])
        if digest(self.parts)!=self.base_positions:raise ValueError('基座几何无法确切还原。')
    def store(self,desired):
        for k,r in desired.items():
            obj=self.parts[k];current=w.world(obj)
            if not np.array_equal(current,r):w.write(obj,current,r)
    def evaluate_trial(self,staged,h,style):
        v,t,M,b=self.v,self.t,self.M,self.basis
        self.store(staged)
        after=coordinates(self.parts);actual=mesh(self.parts)
        altered=[k for k in t if not np.array_equal(t[k],actual[k])]
        if altered:raise ValueError('三角剖分变化 '+'、'.join(altered))
        residual=max(float(norm(after[k]-staged[k],axis=1).max()) for k in t)
        if residual>.001:raise ValueError('存储坐标误差偏大。')
        if not np.array_equal(after['Body'],v['Body']):raise ValueError('身体网格发生了变化。')
        p=after['Face'];q=v['Face']
        if not np.array_equal(p[M['used'][b['seam']]],q[M['used'][b['seam']]]):raise ValueError('颈部共用接缝发生了偏移。')
        ear=rigid_error(v,after,M['used'][b['ear']])
        if ear>.001:raise ValueError('耳根与耳廓出现相对滑移。')
        real=self.smooth.check(p[M['used']])
        if not real['clean']:raise ValueError('写入后面壳局部应变或折角超过阈值。')
        shape={k:attachments._strain(v[k],after[k],t[k]) for k in ['Eye_L','Eye_R','Brows','Lashes','DarkCircle','Fangs','PointedEars']}
        shape['oral']=attachments._strain(q,p,t['Face'][M['groups']<2])
        shape['nose_stroke']=attachments._strain(q,p,t['Face'][M['groups']==2])
        bad=[k for k,a in shape.items()if not sheet13.valid(a)]
        if bad:raise ValueError('附件伸缩或法向异常 '+'、'.join(bad))
        add=all_contacts(v,after,t)
        if add:raise ValueError('新增三角面接触 '+str(add))
        if wrap.meshcheck(p[M['used']],M['tri'])-self.oldskin:raise ValueError('面壳自交。')
        cov=tr.coverage_report(v,after,t,M)
        if not cov['passed']:raise ValueError('眼眶覆盖不足。')
        if h and max(r['rim_gap']for r in h['eyes'].values())>.001:raise ValueError('眼片边界出现缝隙。')
        a=fields13.phys_rings(M)
        from scipy.spatial import cKDTree
        gap=max(float(cKDTree(after[key]).query(p[r])[0].max()) for key,r in zip(('Eye_R','Eye_L'),a))
        if gap>.001:raise ValueError('眼缘与眼片没有共同跟随。')
        if signature(self.parts,self.rig)!=self.signature:raise ValueError('骨骼、权重、UV、网格拓扑或材质槽发生变化。')
        return dict(style=style,stored=real,ear_error_mm=ear,rim_max_mm=gap,precision_mm=residual,added=add,
            geometry=shape,coverage=cov,corrections=h.get('corrections',{}),eyes=h.get('eyes',{}),lashes=h.get('lashes',{}),
            mouth=h.get('mouth',{}),topology_uv_weights_bones_unchanged=True)
    def apply(self,settings,*,legacy_rim=False):
        options=schema.checked(settings,self.keys)
        v=self.v
        x=np.array([options.get(k,0.)for k in self.keys])
        raw,_=self.evaluate(x)
        rings=fields13.phys_rings(self.M)
        if not legacy_rim:raw=rim_surface.project(raw,rings)
        q,meta=self.smooth.solve(raw)
        if not legacy_rim:
            # Relaxation can make a shallow adjacent segment turn inward again.
            # Recheck both constraints together; never waive the skin limits.
            for _ in range(5):
                corrected=rim_surface.project(q,rings)
                if np.array_equal(corrected,q):break
                q=corrected
                meta['stored']=self.smooth.check(q[self.M['used']])
                if meta['stored']['clean']:break
                q,meta=self.smooth.solve(q)
            rim_surface.check(q,rings)
        if not meta['stored']['clean']:raise ValueError('定型幅度过大，请收回最近改动。已保留上一次提交。')
        errors=[]
        changed=not np.array_equal(q,v['Face'])
        fallback=('project','blend','ray')
        styles=fallback if options else (('native_rim',*fallback) if changed else ('identity',))
        for style in styles:
            try:
                if style=='native_rim':
                    staged,h=rim_surface.native(v,rings),{}
                elif style in fallback:
                    staged,h=wrap.fit(v,self.t,q,self.M,style,surface_test=lambda p:self.smooth.check(p[self.M['used']])['clean'])
                else:
                    staged,h=v,{}
                aligned=staged
                lens={'amount':0.,'reason':'unchanged'}
                if options and not h['added'] and not h['failed_strain']:
                    try:aligned,lens=optics.align(v,staged,self.t)
                    except (ValueError,np.linalg.LinAlgError):lens={'amount':0.,'reason':'keep_valid_assembly'}
                try:report=self.evaluate_trial(aligned,h,style)
                except ValueError:
                    if aligned is staged:raise
                    report=self.evaluate_trial(staged,h,style)
                    lens={'amount':0.,'reason':'full_check_fallback'}
                report['optics']=lens
                report['rimConstrained']=not legacy_rim
                result=dict(report,relaxation=meta,source_positions=self.base_positions,all_positions_sha=digest(self.parts),
                    bones=len(self.rig.data.bones),vertices=len(q),triangles=len(self.t['Face']),axes=len(self.keys),seam_points=int(self.basis['seam'].sum()))
                return result
            except (ValueError,np.linalg.LinAlgError) as ex:
                errors.append(str(ex))
                if '面壳局部' in str(ex) or '三角剖分' in str(ex) or '耳根与' in str(ex):break
        self.restore()
        raise ValueError(' / '.join(dict.fromkeys(errors)))
def save(head,doc,report,dest,*,include_fields=False):
    report['chestWeights']=json.loads(bpy.context.scene.get('native53_chest_weights_json','{}'))
    report['chestPose']=json.loads(bpy.context.scene.get('native53_chest_pose_json','{\"gain\":1,\"limited\":false}'))
    scene=bpy.context.scene
    scene['huixiang_recipe']=json.dumps(doc,ensure_ascii=False,sort_keys=True)
    scene['huixiang_positions']=json.dumps(report['all_positions_sha'],sort_keys=True)
    report.update(source_fit=scene['native53_source_fit_id'],head_scale=head_scale(doc['ordinary']['native_preset']),
        weights=doc['weights'],schema=doc['schema'],keys=head.keys)
    dest=Path(dest);dest.mkdir(exist_ok=False,parents=True)
    if include_fields:head.bundle(dest/'basis.npz')
    common.atomic_json(dest/'Portrait.hx.json',doc)
    bpy.context.preferences.filepaths.save_version=0
    target=dest/'state.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(target),load_ui=False,use_scripts=False)
    morph._CACHE=None
    parts,rig=w.obtain()
    result=coordinates(parts);t=mesh(parts)
    # Protected lower-face edits have their own stricter bitwise anchor audit.
    if 'lowerFace' not in report and report['rimConstrained']:
        rim_surface.check(result['Face'],fields13.phys_rings(head.M))
    verify_source(doc['ordinary'])
    if json.loads(bpy.context.scene['huixiang_recipe'])!=doc:raise ValueError('配方回读不一致。')
    if digest(parts)!=report['all_positions_sha'] or signature(parts,rig)!=head.signature or any(not np.array_equal(t[k],head.t[k])for k in t):
        raise ValueError('重新打开时几何、骨架、权重或属性发生变化。')
    np.savez_compressed(dest/'points.npz',**result,**{'t_'+k:a for k,a in t.items()})
    report.update(cold_read=True,file_sha=solver_sha(target),mesh_sha=solver_sha(dest/'points.npz'))
    if include_fields:report.update(basis_sha=solver_sha(dest/'basis.npz'))
    common.atomic_json(dest/'receipt.json',report)
    return report
def solver_sha(path):return schema.solver.sha(path)
