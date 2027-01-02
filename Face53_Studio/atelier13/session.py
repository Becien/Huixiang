"""Session for the face workshop. The whole-body and R12 editors remain independent."""
from pathlib import Path
import base64,copy,json,threading,uuid,hashlib
import numpy as np
from contour12.session import Workshop,example,_read,_newid,_recipe,_normalize
from face53_cli import ROOT,common,safe_name
from native53 import state
from . import schema,fields13,lower_core,lower_service
from .schema import solver
def examples():return {}
def stamp():
    from native53.rig_profile import selected,manifest
    from native53.rig_names import fingerprint
    rig_stamp=selected()+':'+manifest()['rigData_sha256']+':'+fingerprint(manifest()['names'])
    native=schema.DIR.parent/'native53'
    hashes=''.join(solver.sha(path) for path in [schema.DIR/'engine.py',schema.DIR/'schema.py',schema.DIR/'worker.py',
                    schema.DIR/'lash_profiles.py',schema.DIR/'lash_form.py',schema.DIR/'trial_parts.py',schema.DIR/'rim_surface.py',
                    native/'body_topology.py',native/'neck_retopo.py',native/'neck_surface.py',native/'open_head.py',native/'rig_names.py',native/'chest_pose.py',native/'chest_width.py',native/'chest_weights.py',native/'state.py',native/'shape_driver.py',native/'geometry.py'])
    return hashlib.sha256((rig_stamp+lower_core.identity()+hashes).encode('ascii')).hexdigest()
def signature(d):return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8')).hexdigest()
def compact(s):
    m=s['report']
    chest=copy.deepcopy(m.get('chestPose',{'gain':1.,'limited':False}))
    return {'chestPose':chest,'chestWeights':copy.deepcopy(m.get('chestWeights',{})),**{key:copy.deepcopy(m[key])for key in ['cold_read','bones','vertices','triangles','axes','seam_points','head_scale','style','ear_error_mm','rim_max_mm','precision_mm','added','topology_uv_weights_bones_unchanged','geometry','stored','relaxation','all_positions_sha','optics']}}
def basis(seed):
    data=seed['path']/'basis.npz'
    if solver.sha(data)!=seed['report']['basis_sha']:raise ValueError('基座预览数据已变化。')
    with np.load(data,allow_pickle=False)as z:
        v={k:z[k]for k in ('weighted','new','profile','rim4')}
        v.update(names=z['names'].tolist(),add=z['add'].tolist(),aux={k:z[k]for k in z if k.startswith('_')})
    from . import rim_core
    return rim_core.evaluator(seed['mesh']['Face'],{},v,fields13)
def mesh_json(stage):
    m=stage['mesh']
    from native53.neck_retopo import refit_face,retile_face
    from native53 import open_head
    # The canonical cage and its parameter / anchor certificates stay unchanged.
    # Every displayed Face uses the same derived physical output surface.
    out={}
    for k,v in m.items():
        if k.startswith('t_') or k=='Body':continue
        t=m['t_'+k]
        if k=='Face':
            v=refit_face(v);t,_=retile_face(t);t=open_head.display(t)
        out[k]={'v':np.round(v,5).ravel().tolist(),'t':t.ravel().tolist()}
        if k=='Face':out[k]['skipRows']=list(open_head.SKIP)
    return out
