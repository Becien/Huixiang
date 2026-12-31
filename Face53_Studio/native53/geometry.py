"""Original Human53 native indexed geometry and deterministic CPU deformation.

The source FBX is NOT the evaluated runtime export; its original native UV loops,
position blendshapes, raw normal deltas and original bind rig are preserved. All
public coordinate arrays use metres, X lateral, -Y anterior, +Z superior.
Only imported Blender objects inside newly created private scenes are created.
No code writes the original FBX, source assets, caller's scene or old projects.
"""
from pathlib import Path
from collections import defaultdict
import hashlib, math, json, copy, re
import numpy as np
# Pure position replay is also used by the non-Blender manual preview.
try:
    import bpy
    from mathutils import Matrix, Vector
except ModuleNotFoundError as e:
    if e.name!='bpy':raise
    bpy=Matrix=Vector=None

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_FBX=ROOT/'assets/native_source/Art/Akagi_Customizable.fbx'
DEFAULT_PROFILE=ROOT/'assets/native_source/profile.json'
FOOT_PLANE=0.05343373
MESH_NAMES=('Body','Face','PointedEars','Eye_L','Eye_R','Brows','Lashes','DarkCircle','Fangs')

def coords(data, field='co'):
    a=np.empty(len(data)*3,np.float32);data.foreach_get(field,a)
    return a.reshape((-1,3))

def transform_points(q,m):
    return np.asarray(q)@m[:3,:3].T+m[:3,3]

def _import_scene(filepath,name):
    scene=bpy.data.scenes.new(name)
    before=set(bpy.data.objects)
    window=bpy.context.window
    previous=window.scene if window else None
    try:
        if window is None:raise RuntimeError('Blender FBX import requires a scene-capable background window')
        # FBX importer internally uses global context for edit-bone mode; a mere
        # temp_override on an inactive scene does not suffice. Restore the
        # caller's scene even if the import raises.
        window.scene=scene
        r=bpy.ops.import_scene.fbx(filepath=str(filepath),use_custom_normals=True)
        if 'FINISHED' not in r:raise RuntimeError('Source FBX import did not finish')
        objs={o.name:o for o in scene.objects}
        # Importer can append .001 when the caller already has identical names.
        # Never bind to the caller's objects; use the data element name where
        # available, then strip only Blender's numeric collision suffix.
        import re
        mapped={}
        for o in scene.objects:
            k=re.sub(r'\.\d{3}$','',o.name)
            if k in mapped:raise RuntimeError(f'Ambiguous source node: {k}')
            mapped[k]=o
        return scene,mapped
    except Exception:
        if window and previous:window.scene=previous
        bpy.data.scenes.remove(scene)
        for o in (set(bpy.data.objects)-before):
            bpy.data.objects.remove(o,do_unlink=True)
        raise
    finally:
        if window and previous:window.scene=previous

