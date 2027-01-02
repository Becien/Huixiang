"""Independent Human89 paired export in the original assembly layout.

Exports the ACTUAL currently edited baked Blender scene; never regenerates from
slider values or mutates live UVs to obtain a texture. Core is a skinned FBX with
89 adjusted rest bones, face-parts FBX is static rigid geometry, optional
combined FBX is skinned. Uses Blender FBX, not Unity's original serializer.
The deterministic fitId is a Human89 content ID, not Unity Hash128.
"""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[1]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
from pathlib import Path
import hashlib, json, os, tempfile, shutil, subprocess, sys
if __name__=="__main__":sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native53.rig_profile import identify,metadata
from native53.rig_names import ARMATURE,NATIVE_FORMAT,label_armature
import numpy as np
import bpy

CORE=('Body','Face','PointedEars')
PARTS=('Brows','Eye_L','Eye_R','Lashes','DarkCircle','Fangs')

def _json(path,data):
    def cast(a):
        if isinstance(a,np.generic):return a.item()
        if isinstance(a,np.ndarray):return a.tolist()
        raise TypeError(type(a).__name__)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=False,default=cast,allow_nan=False)+'\n',encoding='utf-8')

def _actual(baked,evaluation,visible):
    from . import geometry as G
    scene=baked['scene'];rig=baked['rig'];objects=baked['objects']
    rig_profile=identify(rig,scene)
    if rig_profile!=evaluation['source']['rig_profile'] or set(x.name for x in rig.data.bones)!=set(evaluation['bone_names']):
        raise ValueError('Current adjusted rig differs from selected body profile')
    if any(np.max(abs(np.array(b.matrix_basis)-np.eye(4)))>1e-6 for b in rig.pose.bones):
        raise ValueError('Native paired export needs the actual adjusted rest T-pose; clear animation pose transforms first')
    wm=np.array(rig.matrix_world,dtype=float)
    bones=np.array([wm@np.asarray(rig.data.bones[n].matrix_local) for n in evaluation['bone_names']])
    meshes={}
    for n in visible:
        if n not in objects:raise ValueError('Missing currently edited visible module: '+n)
        o=objects[n];me=o.data
        if me.shape_keys:raise ValueError(f'{n}: current export must be rest-baked (no active shape containers)')
        if any(m.type!='ARMATURE' for m in o.modifiers):raise ValueError(f'{n}: apply unsupported modifiers to the actual rest mesh before export')
        if n=='Face' and baked.get('openHead'):
            from native53 import open_head
            me.calc_loop_triangles()
            open_head.validate([t.vertices[:] for t in me.loop_triangles])
            if len(me.vertices)!=1120 or me.get('hx_open_head')!=open_head.SCHEMA:
                raise ValueError('Unexpected production face')
        elif len(me.vertices)!=len(evaluation['meshes'][n]['rest']):
            raise ValueError(f'{n}: source topology changed; current native export cannot safely reuse original binding/tape data')
        xyz=G.transform_points(G.coords(me.vertices),np.array(o.matrix_world,dtype=float))
        if not np.isfinite(xyz).all():raise ValueError(n+': nonfinite geometry')
        meshes[n]={**evaluation['meshes'][n],'world':xyz}
    # Preserve invisible originals in evaluation structure for tape algorithms;
    # only the actual current visible parts are serialized by the export worker.
    return {**evaluation,'bone_matrices':bones,'meshes':{**evaluation['meshes'],**meshes}}