class Portrait(Workshop):
    def __init__(self,whole):
        self.parent=whole;self.lock=threading.RLock()
        self.blender=whole.blender
        self.root=Path(whole.work)/'portraits'
        self.presets=self.root/'presets';self.presets.mkdir(parents=True,exist_ok=True)
        self.epoch=self.root/'stages'/_newid();self.epoch.mkdir(parents=True)
        self.current=None;self.generation=None
        self.cache={};self._identity=stamp()
        self.refs=state.active_control_specs()
    def _stamp(self):
        if self._identity!=stamp():raise ValueError('算法已更新，请重启绘相。')
    def _live(self,t):
        self._stamp()
        if not self.current or t!=self.generation:raise ValueError('面部状态已更新，请重新读取当前提交。')
        return self.current
    def _check(self,s):
        self._stamp()
        if not s['blend'].is_file() or solver.sha(s['blend'])!=s['report']['file_sha']:
            raise ValueError('基座或提交文件的内容已变化，请重新载入。')
        if _read(s['path']/'Portrait.hx.json')!=s['recipe']:raise ValueError('配方与本次提交不符。')
    def _record(self,dest,recipe):
        report=_read(dest/'receipt.json')
        schema.unpack(recipe)
        if not report.get('cold_read')or report['mesh_sha']!=solver.sha(dest/'points.npz') or report['weights']!=recipe['weights']:
            raise ValueError('提交回读或定型表校验未通过。')
        with np.load(dest/'points.npz',allow_pickle=False)as f:
            arrays={k:f[k]for k in f if k not in ('Body','t_Body')}
        for k,x in arrays.items():
            if not k.startswith('t_')and hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()!=report['all_positions_sha'][k]:
                raise ValueError('回读坐标校验失败 '+k)
        result=dict(blend=dest/'state.blend',path=dest,mesh=arrays,report=report,recipe=recipe)
        self._check(result)
        return result
    def _stage(self,operation,source,doc,positions=None,*,legacy_rim=False):
        self._stamp()
        f=self._id();input_file=f.with_suffix('.json')
        code=solver.sha(source)
        common.atomic_json(input_file,dict(source_sha=code,recipe=doc,positions=positions,legacyRim=legacy_rim))
        self._run(source,'atelier13/worker.py',[operation,input_file,f],timeout=420)
        if solver.sha(source)!=code:raise ValueError('运行期间基座被修改。')
        return self._record(f,doc)
    def _seed(self,ordinary,*,legacy_rim=False):
        self._stamp()
        ordinary=_normalize(ordinary)
        ident=signature(ordinary)+(':old-rim' if legacy_rim else '')
        if ident in self.cache:
            data=self.cache[ident];self._check(data)
            return data
        dest=self._id();req=dest.with_suffix('.json')
        common.atomic_json(req,dict(native_preset=ordinary['native_preset']))
        self._run(None,'native53/build_template.py',[req,dest])
        bind=_read(dest/'binding.json')
        if not bind['indexed_shape_extension_ready'] or bind['native_preset']!=ordinary['native_preset']:
            raise ValueError('该组原生参数没有通过面壳绑定。')
        doc=schema.document(ordinary,{},schema.names())
        seed=self._stage('seed',dest/'template.blend',doc,legacy_rim=legacy_rim)
        seed['keys'],seed['evaluate']=basis(seed)
        if seed['keys']!=seed['report']['keys']:raise ValueError('定型字段错位。')
        self.cache[ident]=seed
        while len(self.cache)>5:self.cache.pop(next(iter(self.cache)))
        return seed
    def _prepare(self,ordinary,values,label,lash=None,layered=None):
        from .finish import trace
        trace(ordinary['native_preset'])
        def rebuild(legacy=False):
            seed=self._seed(ordinary,legacy_rim=legacy)
            doc=schema.document(ordinary,values,seed['keys'],lash)
            if not doc['values'] and 'lashGuide' not in doc:return seed,seed
            return seed,self._stage('shape',seed['blend'],doc,seed['report']['all_positions_sha'],legacy_rim=legacy)
        try:seed,anchor=rebuild()
        except ValueError:
            # Older locked combinations can be outside the new feasible set.
            # Only a verified lower-face lock may retry the original solver.
            if layered is None:raise
            seed,anchor=rebuild(True)
        stage=anchor
        if layered is not None:
            # A pre-constraint protected portrait can only replay on its exact
            # original anchor. lower_service.build checks the SHA and all locks.
            if anchor['report']['rimConstrained'] and layered['lowerFace']['anchor']!=anchor['report']['all_positions_sha']['Face']:
                seed,anchor=rebuild(True)
            stage=lower_service.build(self,anchor,layered)
        self._check(seed);self._check(stage)
        self.current=dict(label=label,seed=seed,stage=stage,anchor=anchor,ordinary=ordinary,pending_fit=False)
        self.generation=_newid()
    def start(self,source='Base',native=None):
        with self.lock:
            ordinary=example(source,self.parent)
            old=copy.deepcopy(ordinary['native_preset'])
            if native:
                st=state.NativeState(ordinary['native_preset']);st.set_controls(native)
                ordinary={**ordinary,'native_preset':st.preset}
            self._prepare(ordinary,{},source)
            self.current['pending_fit']=old!=ordinary['native_preset']
            self.current['origin']=schema.document({**ordinary,'native_preset':old},{},schema.names())
            return self.status()
    def status(self,mesh=False):
        with self.lock:
            self._stamp()
            now=self.current
            lib=sorted(p.name[:-8] for p in self.presets.glob('*.hx.json')if p.is_file()and not p.is_symlink())
            result=dict(ready=bool(now),stamp=self.generation,user=lib,examples=sorted(examples()),version=lower_core.VERSION)
            if not now:return result
            stage=now['stage'];source=now['seed'];p=now['ordinary']['native_preset']
            result.update(label=now['label'],recipe=copy.deepcopy(stage['recipe']),health=compact(stage),
                         pending_fit=now['pending_fit'] and 'huixiang_finish' not in p,
                         native={v['id']:state._read(p,v['id']) for v in self.refs})
            if 'lowerFace'in stage['report']:
                result['health']['lowerFace']=copy.deepcopy(stage['report']['lowerFace'])
            if mesh:
                from native53 import open_head
                result.update(mesh=mesh_json(stage),baseline=mesh_json(source),controls=schema.catalog(),
                              nativeControls=self.refs,roles=schema.params()['groups'][open_head.RETAIN].tolist(),mouth=solver.fields()['mouth'].tolist())
            return result
    def draft(self,stamp,values,replace=True,*,display=True):
        with self.lock:
            c=self._live(stamp)
            lower_service.plain(c)
            seed=c['seed'];data={}if replace else c['stage']['recipe']['values']
            updates=schema.checked(values,seed['keys'])
            opts={k:v for k,v in data.items() if k not in values}|updates
            x=np.asarray([opts.get(k,0.) for k in seed['keys']])
            q,_=seed['evaluate'](x)
            from . import rim_surface
            q=rim_surface.project(q,fields13.phys_rings(schema.params()))
            base=seed['mesh']['Face']
            if display:
                from native53.neck_retopo import refit_face
                q,base=refit_face(q),refit_face(base)
            delta=q-base
            return dict(stamp=stamp,values=opts,peak_mm=float(np.linalg.norm(delta,axis=1).max()),
                         xyz=q.round(5).ravel().tolist(),preview_only=True)
    def apply(self,stamp,values,replace=True,native=None,lash='keep'):
        with self.lock:
            rec=self._live(stamp)
            ordinary=rec['ordinary'];opts=self.draft(stamp,values,replace)['values']
            if native:
                st=state.NativeState(ordinary['native_preset']);st.set_controls(native)
                ordinary={**ordinary,'native_preset':st.preset}
            style=rec['stage']['recipe'].get('lashGuide')if lash=='keep'else lash
            self._prepare(ordinary,opts,rec['label'],style)
            self.current['origin']=rec.get('origin',rec['stage']['recipe'])
            self.current['pending_fit']=any(self.current['stage']['recipe'][k]!=self.current['origin'][k]for k in ('values','ordinary'))
            return self.status()
    def save(self,stamp,name):
        with self.lock:
            c=self._live(stamp);self._check(c['stage'])
            file=self.presets/(safe_name(name)+'.hx.json')
            if file.exists()or name in examples():raise ValueError('已有同名配方，请使用新名称。')
            common.atomic_json(file,c['stage']['recipe'])
            return dict(name=name,file=str(file),stamp=stamp)
    def import_recipe(self,recipe):
        if isinstance(recipe,dict) and recipe.get("schema")=="huixiang.manual-file/1":
            from .manual_recipe import unpack as unpack_file
            recipe=unpack_file(recipe)
        recipe=schema.current_face_shell(recipe)
        with self.lock:
            ordinary,values=schema.unpack(recipe)
            self._prepare(ordinary,values,'导入配方',recipe.get('lashGuide'),recipe if 'lowerFace'in recipe else None)
            return self.status()
    def load(self,name):
        with self.lock:
            s=safe_name(name)
            f=examples().get(s,self.presets/(s+'.hx.json'))
            if not f.is_file()or f.is_symlink()or f.stat().st_size>500000:raise ValueError('没有找到有效配方。')
            doc=schema.current_face_shell(_read(f));ordinary,values=schema.unpack(doc)
            self._prepare(ordinary,values,s,doc.get('lashGuide'),doc if 'lowerFace'in doc else None)
            return self.status()
    def render(self,stamp,yaw=0,size=640,clay=False,parts=True,before=False,trial=False,socket=False,frame='face'):
        with self.lock:
            c=self._live(stamp)
            if type(yaw)not in(int,float) or not -180<=yaw<=180 or type(size)is not int or not 128<=size<=2048:
                raise ValueError('视角应在 ±180° 内，图像边长应为 128 至 2048 像素。')
            if any(type(i)is not bool for i in (clay,parts,before,trial,socket)):raise ValueError('预览开关必须是布尔值。')
            if frame not in ('face','full','half','torso','hands','feet','wrist','elbow','knee'):raise ValueError('未知的画幅。')
            if frame!='face'and (trial or socket):raise ValueError('试戴与裸眶模式只适用于 face。')
            if frame not in ('face','full') and yaw not in (0,40,90):raise ValueError('关节和局部视图仅支持 0、40、90 度。')
            if socket and (trial or clay):raise ValueError('眼眶实拍不能同时启用试戴或灰模。')
            if trial and (not parts or clay):raise ValueError('眉眼试戴不与纯形体或隐藏五官模式叠加。')
            s=c['seed']if before else c['stage'];self._check(s)
            dest=self._id().with_suffix('.png')
            self._run(s['blend'],'atelier13/render.py',[dest,str(yaw),str(size),'1'if clay else '0','1'if parts else '0','2'if socket else '1'if trial else '0',frame])
            self._check(s)
            if not dest.is_file():raise ValueError('没有产生预览文件。')
            return dest
    def lash_source(self,stamp):
        """Save editable lash geometry and verified motion controls without modifying the base."""
        with self.lock:
            c=self._live(stamp)
            stage=c['stage'];self._check(stage)
            settings=stage['recipe'].get('lashGuide')
            if not settings:
                raise ValueError('请先在片状睫毛中选择一款，检查并应用后再另存。')
            points=stage['path']/'points.npz'
            report=stage['report']
            if solver.sha(points)!=report['mesh_sha'] or _read(stage['path']/'receipt.json')!=report:
                raise ValueError('当前面部顶点或回读记录已变化，请重新载入。')
            base=self.root/'eyelashes'
            if base.is_symlink() or base.resolve().parent!=self.root.resolve():
                raise ValueError('请检查睫片目录。')
            base.mkdir(parents=True,exist_ok=True)
            out=base/('Lash_'+_newid()[:16])
            if out.exists() or out.is_symlink():
                raise ValueError('睫片目录已存在，请重试。')
            self._run(None,'atelier13/lash_worker.py',[stage['path'],out],timeout=240)
            self._check(stage)
            result=_read(out/'lashes.json')
            target=out/'Lashes.blend'
            if (not target.is_file() or target.is_symlink() or result.get('verified')is not True
                or result.get('lashGuide')!=settings or result.get('file_sha')!=solver.sha(target) or result.get('face_sha')!=report['all_positions_sha']['Face']
                or any(type(result.get(k))is not int or result[k]<1 for k in ('vertices','quads'))):
                raise ValueError('睫片回读记录不符，请重新载入面部。')
            return dict(stamp=stamp,folder=str(out),file=str(target),lashGuide=copy.deepcopy(settings),
                vertices=result['vertices'],quads=result['quads'],verified=True,file_sha=result['file_sha'],
                face_sha=result['face_sha'],rigged=False,items=['Lashes.blend','lashes.json'],
                **{k:result[k] for k in ('studio','triangles','triEquivalent','blinkTested','localUV') if k in result})
    def export(self,stamp,name=None):
        from .named_export import checkname,workspace,install,default_root,native_card
        with self.lock:
            c=self._live(stamp)
            stage=c['stage'];self._check(c['seed']);self._check(stage)
            name=checkname(name if name is not None else (c.get('label')or 'Base'))
            with workspace(default_root(),name)as (tmp,target):
                out=tmp/'data'
                lod=self._export_native(c,stage,out,target)
                result=install(tmp,target,native_card(out,name))
                result.update(stamp=stamp,bones=stage['report']['bones'],bodyLOD=lod,files=['Akagi_Base.fbx','Akagi_FaceParts.fbx',
                    'Akagi_Combined.fbx','Human89_Character.blend','BodyLOD.blend','Portrait.hx.json','Contour.report.json','export.json','Character.json'])
                return result
    def _export_native(self,c,stage,out,target):
        req=self._id().with_suffix('.json')
        ordinary=c['ordinary'];doc=stage['recipe'];r=stage['report']
        common.atomic_json(req,dict(native_preset=ordinary['native_preset'],extension=ordinary['face53_v09'],
            source_fitId=r['source_fit'],huixiang=doc,huixiang_file_sha=r['file_sha'],huixiang_positions=r['all_positions_sha']))
        self._run(stage['blend'],'native53/export_worker.py',[req,out],timeout=600)
        self._check(stage)
        result=_read(out/'export.json')
        files=['Akagi_Base.fbx','Akagi_FaceParts.fbx','Akagi_Combined.fbx','Human89_Character.blend','BodyLOD.blend']
        if result.get('bones')!=89 or result.get('bones')!=r['bones'] or not all((out/p).is_file() for p in files):raise RuntimeError('导出缺文件或骨架。')
        common.atomic_json(out/'Portrait.hx.json',doc)
        common.atomic_json(out/'Contour.report.json',r)
        result.update(portrait_recipe='Portrait.hx.json',contour_receipt='Contour.report.json',
                      portrait_version=doc['version'],portrait_active=bool(doc['values']),portrait_control_count=len(doc['values']))
        # The worker writes absolute locations. Keep them valid at the final, named location.
        for key,value in list(result.items()):
            if isinstance(value,str)and (value==str(out) or value.startswith(str(out)+str(out.anchor[-1]))):
                result[key]=str(target)+value[len(str(out)):]
        lod=result['bodyLOD']
        common.atomic_json(out/'export.json',result)
        return dict(file=lod['file'],triangles={'Hero':lod['sourceTriangles'],
                    **{tier:row['triangles'] for tier,row in lod['levels'].items()}})