def _raw_fbx(filepath):
    """Independent native FBX shape index/normal parsing.
    Use Blender's native FBX parser, not a Unity runtime or decompiler."""
    from io_scene_fbx import parse_fbx
    top,version=parse_fbx.parse(str(filepath))
    objs=next(e for e in top.elems if e.id==b'Objects')
    cc=next(e for e in top.elems if e.id==b'Connections')
    by_id={e.props[0]:e for e in objs.elems};anc=defaultdict(list);children=defaultdict(list)
    for c in cc.elems:
        if c.props[0]==b'OO':
            anc[c.props[1]].append(c.props[2]);children[c.props[2]].append(c.props[1])
    typ=lambda e:(e.id,e.props[-1])
    name=lambda e:e.props[1].split(b'\0')[0].decode('utf-8')
    get=lambda e,k:next(x.props[0] for x in e.elems if x.id==k)
    out={}
    for e in objs.elems:
        if typ(e)==(b'Geometry',b'Mesh'):
            q=np.asarray(get(e,b'Vertices'),dtype=np.float32).reshape(-1,3)
            # FBX material slot order is defined by the original Material->Model
            # OO connections, independent of Blender's process-global ID naming.
            models=[by_id[i] for i in anc[e.props[0]] if i in by_id and typ(by_id[i])==(b'Model',b'Mesh')]
            if len(models)!=1 or name(models[0])!=name(e):
                raise ValueError('Unexpected native mesh/model material linkage: '+name(e))
            materials=[name(by_id[i]) for i in children[models[0].props[0]]
                       if i in by_id and by_id[i].id==b'Material']
            if not materials or len(set(materials))!=len(materials):
                raise ValueError('Invalid original material slot inventory: '+name(e))
            layer=next(x for x in e.elems if x.id==b'LayerElementMaterial')
            mapping=get(layer,b'MappingInformationType');reference=get(layer,b'ReferenceInformationType')
            mids=np.asarray(get(layer,b'Materials'),dtype=np.int32)
            if reference!=b'IndexToDirect' or mapping not in (b'AllSame',b'ByPolygon'):
                raise ValueError('Unsupported native material layer mapping: '+name(e))
            count=int(np.count_nonzero(np.asarray(get(e,b'PolygonVertexIndex'))<0))
            if mapping==b'AllSame':
                if len(mids)!=1:raise ValueError('Invalid AllSame layer: '+name(e))
                mids=np.full(count,int(mids[0]),dtype=np.int32)
            if len(mids)!=count or np.any(mids<0) or np.any(mids>=len(materials)):
                raise ValueError('Invalid original per-polygon material assignment: '+name(e))
            out[name(e)]={'rest':q,'shape':{},'normals':{},'materials':materials,'polygon_material':mids}
    for e in objs.elems:
        if typ(e)!=(b'Geometry',b'Shape'):continue
        parent=[by_id[j] for j in anc[e.props[0]] if j in by_id and typ(by_id[j])==(b'Deformer',b'BlendShapeChannel')]
        if len(parent)!=1:raise ValueError('Noncanonical blendshape channel')
        parent=parent[0]
        b=[by_id[j] for j in anc[parent.props[0]] if j in by_id and typ(by_id[j])==(b'Deformer',b'BlendShape')]
        if len(b)!=1:raise ValueError('Noncanonical blendshape deformer')
        g=[by_id[j] for j in anc[b[0].props[0]] if j in by_id and typ(by_id[j])==(b'Geometry',b'Mesh')]
        if len(g)!=1:raise ValueError('Noncanonical shape-to-geometry link')
        m=out[name(g[0])];k=name(e)
        ids=np.asarray(get(e,b'Indexes'),np.int32)
        w=np.asarray(get(parent,b'FullWeights'))
        if not np.all(w==100):raise ValueError(f'Unexpected native shape frame(s): {name(g[0])}/{k}')
        for kind,fbname in [('shape',b'Vertices'),('normals',b'Normals')]:
            d=np.zeros_like(m['rest']);d[ids]=np.asarray(get(e,fbname),dtype=np.float32).reshape(-1,3)
            m[kind][k]=d
    return out

def _mesh_data(o,name,bidx,raw):
    me=o.data;sk=me.shape_keys
    if sk is None or not sk.use_relative:raise ValueError(f'{name}: source relative shape keys absent')
    rest=coords(sk.key_blocks['Basis'].data)
    if not np.array_equal(rest,raw['rest']):raise RuntimeError(f'{name}: FBX control point import order changed')
    deltas={}
    for key in list(sk.key_blocks)[1:]:
        if key.relative_key.name!='Basis':raise RuntimeError(f'{name}/{key.name}: non-Basis reference')
        delta=coords(key.data)-rest
        if not np.array_equal(delta,raw['shape'][key.name]):raise RuntimeError(f'{name}/{key.name}: indexed native shape mismatch')
        deltas[key.name]=raw['shape'][key.name]
    if set(deltas)!=set(raw['shape']):raise RuntimeError('Imported shape-channel names mismatch')
    index=np.zeros((len(rest),4),np.int32);weights=np.zeros((len(rest),4),np.float64)
    groups=[g.name for g in o.vertex_groups]
    for v in me.vertices:
        valid=[(bidx[groups[g.group]],float(g.weight)) for g in v.groups if g.weight>1.e-8 and groups[g.group] in bidx]
        valid=sorted(valid,key=lambda pair:(-pair[1],pair[0]))[:4]
        total=sum(w for i,w in valid)
        if total<1.e-8:raise ValueError(f'{name}: unweighted original vertex {v.index}')
        for j,(i,w) in enumerate(valid):
            index[v.index,j]=i;weights[v.index,j]=w/total
    me.calc_loop_triangles()
    tri=np.array([p.vertices[:] for p in me.loop_triangles],np.int32)
    tm=np.array([p.material_index for p in me.loop_triangles],np.int32)
    tl=np.array([p.loops[:] for p in me.loop_triangles],np.int32)
    # Assert that the actual cold-imported slot and every polygon's slot index
    # agree with the raw FBX. Blender may append a numeric collision suffix if
    # a different live scene already contains the same original material name.
    # Accept *only* such a suffix on the exact source identity; never infer
    # identities by chopping arbitrary labels or searching bpy.data.materials.
    imported_names=[slot.material.name if slot.material else '' for slot in o.material_slots]
    matnames=list(raw['materials'])
    if len(imported_names)!=len(matnames) or any(actual!=expected and
            re.fullmatch(re.escape(expected)+r'\.\d{3,}',actual) is None
            for actual,expected in zip(imported_names,matnames)):
        raise RuntimeError(f'{name}: source FBX material identities mismatch: expected {matnames}, got {imported_names}')
    imported_poly=np.empty(len(me.polygons),np.int32);me.polygons.foreach_get('material_index',imported_poly)
    if not np.array_equal(imported_poly,raw['polygon_material']):
        raise RuntimeError(f'{name}: imported face material assignment differs from original FBX')
    lv=np.empty(len(me.loops),np.int32);me.loops.foreach_get('vertex_index',lv)
    corners=coords(me.corner_normals,'vector')
    normals=np.zeros_like(rest,dtype=np.float64)
    np.add.at(normals,lv,corners)
    mag=np.linalg.norm(normals,axis=1);normals/=np.maximum(mag[:,None],1e-12)
    if np.any(mag<1e-12):
        mask=mag<1e-12
        normals[mask]=coords(me.vertices,'normal')[mask]
    # Corner normals remain exact and can represent original split normals; this
    # vertex mean is a separate convenient surface audit representation.
    uvs={}
    for uv in me.uv_layers:
        buf=np.empty(len(me.loops)*2,np.float32);uv.data.foreach_get('uv',buf);uvs[uv.name]=buf.reshape(-1,2)
    return dict(name=name,object=o,rest=rest.astype(np.float64),deltas=deltas,raw_normal_deltas=raw['normals'],
                triangles=tri,triangle_material=tm,triangle_loops=tl,triangles_by_material={i:tri[tm==i] for i in np.unique(tm)},
                materials=matnames,imported_material_names=imported_names,loop_vertices=lv,uvs=uvs,normals=normals,corner_normals=corners,
                bone_indices=index,bone_weights=weights,object_matrix=np.asarray(o.matrix_world,dtype=float))