def _digest_fit(e,baked,visible,extension_state):
    """Assembly identity: actual geometry and skeleton, not colors/reference atlas."""
    from native53.rig_names import fingerprint
    h=hashlib.sha256(b'native89-content-fit-v2\0')
    h.update(fingerprint(e['bone_names']).encode('ascii'))
    h.update(e['source']['rig_data_sha256'].encode())
    h.update(e['source']['source_sha256'].encode())
    h.update(np.ascontiguousarray(e['bone_matrices'],dtype='<f8').tobytes())
    for n in visible:
        h.update(n.encode()+b'\0')
        o=baked['objects'][n];me=o.data
        h.update(np.ascontiguousarray(e['meshes'][n]['world'],dtype='<f8').tobytes())
        loops=np.empty(len(me.loops),np.int32);me.loops.foreach_get('vertex_index',loops);h.update(loops.astype('<i4').tobytes())
        starts=np.empty(len(me.polygons),np.int32);me.polygons.foreach_get('loop_start',starts);h.update(starts.astype('<i4').tobytes())
        # Actual current binding data, not stale source copy.
        for v in me.vertices:
            pairs=sorted((o.vertex_groups[g.group].name,float(g.weight)) for g in v.groups if g.weight>1e-9)
            h.update(json.dumps(pairs,separators=(',',':')).encode()+b'\n')
    return 'AK89-'+h.hexdigest()[:32]

def _unity_bounds(q):
    # Native manifest uses Unity's left-handed +Z-forward frame. FBX stores the
    # compatible model, Blender displays X opposite Unity, -Y forward, +Z up.
    u=np.asarray(q)[:,[0,2,1]]*np.array([-1.,1.,-1.])
    def v(x):return dict(zip('xyz',map(float,x)))
    return v(u.min(0)),v(u.max(0))

def _stage(baked,visible):
    scene=bpy.data.scenes.new('__HX89_ExportStage')
    for k in ('native53_rig_profile','HX_BaseBones','native53_rig_data_sha256'):
        if k in baked['scene']:scene[k]=baked['scene'][k]
    rig=baked['rig'].copy();rig.data=baked['rig'].data.copy();scene.collection.objects.link(rig)
    rig['native53_stage_role']='__RIG__'
    rig.animation_data_clear()
    objects={}
    for name in visible:
        orig=baked['objects'][name]
        o=orig.copy();o.data=orig.data.copy();scene.collection.objects.link(o)
        mw=orig.matrix_world.copy();o.parent=rig;o.matrix_world=mw;o.animation_data_clear()
        o['native53_stage_role']=name;o['native53_role']=name
        o.hide_render=False;o.hide_viewport=False
        for mod in o.modifiers:
            if mod.type=='ARMATURE':mod.object=rig
        if not any(m.type=='ARMATURE' for m in o.modifiers):raise ValueError(name+': missing skin modifier in current baked assembly')
        if o.data.uv_layers:
            # Native UV0 is always the first display map. UV1 (RibMask) is not
            # substituted for the exported iris atlas.
            o.data.uv_layers.active_index=0;o.data.uv_layers[0].active_render=True
        objects[name]=o
    return scene,rig,objects