def load_source(filepath=DEFAULT_FBX, profile_path=DEFAULT_PROFILE, rig_profile=None, *, surface_revision='current'):
    """Load source into a private scene. Returns original data/geometry; no global cache."""
    filepath=Path(filepath).resolve();profile_path=Path(profile_path).resolve()
    if not filepath.is_file() or not profile_path.is_file():raise FileNotFoundError('Missing authorized native source FBX/profile')
    profile=json.loads(profile_path.read_text(encoding='utf-8-sig'))
    raw=_raw_fbx(filepath)
    scene,objects=_import_scene(filepath,'__Native53_Source')
    rig=objects.get('AkagiRig')
    if not rig or rig.type!='ARMATURE':raise ValueError('Missing original AkagiRig')
    bs=list(rig.data.bones);names=[b.name for b in bs];idx={n:i for i,n in enumerate(names)}
    if len(names)!=53 or names[0]!='Global' or set(raw)!=set(MESH_NAMES):raise ValueError('Unexpected native source scope')
    parents=np.array([idx[b.parent.name] if b.parent else -1 for b in bs],np.int32)
    if any(i<=parents[i] for i in range(len(bs))):raise RuntimeError('Rig traversal not parent-first')
    wrig=np.asarray(rig.matrix_world,dtype=np.float64)
    world=np.array([wrig@np.asarray(b.matrix_local,dtype=np.float64) for b in bs])
    locals_=np.array([world[i] if p<0 else np.linalg.solve(world[p],world[i]) for i,p in enumerate(parents)])
    meshes={n:_mesh_data(objects[n],n,idx,raw[n]) for n in MESH_NAMES}
    pairs={(n,k) for n,o in meshes.items() for k in o['deltas']}
    if pairs!={(x['mesh'],x['key']) for x in profile['shapes']} or len(pairs)!=275:
        raise ValueError('Native 275-binding profile/source mismatch')
    source=dict(scene=scene,rig=rig,meshes=meshes,bone_names=names,bone_index=idx,parent_indices=parents,
                bind_world=world,bind_local=locals_,bind_inv=np.linalg.inv(world),profile=profile,
                source_fbx=str(filepath),source_sha256=hashlib.sha256(filepath.read_bytes()).hexdigest(),
                source_profile=str(profile_path),source_profile_sha256=hashlib.sha256(profile_path.read_bytes()).hexdigest())
    from .rig_profile import activate_source,selected
    source=activate_source(source,selected(rig_profile))
    if surface_revision=='current':
        from .body_topology import VERSION,migrate
        source['meshes']['Body']=migrate(source['meshes']['Body'])
        source['surface_revision']=VERSION
    elif surface_revision!='legacy':raise ValueError('Unknown surface revision')
    return source

def _len(value):return (float(value)-50.)*.02*(.4 if value>=50 else .2)
def _shoulder(v):
    w=(v['CustomizeShoulder']-50)*.02
    a=np.clip((v['CustomizeArm']-50)*.02,0,1)
    c=np.clip((v['CustomizeUpperBody2']-50)*.02,0,1)
    return w if w>=0 else w*(1+w*(.26+.09*a+.10*c))
def bone_driver(source,preset,basis=False):
    """Exact rest-relative replay of original BoneDriver C# in canonical model
    axes: native Y-up (Unity) mapped to Blender Z-up, native right to X.
    Parent basis is inferred from original imported FBX axis transforms, not
    guessed orientation from bone tail positions."""
    if source.get('rig_profile')=='human89':
        from .rig_profile import fit_extra_joints
        legacy={**source,'rig_profile':'human53','bone_names':source['bone_names'][:53]}
        for key in ('bind_world','bind_local','bind_inv','parent_indices'):
            legacy[key]=source[key][:53]
        return fit_extra_joints(source,bone_driver(legacy,preset,basis),basis=basis)
    v=preset['values'];limb=preset['limb'];idx=source['bone_index']
    W=source['bind_world'];P=source['parent_indices'];L=source['bind_local'].copy()
    profile=source['profile'];N=source['bone_names']
    if basis:return dict(bone_matrices=W.copy(),bone_local=L,model_matrix=np.eye(4),height_scale=1.,head_scale=1.)
    scale=float(v['CustomizeHeight'])/160.
    model=np.eye(4);model[:3,:3]*=scale;model[2,3]=FOOT_PLANE*(1-scale)
    if v['CustomizeAdjustHeight']:
        f=1.-.1*(min((v['CustomizeHeight']-120.)/40.,1.25)-1.)
    else:f=1.+.2*(float(v['CustomizeHead'])/50.-1.)
    L[idx['Head'],:3,:3]*=f
    z=lambda nm:W[idx[nm],2,3]
    foot,knee,hip,spine,mid,neck=map(z,('LeftFoot','LeftLeg','LeftUpLeg','Spine','Spine1','Neck'))
    if not foot<knee<hip<spine<mid<neck:raise ValueError('Native Akagi rig orientation mismatch')
    def portions(y):
        return np.array([np.clip(y-foot,0,knee-foot),np.clip(y-knee,0,hip-knee),
                         np.clip(y-spine,0,mid-spine),np.clip(y-mid,0,neck-mid)])
    def child(i,n):
        target=idx[n]
        while i>=0:
            if i==target:return True
            i=P[i]
        return False
    diff=np.array([_len(v[n]) for n in ('CustomizeLowerLegLength','CustomizeThighsLength','CustomizeUpperBodyLength','CustomizeUpperBodyLength2')])
    arm_set={'LeftForeArm','RightForeArm','LeftHand','RightHand'}
    for i,n in enumerate(N):
        parent=P[i]
        if n=='Global' or child(i,'Head'):continue
        arm=n in arm_set
        if not arm and any(n!=a and child(i,a) for a in ('LeftArm','RightArm','LeftFoot','RightFoot')):continue
        d=portions(W[i,2,3])-portions(W[parent,2,3])
        if n=='Hips':d=np.array([knee-foot,hip-knee,0.,0.])
        elif child(i,'LeftUpLeg') or child(i,'RightUpLeg'):d[2:]=0
        else:d[:2]=0
        # Convert global displacement directions into true parent coordinates.
        # A parent rotation reparameterization cancels in recursive world output.
        inv=np.linalg.inv(W[parent,:3,:3]);up=inv@np.array([0.,0.,1.]);across=inv@np.array([1.,0.,0.])
        local=source['bind_local'][i,:3,3].copy()
        target=local+up*float(np.dot(diff,d))
        side=1. if W[i,0,3]>=0 else -1.
        if arm:target=local*(1.+.004*(limb['ArmLength']-50.))
        elif n=='Neck':target+=up*((v['CustomizeNeck']-50.)*profile['neckPerUnit'])
        elif n in ('LeftArm','RightArm'):target+=across*(50.*side*_shoulder(v)*profile['shoulderPerUnit'])
        elif n in ('LeftUpLeg','RightUpLeg'):target+=across*(side*(v['CustomizeLegInterval']-50.)*profile['legGapPerUnit'])
        L[i,:3,3]=target
    world=np.empty_like(W)
    for i,p in enumerate(P):
        world[i]=model@L[i] if p<0 else world[p]@L[i]
    return dict(bone_matrices=world,bone_local=L,model_matrix=model,height_scale=scale,head_scale=f)

def blend_positions(mesh,weights,preset=None):
    """Single native 100%-frame key; percent extrapolation is intentionally NOT clipped."""
    q=mesh['rest'].copy()
    local=mesh['name']=='Body' and 'round_rings' in mesh
    deferred={}
    for key,value in weights.items():
        if not value:continue
        if key not in mesh['deltas']:raise ValueError(f"Unknown native key {mesh['name']}/{key}")
        if local and key in ('CK_Detail_Big','CK_Detail_Small'):
            deferred[key]=value
        else:q+=float(value)/100.*mesh['deltas'][key]
    if mesh['name']=='Body' and preset is not None:
        from .chest_width import apply
        q=apply(mesh,q,preset)
    if local:
        from .body_topology import round_positions
        q=round_positions(mesh,q)
        for key,value in deferred.items():q+=float(value)/100.*mesh['deltas'][key]
    return q