def _filehash(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

# Retain pre-existing datablocks even if they are orphaned. Only orphan IDs
# created by this export's staging copy can be reclaimed after it finishes.
_STAGING_STORES=('scenes','objects','meshes','armatures','materials','images')
def _staging_snapshot():
    return {key:{x.as_pointer() for x in getattr(bpy.data,key)} for key in _STAGING_STORES}
def _cleanup_stage(snapshot):
    # Include a partially constructed stage if _stage raised before returning.
    for scene in list(bpy.data.scenes):
        if scene.as_pointer() not in snapshot['scenes'] and scene.name.startswith('__HX89_ExportStage'):
            bpy.data.scenes.remove(scene)
    # Remove unused staged children before rig data/materials. More than one
    # dependency pass may be needed because children refer back to a staged rig.
    for _ in range(3):
        for key in _STAGING_STORES[1:]:
            coll=getattr(bpy.data,key)
            for data in list(coll):
                if data.as_pointer() not in snapshot[key] and data.users==0:
                    coll.remove(data)

def export_native(baked,destination,evaluation=None,*,include_combined=True,extension_state=None,source_root=None):
    """Write native assembly to a NEW directory. Returns verified geometry.json.
    baked={'scene','rig','objects','evaluation'} from the native geometry layer,
    with actual currently edited objects after optional extension morphs.
    """
    from . import materials as M,geometry as G
    ev=evaluation or baked.get('evaluation')
    if ev is None:raise ValueError('Native evaluated state metadata is required')
    if ev.get('basis'):raise ValueError('Human89 export requires an evaluated, non-basis character')
    dest=Path(destination).expanduser().resolve()
    if dest.exists():raise FileExistsError('Native export destination already exists: '+str(dest))
    dest.parent.mkdir(parents=True,exist_ok=True)
    plan=M.material_plan(ev['preset'],source_root=source_root,shadow=ev['shape_driver']['shadow'])
    # Match actual optional native toggles from parameter state, while honoring
    # native ExportAction semantics (parts-preview visibility does not disable).
    visible=list(plan['visible'])
    actual=_actual(baked,ev,visible)
    fit=_digest_fit(actual,baked,visible,extension_state)
    previous=bpy.context.window.scene if bpy.context.window else None
    if previous is None:raise RuntimeError('Native FBX export requires a Blender background scene-capable window')
    snapshot=_staging_snapshot()
    stage=None;temp_out=Path(tempfile.mkdtemp(prefix='.hx89-export-',dir=dest.parent))
    try:
        with tempfile.TemporaryDirectory(prefix='hx89-staging-') as td:
            work=Path(td);stage,rig,obj=_stage(baked,visible)
            bpy.context.window.scene=stage;stage.view_layers[0].update()
            bake_path=None;bake_report=None
            if plan['contact_shadow']>0:
                uv,n=M.triangle_uv_normals(obj['Body'])
                bake_path=work/'BodyTone-Baked.png'
                bake_report=M.bake_body_texture(plan['source_root'],uv,n,plan['contact_shadow'],bake_path)
            side=M.write_texture_sidecars(temp_out,plan,body_texture=bake_path)
            mat_report=M.bind_blender_materials(obj,plan,preview=False,export_uv=True,texture_folder=temp_out/'Textures')
            # No caller's objects are renamed; cold process is only given copies.
            stage_path=work/'stage.blend'
            bpy.data.libraries.write(str(stage_path),{stage},path_remap='ABSOLUTE',fake_user=True,compress=True)
            bpy.context.window.scene=previous
            worker_path=Path(__file__).resolve()
            cmd=[bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec',str(stage_path),'--python-exit-code','3','-t','2','-P',str(worker_path),'--','__worker__',str(temp_out),'1' if include_combined else '0']
            r=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',timeout=240,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if r.returncode:raise RuntimeError(f'Human89 cold FBX export failed (exit {r.returncode}):\n'+r.stdout[-8000:])
            report_path=temp_out/'worker-report.json'
            if not report_path.exists():raise RuntimeError('Cold export did not write validation report')
            report=json.loads(report_path.read_text(encoding='utf8'))
            if report.get('bones')!=len(ev['bone_names']) or set(report.get('base_meshes',()))!=set(CORE) or set(report.get('rigid_parts',()))!=set(plan['rigid_parts']):
                raise RuntimeError('Cold export scope mismatch')
            report_path.unlink()
            bmin,bmax=_unity_bounds(actual['meshes']['Body']['world'])
            fmin,fmax=_unity_bounds(actual['meshes']['Face']['world'])
            anchors=[]
            for n in plan['rigid_parts']:
                aa,bb=_unity_bounds(actual['meshes'][n]['world'])
                anchors.append({'slot':n,'parent':'Head','min':aa,'max':bb})
            meta={**metadata(),'format':NATIVE_FORMAT,'producer':'绘相 Human89',
                  'fitIdAlgorithm':'native89-content-fit-v2 / SHA256 truncated 128 bits; not original Unity Hash128',
                  'profile':ev['preset']['profile'],'rig':ARMATURE,'fitId':fit,'units':'meters',
                  'bodyFile':'Akagi_Base.fbx','facePartsFile':'Akagi_FaceParts.fbx',
                  'boneNames':list(ev['bone_names']),'bones':len(ev['bone_names']),'sourceKeys':275,
                  'bodyMin':bmin,'bodyMax':bmax,'faceMin':fmin,'faceMax':fmax,'anchors':anchors,
                  'measurements':baked['measurements'] if baked.get('openHead') else G.measure_geometry(actual),
                  'chestPose':ev.get('chest_pose',{'gain':1.,'limited':False}),
                  'chestWeights':ev.get('chest_weights',{}),
                  'surfaceRevision':ev['source'].get('surface_revision','v1'),'sourceFBX_sha256':ev['source']['source_sha256'],
                  'manifestCoordinates':'Unity native X mirrored from Blender, +Y up, +Z front; FBX has ordinary axes',
                  **side}
            tex_by_name={row['name']:row['texture'] for row in meta['surfaces']}
            meta['textureSlots']=[label+' = '+Path(tex_by_name[label]).stem for row in mat_report['bound_objects'].values() for label in row['materials'] if tex_by_name.get(label)]
            if include_combined:meta['combinedFile']='Akagi_Combined.fbx'
            # Export extension state separately from the original-compatible native preset.
            if extension_state is not None:
                _json(temp_out/'extension_state.json',extension_state);meta['extensionStateFile']='extension_state.json'
            _json(temp_out/'preset.json',ev['preset'])
            pd=temp_out/'Parts';pd.mkdir()
            for n in plan['rigid_parts']:_json(pd/(n+'.json'),dict(fitId=fit,slot=n,kind='rigid',sourceNode=n,anchor='Head'))
            meta['files_sha256']={f:_filehash(temp_out/f) for f in report['files']}
            meta['coldFBXValidation']=report['cold_fbx_validation']
            meta['bodyBake']={k:v for k,v in (bake_report or {}).items() if k!='path'}
            _json(temp_out/'geometry.json',meta)
            # All delivered paths are relative and portable. Textures embedded by
            # FBX writer and the original-shaped explicit PNG folder are retained.
            if dest.exists():raise FileExistsError(dest)
            os.rename(temp_out,dest)
            return {**meta,'directory':str(dest),'verification':report}
    finally:
        if bpy.context.window and previous:bpy.context.window.scene=previous
        _cleanup_stage(snapshot)
        if temp_out.exists():shutil.rmtree(temp_out)

def _worker(folder,combined):
    """Executed only by cold Blender on isolated stage.blend."""
    folder=Path(folder)
    stage=next(s for s in bpy.data.scenes if s.name.startswith('__HX89_ExportStage'))
    bpy.context.window.scene=stage
    roles={o.get('native53_stage_role'):o for o in stage.objects if o.get('native53_stage_role')}
    if '__RIG__' not in roles:raise RuntimeError('Missing staged native rig')
    rig=roles.pop('__RIG__')
    rig_profile=identify(rig,stage)
    if not all(n in roles for n in CORE):raise RuntimeError('Malformed staging assembly')
    # This process contains only staging copies, so assigning strict FBX source
    # node names cannot alter the caller's original objects.
    all_stage=[rig]+list(roles.values())
    for i,o in enumerate(all_stage):o.name=f'__HX89Temp{i}'
    label_armature(rig)
    for n,o in roles.items():
        o.name=n
        if o.name!=n:raise RuntimeError('Cold source node name collision: '+n)
        o.hide_set(False);o.hide_viewport=False;o.hide_render=False
    # Normalize all actual exported material IDs to original labels inside
    # the isolated copy. Blender's prior source material IDs may have forced
    # '.001' names. Native Linux FBX writes literal RGB tint (not transformed
    # linear values) in the Phong DiffuseColor property.
    actual_materials={slot.material for o in roles.values() for slot in o.material_slots if slot.material}
    bylabel={}
    for mat in actual_materials:
        label=mat.get('native53_source_name')
        if not label:raise RuntimeError('Native export material label missing')
        if label in bylabel and bylabel[label]!=mat:raise RuntimeError('Ambiguous export material '+label)
        bylabel[label]=mat
    for i,mat in enumerate(list(bpy.data.materials)):mat.name=f'__HX89MaterialTemp{i}'
    for label,mat in bylabel.items():
        mat.name=label
        tint=mat.get('native53_export_tint_srgb')
        if tint is not None:
            mat.diffuse_color=(*tint,1.)
            if mat.use_nodes:
                for node in mat.node_tree.nodes:
                    if node.type=='BSDF_PRINCIPLED':node.inputs['Base Color'].default_value=(*tint,1.)
    partnames=[n for n in PARTS if n in roles]
    def save(name,objs,with_rig):
        bpy.ops.object.select_all(action='DESELECT')
        select=([rig] if with_rig else [])+[roles[n] for n in objs]
        for o in select:o.select_set(True)
        bpy.context.view_layer.objects.active=rig if with_rig else select[0]
        scene=bpy.context.scene
        result=bpy.ops.export_scene.fbx(filepath=str(folder/name),use_selection=True,
            object_types={'MESH','ARMATURE'} if with_rig else {'MESH'},
            add_leaf_bones=False,bake_anim=False,use_mesh_modifiers=False,
            apply_unit_scale=True,axis_forward='-Z',axis_up='Y',path_mode='COPY',
            embed_textures=True,mesh_smooth_type='FACE',use_custom_props=False)
        if 'FINISHED' not in result or not (folder/name).is_file():raise RuntimeError('Failed native FBX '+name)
    save('Akagi_Base.fbx',CORE,True);files=['Akagi_Base.fbx']
    if combined:
        save('Akagi_Combined.fbx',list(CORE)+partnames,True);files.append('Akagi_Combined.fbx')
    # Rigid face pieces have current model-space transforms and exact UVs but
    # no armature or skin clusters, just as original Unity separated export.
    for n in partnames:
        o=roles[n];mw=o.matrix_world.copy()
        for m in list(o.modifiers):o.modifiers.remove(m)
        o.vertex_groups.clear();o.parent=None;o.matrix_world=mw
    bpy.context.view_layer.update()
    save('Akagi_FaceParts.fbx',partnames,False);files.append('Akagi_FaceParts.fbx')
    # Parse actual written FBX structures rather than reporting success solely
    # from operator result. Confirm correct node names, skin scope, zero shape
    # channels, original material names/literal tints and embedded PNG payloads.
    from io_scene_fbx.parse_fbx import parse
    cold={}
    for file in files:
        root,v=parse(str(folder/file));elements=next(x for x in root.elems if x.id==b'Objects')
        names=lambda typ:sorted(x.props[1].split(b'\0')[0].decode() for x in elements.elems if x.id==b'Model' and x.props[-1]==typ)
        deform=[x.props[-1] for x in elements.elems if x.id==b'Deformer']
        expected=list(CORE) if file=='Akagi_Base.fbx' else partnames if file=='Akagi_FaceParts.fbx' else list(CORE)+partnames
        bones_expected=[] if file=='Akagi_FaceParts.fbx' else sorted(b.name for b in rig.data.bones)
        if names(b'Mesh')!=sorted(expected) or names(b'LimbNode')!=bones_expected:raise RuntimeError(file+': native mesh/skeleton node mismatch')
        if any(x in (b'BlendShape',b'BlendShapeChannel') for x in deform):raise RuntimeError(file+': exported shape keys were not baked')
        if (file=='Akagi_FaceParts.fbx' and deform) or (file!='Akagi_FaceParts.fbx' and deform.count(b'Skin')!=len(expected)):
            raise RuntimeError(file+': invalid rigid/skinned assembly')
        mats={}
        for x in elements.elems:
            if x.id!=b'Material':continue
            n=x.props[1].split(b'\0')[0].decode();q=next(el for el in x.elems if el.id==b'Properties70')
            tint=next(el.props[-3:] for el in q.elems if el.props[0]==b'DiffuseColor')
            if n not in bylabel:raise RuntimeError(file+': material name changed '+n)
            want=list(bylabel[n]['native53_export_tint_srgb'])
            err=float(np.max(np.abs(np.asarray(tint)-want)))
            if err>2e-6:raise RuntimeError(file+': material tint changed '+n)
            mats[n]={'literal_diffuse':tint,'max_tint_difference':err}
        payloads=[{'name':x.props[1].split(b'\0')[0].decode(),
                   'embedded_bytes':len(next((a.props[0] for a in x.elems if a.id==b'Content'),b''))}
                  for x in elements.elems if x.id==b'Video']
        if not payloads or any(x['embedded_bytes']==0 for x in payloads):raise RuntimeError(file+': requested FBX textures not embedded')
        # Read actual serialized joint parent edges and every positive cluster
        # per mesh. Zero-weight clusters are legal; unknown influences are not.
        skin_summary={}
        if file!='Akagi_FaceParts.fbx':
            from collections import defaultdict
            ids={x.props[0]:x for x in elements.elems};children=defaultdict(list);parents=defaultdict(list)
            con=next(x for x in root.elems if x.id==b'Connections')
            for x in con.elems:
                if x.props[0]==b'OO':children[x.props[2]].append(x.props[1]);parents[x.props[1]].append(x.props[2])
            label=lambda x:x.props[1].split(b'\0')[0].decode()
            typ=lambda x,t,kind:x.id==t and x.props[-1]==kind
            actual_parents={}
            for i,x in ids.items():
                if not typ(x,b'Model',b'LimbNode'):continue
                joint_parent=[label(ids[j]) for j in parents[i] if j in ids and typ(ids[j],b'Model',b'LimbNode')]
                if len(joint_parent)>1:raise RuntimeError(file+': multiple bone parents')
                actual_parents[label(x)]=joint_parent[0] if joint_parent else None
            from native53.rig_profile import contract
            if actual_parents!=contract(rig_profile)['boneParents']:raise RuntimeError(file+': exported joint hierarchy changed')
            prop=lambda x,k:next((a.props[0] for a in x.elems if a.id==k),[])
            for i,x in ids.items():
                if not typ(x,b'Geometry',b'Mesh'):continue
                n=len(prop(x,b'Vertices'))//3;tot=np.zeros(n);counts=np.zeros(n,np.int32);groups=set()
                skins=[j for j in children[i] if j in ids and typ(ids[j],b'Deformer',b'Skin')]
                if len(skins)!=1:raise RuntimeError(file+': invalid mesh skin count')
                for ci in children[skins[0]]:
                    if ci not in ids or not typ(ids[ci],b'Deformer',b'Cluster'):continue
                    cl=ids[ci];bind=[label(ids[j]) for j in children[ci] if j in ids and typ(ids[j],b'Model',b'LimbNode')]
                    if len(bind)!=1 or bind[0] not in actual_parents or bind[0] in groups:raise RuntimeError(file+': invalid/duplicate skin joint')
                    groups.add(bind[0])
                    vi=np.asarray(prop(cl,b'Indexes'),np.int32);w=np.asarray(prop(cl,b'Weights'),float)
                    if len(vi)!=len(w) or np.any(vi<0) or np.any(vi>=n) or len(np.unique(vi))!=len(vi) or not np.isfinite(w).all() or np.any(w<0):raise RuntimeError(file+': invalid skin cluster')
                    np.add.at(tot,vi,w);np.add.at(counts,vi,w>0)
                error=float(np.max(np.abs(tot-1.)))
                if np.any(counts<1) or np.any(counts>4) or error>2e-6:raise RuntimeError(file+': unnormalized or unsupported skin count')
                skin_summary[label(x)]=dict(vertices=n,maxInfluences=int(counts.max()),maxWeightSumError=error,
                    influenceHistogram={str(k):int(np.count_nonzero(counts==k)) for k in range(1,5)})
        cold[file]={'bones':len(names(b'LimbNode')),'meshes':names(b'Mesh'),'shape_channels':0,
                    'skin_deformers':deform.count(b'Skin'),'skin':skin_summary,'materials':mats,'embedded_images':payloads}
    _json(folder/'worker-report.json',dict(bones=len(rig.data.bones),base_meshes=list(CORE),rigid_parts=partnames,files=files,
        cold_fbx_validation=cold,producer='Huixiang Human89 / Blender'))

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    if len(args)==3 and args[0]=='__worker__':_worker(args[1],args[2]=='1')
    else:raise SystemExit('Use native53.export.export_native()')