def skin_points(source,mesh,pre,pose):
    """CPU linear skinning, max four normalized original nonzero influences."""
    p=transform_points(pre,mesh['object_matrix'])
    matrices=pose['bone_matrices']@source['bind_inv']
    q=np.zeros_like(p)
    for j in range(4):
        id_=mesh.get('legacy_bone_indices',mesh['bone_indices'])[:,j];w=mesh.get('legacy_bone_weights',mesh['bone_weights'])[:,j]
        mt=matrices[id_]
        q+=(np.einsum('nij,nj->ni',mt[:,:3,:3],p)+mt[:,:3,3])*w[:,None]
    return q

def evaluate_geometry(source,preset,*,basis=False,expression_small_iris=0.,shape_result=None,brow_weights=None):
    """Return native pre-skin/world positions and original topology/material metadata.
    brow_weights accepts optional logical name->percentage overrides from the
    native BrowContact solver; it is not silently fabricated here.
    """
    from .state import validate_preset
    preset=validate_preset(preset)
    if shape_result is None:
        from .shape_driver import evaluate
        shape_result=evaluate(preset,expression_small_iris=expression_small_iris,basis=basis)
    shape_result=copy.deepcopy(shape_result)
    if not basis and brow_weights is None:
        from .contact import BrowContact, apply_brow_contact
        if 'brow_contact' not in source:
            meshes=source['meshes']
            source['brow_contact']=BrowContact({n:d['rest'] for n,d in meshes.items()},
                 {n:[(d['materials'][i],t) for i,t in sorted(d['triangles_by_material'].items())] for n,d in meshes.items()},
                 {n:d['deltas'] for n,d in meshes.items()})
        apply_brow_contact(source['brow_contact'],shape_result)
    rows={n:dict(x) for n,x in shape_result['mesh_weights'].items()}
    if brow_weights is not None:
        for k,val in brow_weights.items():
            k=k if k.startswith('CK_') else 'CK_'+k
            if k not in source['meshes']['Brows']['deltas']:raise ValueError('Unexpected brow override '+k)
            rows['Brows'][k]=float(val)
    from .contact import SurfaceNormals
    if 'body_surface_normals' not in source:
        d=source['meshes']['Body']
        source['body_surface_normals']=SurfaceNormals(d['rest'],d['normals'],d['triangles'])
    from .chest_weights import apply as apply_chest_weights
    source=apply_chest_weights(source,50 if basis else preset['values']['CustomizeBoobs'])
    pose=bone_driver(source,preset,basis=basis)
    result={}
    for n,d in source['meshes'].items():
        ws=rows.get(n,{})
        pre=blend_positions(d,ws,None if basis else preset)
        q=skin_points(source,d,pre,pose)
        if not np.isfinite(q).all():raise ValueError('Native position calculation produced nonfinite value')
        enabled=True
        if n=='DarkCircle':enabled=bool(preset['values']['CustomizeEyeDark']) and not basis
        if n=='Fangs':enabled=bool(preset['values']['CustomizeYaeba']) and not basis
        result[n]={**d,'pre_skin':pre,'world':q,'weights_percent':ws,'visible':enabled}
    from .chest_pose import compose,maximum_detail
    detail=np.zeros_like(result['Body']['world']) if basis else maximum_detail(source,preset,pose)
    core=result['Body']['world']-detail*(0. if basis else preset['values']['CustomizeNipple']/100.)
    if source.get('rig_profile')=='human89':
        from .rig_profile import fit_extra_joints
        pose=fit_extra_joints(source,pose,core,basis)
    pose,result['Body']['world']=compose(source,preset,pose,core,basis,detail=detail)
    d=result['Body'];side=source['body_surface_normals']
    corrected,diag=side.evaluate_corner_normals(d['world'],d['loop_vertices'],d['corner_normals'],return_diagnostics=True)
    d['corrected_corner_normals']=corrected;d['surface_normals_diagnostics']=diag
    return dict(meshes=result,bone_names=source['bone_names'],source=source,shape_driver=shape_result,
                **pose,basis=basis,preset=preset,chest_weights=source['chest_weights_report'])

def blend_normals(mesh,weights):
    """Original authored raw normal deltas onto each native source corner.
    Original normal seams remain separate; caller can substitute audited live
    SurfaceNormals for Body (as Human53 does). Does not claim Unity shader parity.
    """
    delta=np.zeros_like(mesh['normals'])
    for k,v in weights.items():
        if v:delta+=float(v)/100.*mesh['raw_normal_deltas'][k]
    return mesh['corner_normals'].astype(np.float64)+delta[mesh['loop_vertices']]

def skin_normals(source,mesh,normals,pose,corner=True):
    """CPU normal transform for the baked display; preserve source corner seams.
    The evaluated position parity is independently verified. This numerical
    normal replay requires separate runtime/custom Body normal validation.
    """
    if corner:
        vi=mesh['loop_vertices'];nm=np.asarray(normals)
        if len(nm)==len(mesh['rest']):nm=nm[vi]
        if len(nm)!=len(vi):raise ValueError('Invalid corner normal length')
    else:
        vi=np.arange(len(mesh['rest']));nm=np.asarray(normals)
        if len(nm)!=len(vi):raise ValueError('Invalid vertex normal length')
    mm=pose['bone_matrices']@source['bind_inv']
    raw=np.linalg.inv(mesh['object_matrix'][:3,:3]).T
    start=nm@raw.T
    # Per-bone inverse transpose then weighted; normalization is after accumulation.
    nmats=np.linalg.inv(mm[:,:3,:3]).transpose(0,2,1)
    out=np.zeros_like(start)
    for j in range(4):
        idx=mesh.get('legacy_bone_indices',mesh['bone_indices'])[vi,j];ww=mesh.get('legacy_bone_weights',mesh['bone_weights'])[vi,j]
        out+=np.einsum('nij,nj->ni',nmats[idx],start)*ww[:,None]
    norm=np.linalg.norm(out,axis=1)
    good=norm>1e-12
    out[good]/=norm[good,None]
    out[~good]=np.array([0.,0.,1.])
    return out

def build_baked_scene(evaluation,scene_name='Native53 Evaluated',normal_overrides=None):
    """Create a NEW Blender scene with 53 adjusted rest joints and baked shape.
    Mesh positions already contain native shape+skin deformation; *rebinding* to
    new edit-bone rest matrices prevents a second skin pass in the neutral frame.
    All nonzero original skin indices/weights and UV/polygon ordering are copied.
    Returns {'scene','rig','objects'}; leaves caller's scene active.
    """
    source=evaluation['source'];world=evaluation['bone_matrices'];P=source['parent_indices']
    scene=bpy.data.scenes.new(scene_name)
    scene['native53_source_sha256']=source['source_sha256']
    scene['native53_native_preset_json']=json.dumps(evaluation['preset'],ensure_ascii=False,sort_keys=True)
    scene['native53_native_baked']=True
    scene['native53_chest_pose_json']=json.dumps(evaluation.get('chest_pose',{'gain':1.,'limited':False}),sort_keys=True)
    scene['native53_chest_weights_json']=json.dumps(evaluation.get('chest_weights',{}),sort_keys=True)
    scene['native53_rig_profile']=source['rig_profile']
    scene['HX_BaseBones']=json.dumps(source['bone_names'],separators=(',',':'))
    if source['rig_profile']=='human89':scene['native53_rig_data_sha256']=source['rig_data_sha256']
    created=[]
    win=bpy.context.window;prev=win.scene if win else None
    if win is None:raise RuntimeError('Need a Blender background scene-capable window')
    try:
        win.scene=scene
        arm=bpy.data.armatures.new('Akagi'+str(len(source['bone_names']))+' Evaluated Rig');rig=bpy.data.objects.new('AkagiRig',arm);scene.collection.objects.link(rig);created.append(rig)
        scene.view_layers[0].objects.active=rig;rig.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        edit={}
        for i,n in enumerate(source['bone_names']):
            m=world[i]
            # Rest matrix is rigid orientation + physical head/tail. The uniform
            # root/head scale has ALREADY been applied to source vertices and joint
            # positions. Strip column scales before authoring the new bind pose.
            a=m[:3,:3];u,_,vh=np.linalg.svd(a);r=u@vh
            if np.linalg.det(r)<0:u[:,-1]*=-1;r=u@vh
            length=max(.0005,float(source['bone_lengths'][i])*float(np.linalg.norm(a[:,1]))/max(np.linalg.norm(source['bind_world'][i,:3,1]),1e-12))
            eb=arm.edit_bones.new(n);eb.head=Vector(m[:3,3]);eb.tail=Vector(m[:3,3]+r[:,1]*length)
            eb.align_roll(Vector(r[:,2]));eb.use_connect=False;eb.use_deform=source['bone_deform'][i]
            if P[i]>=0:eb.parent=edit[source['bone_names'][P[i]]]
            edit[n]=eb
        bpy.ops.object.mode_set(mode='OBJECT');rig.select_set(False)
        objects={}
        for n,m in evaluation['meshes'].items():
            source_o=m['object']
            # Copy original mesh data (including exact loop/surface UV/material
            # indices) then remove ONLY this copy's shape-key container.
            if n=='Body' and 'body_topology' in m:
                from .body_topology import baked_mesh
                me=baked_mesh(m)
            else:me=source_o.data.copy()
            o=bpy.data.objects.new(n,me);scene.collection.objects.link(o);created.append(o)
            if me.shape_keys:o.shape_key_clear()
            if me.shape_keys is not None:raise RuntimeError('Baked copy retains shape key unexpectedly')
            me.vertices.foreach_set('co',np.ascontiguousarray(m['world'],np.float32).ravel())
            me.update()
            o.matrix_world=Matrix.Identity(4);o.parent=rig;o.matrix_parent_inverse=Matrix.Identity(4)
            # Replace the original raw skin binding by the adjusted rig rest.
            # Blender copies deform-group definitions AND assignments with mesh
            # data. For the expanded rig, remove all historic folded assignments
            # first; otherwise a recovered weight can coexist with its old
            # recipient and double the weight sum. Keep old mode byte-compatible.
            if source['rig_profile']=='human89':o.vertex_groups.clear()
            for bname in source['bone_names']:
                if np.any((m['bone_indices']==source['bone_index'][bname])&(m['bone_weights']>0)):
                    o.vertex_groups.new(name=bname)
            for i in range(len(m['world'])):
                for j,w in enumerate(m['bone_weights'][i]):
                    if w>1e-10:
                        bn=source['bone_names'][m['bone_indices'][i,j]]
                        o.vertex_groups[bn].add([i],float(w),'REPLACE')
            if source['rig_profile']=='human89':
                for v in me.vertices:
                    nonzero=[g for g in v.groups if g.weight>0]
                    if not 1<=len(nonzero)<=4 or abs(sum(g.weight for g in nonzero)-1.)>2e-6:
                        raise RuntimeError(f'{n}: invalid expanded skin at vertex {v.index}')
            mod=o.modifiers.new(name='Native53 adjusted rest binding',type='ARMATURE');mod.object=rig
            mod.use_vertex_groups=True;mod.use_deform_preserve_volume=False
            override=(normal_overrides or {}).get(n)
            if override is None and 'corrected_corner_normals' in m:
                # The original Human53 Body SurfaceNormals uses its deformed
                # baked surface and original source corner to reconstruct the
                # authored normal, including bone translations. Do not apply
                # skinning a second time to this world-space result.
                world_n=m['corrected_corner_normals']
                o['native53_normals']='native SurfaceNormals corrected source corner normals'
            else:
                if override is None:
                    pre_n=blend_normals(m,m['weights_percent'])
                    o['native53_normals']='raw FBX corner plus authored key normal deltas; offline skin'
                else:
                    pre_n=np.asarray(override)
                    o['native53_normals']='caller-provided audited native source-space normals'
                world_n=skin_normals(source,m,pre_n,evaluation,corner=True)
            if len(world_n)!=len(me.loops):raise ValueError('Baked loop ordering changed')
            me.normals_split_custom_set(world_n.tolist())
            o.hide_render=not m['visible'];o.hide_set(not m['visible'],view_layer=scene.view_layers[0])
            o['native53_role']=n
            me.update();objects[n]=o
        scene.view_layers[0].update()
        # Verify a true armature evaluation at the newly authored bind rest
        # frame: it must not apply the old pose a second time.
        deps=scene.view_layers[0].depsgraph
        errors={}
        for n,o in objects.items():
            ev=o.evaluated_get(deps);coords_now=transform_points(coords(ev.data.vertices),np.array(ev.matrix_world))
            err=float(np.max(np.linalg.norm(coords_now-evaluation['meshes'][n]['world'],axis=1)))
            errors[n]=err
            if err>1.5e-5:raise RuntimeError(f'{n}: new rig rest frame changed already-baked geometry by {err*1000:.4f} mm')
        scene['native53_neutral_rebind_max_m']=max(errors.values())
        return dict(scene=scene,rig=rig,objects=objects,neutral_rebind_max_m=errors,evaluation=evaluation)
    except Exception:
        if bpy.context.object and bpy.context.object.mode=='EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if prev:win.scene=prev
        bpy.data.scenes.remove(scene)
        for o in reversed(created):
            if o.name in bpy.data.objects:bpy.data.objects.remove(o,do_unlink=True)
        raise
    finally:
        if prev:win.scene=prev

class BodyTape:
    """Native BodyMeasures algorithm's horizontal-tape geometry replay.
    Samples the actual posed skin intersection with a horizontal plane and its
    taut convex hull. Original Unity split vertices and triangle tessellation
    can affect a landmark average; compare with historical recorded tapes.
    """
    def __init__(self,source):
        body=source['meshes']['Body'];p=transform_points(body['rest'],body['object_matrix']);anchors=p[:17497]
        self.landmarks=np.flatnonzero((anchors[:,2]>1.240)&(anchors[:,2]<1.267)&(abs(anchors[:,0])>.043)&(abs(anchors[:,0])<.079)&(anchors[:,1]<-.110))
        if not len(self.landmarks):raise ValueError('Missing original thorax tape landmark')
        # Unity import splits distinct UV/normal corners, potentially giving
        # duplicates at the landmark. Canonical source geometry still gives
        # exact position; preserve corner identity when computing tape anchor.
        lv=body['loop_vertices']
        all_uv=np.column_stack([uv for uv in body['uvs'].values()])
        keys=np.column_stack([lv,body['corner_normals'],all_uv])
        _,first=np.unique(keys,axis=0,return_index=True)
        li=lv[first];use=np.isin(li,self.landmarks)
        self.landmark_samples=li[use] if np.any(use) else self.landmarks
        t=body['triangles'];edges=np.sort(np.concatenate((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]),axis=1).reshape(-1,2),axis=1)
        edges=np.unique(edges,axis=0)
        m=p[edges].mean(1);v=(m[:,2]>=.77)&(m[:,2]<=1.375)&(abs(m[:,0])<=.17)
        self.hip=edges[v&(m[:,2]<1.065)]
        self.waist=edges[v&(m[:,2]>.94)&(m[:,2]<1.191)]
        self.rib=edges[v&((m[:,2]<1.30)|(abs(m[:,0])<.119))]
    @staticmethod
    def perimeter(edges,points,z):
        a=points[edges[:,0]];b=points[edges[:,1]]
        mask=(a[:,2]>z)!=(b[:,2]>z)
        a=a[mask];b=b[mask]
        if len(a)<5:return 0.
        t=(z-a[:,2])/(b[:,2]-a[:,2])
        q=a[:,:2]+(b[:,:2]-a[:,:2])*t[:,None]
        q=q[np.lexsort((q[:,1],q[:,0]))]
        # Taut convex hull in the tape plane. Collinear points are removed
        # and repeated input corners cannot create an artificial length.
        def turn(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        hull=[]
        for pt in q:
            while len(hull)>=2 and turn(hull[-2],hull[-1],pt)<=0:hull.pop()
            hull.append(pt)
        stop=len(hull)
        for pt in q[-2::-1]:
            while len(hull)>stop and turn(hull[-2],hull[-1],pt)<=0:hull.pop()
            hull.append(pt)
        return float(np.sum(np.linalg.norm(np.diff(np.asarray(hull),axis=0),axis=1))*100.)
    def search(self,edges,points,mid,spread,steps,want_max):
        best=0.;chosen=mid
        for i in range(steps+1):
            z=mid+spread*(2*i/steps-1)
            p=self.perimeter(edges,points,z)
            if p<10 or not np.isfinite(p):continue
            if best==0 or (p>best if want_max else p<best):best=p;chosen=z
        return best,chosen
    def evaluate(self,e):
        b=e['meshes']['Body']['world'];f=e['meshes']['Face']['world']
        foot=float(np.min(b[:,2]));top=float(np.max(f[:,2]));chin=float(np.min(f[:,2]))
        bone=e['bone_matrices'][:,:3,3];idx=e['source']['bone_index']
        pos=lambda n:bone[idx[n]]
        arm=50.*sum(np.linalg.norm(pos(a)-pos(bn))+np.linalg.norm(pos(bn)-pos(c)) for a,bn,c in [('LeftArm','LeftForeArm','LeftHand'),('RightArm','RightForeArm','RightHand')])
        scale=e['height_scale'];stern=float(b[self.landmark_samples,2].mean());spine=pos('Spine')[2];mid=pos('Spine1')[2]
        bust,bustY=self.search(self.rib,b,stern,.021*scale,8,True)
        waist,waistY=self.search(self.waist,b,spine+.22*(mid-spine),.48*(mid-spine),10,False)
        hip,hipY=self.search(self.hip,b,pos('Hips')[2]+.017*scale,.059*scale,12,True)
        return dict(foot=foot,top=top,bustY=bustY,waistY=waistY,hipY=hipY,height=(top-foot)*100.,
                    bust=bust,waist=waist,hip=hip,armSpan=float(np.ptp(b[:,0])*100),armLength=float(arm),
                    heads=(top-foot)/max(.05,top-chin),offTorso=bool(bustY<=waistY+.028*scale))
def measure_geometry(evaluation):
    source=evaluation['source']
    if 'body_tape' not in source:source['body_tape']=BodyTape(source)
    return source['body_tape'].evaluate(evaluation)
