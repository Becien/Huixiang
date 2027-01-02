"""Fast non-mutating original native geometry replay for the manual browser.
Original FBX's source indexing, all 275 morph targets, exact native bone and
BrowContact math; final commit still runs the full Blender validation pipeline.
"""
from functools import lru_cache
from pathlib import Path
import hashlib, numpy as np
from native53 import state as ns, shape_driver
from native53.contact import BrowContact, apply_brow_contact
from native53.geometry import blend_positions, skin_points, bone_driver, DEFAULT_FBX, DEFAULT_PROFILE, MESH_NAMES

ASSET=Path(__file__).resolve().parents[1]/'assets/native_source/preview_geometry.npz'

@lru_cache(maxsize=1)
def source():
    with np.load(ASSET,allow_pickle=False) as z:
        for file,id_ in ((DEFAULT_FBX,'source_sha'),(DEFAULT_PROFILE,'profile_sha')):
            if hashlib.sha256(file.read_bytes()).hexdigest()!=str(z[id_]):
                raise ValueError('原生实时预览资源已过期，需要重建预览缓存。')
        s={k:z[k] for k in ('bind_world','bind_local','bind_inv','parent_indices')}
        from native53.rig_profile import preview_names
        names=preview_names(z['bone_names'].tolist())
        s.update(bone_names=names,bone_index={n:i for i,n in enumerate(names)},profile=ns.PROFILE,rig_profile='human89',source_sha256=str(z['source_sha']))
        meshes={}
        for n in MESH_NAMES:
            prefix=n+'__'
            m={k:z[prefix+k] for k in ('rest','triangles','triangle_material','bone_indices','bone_weights','object_matrix')}
            m['materials']=z[prefix+'materials'].tolist()
            m['deltas']={k[len(prefix):]:z[k] for k in z.files if k.startswith(prefix+'CK_')}
            m['name']=n
            meshes[n]=m
        if sum(len(m['deltas']) for m in meshes.values())!=275:raise ValueError('预览形态库不完整。')
        from native53.rig_profile import manifest,contract
        m=manifest()
        if names!=contract()['boneNames'] or str(z['rig_data_sha'])!=m['rigData_sha256']:
            raise ValueError('实时预览骨架资源已过期，需要重建。')
        s.update(rig_data_sha256=m['rigData_sha256'],bone_lengths=z['bone_lengths'],bone_deform=z['bone_deform'].tolist())
        s['meshes']=meshes
        from native53.body_topology import migrate
        meshes['Body']=migrate(meshes['Body'])
        s['contact']=BrowContact({n:m['rest'] for n,m in meshes.items()},
          {n:[(m['materials'][i],m['triangles'][m['triangle_material']==i]) for i in np.unique(m['triangle_material'])] for n,m in meshes.items()},
          {n:m['deltas'] for n,m in meshes.items()})
    return s

@lru_cache(maxsize=8)
def _volume_source(volume):
    from native53.chest_weights import apply
    return apply(source(),volume)

def evaluate(preset,*,details=False):
    preset=ns.validate_preset(preset)
    s=_volume_source(preset['values']['CustomizeBoobs'])
    shape=shape_driver.evaluate(preset,validated=True)
    apply_brow_contact(s['contact'],shape)
    pose=bone_driver(s,preset)
    parts={n:skin_points(s,m,blend_positions(m,shape['mesh_weights'][n],preset),pose) for n,m in s['meshes'].items()}
    from native53.chest_pose import compose,values,maximum_detail
    if np.any(values(preset)):
        detail=maximum_detail(s,preset,pose)
        core=parts['Body']-detail*preset['values']['CustomizeNipple']/100.
        from native53.rig_profile import fit_extra_joints
        pose=fit_extra_joints(s,pose,core)
        pose,parts['Body']=compose(s,preset,pose,core,detail=detail)
    out=({n:q*1000. for n,q in parts.items()},pose['height_scale']*pose['head_scale'])
    return (*out,{**pose.get('chest_pose',{'gain':1.,'limited':False}),'skin':s['chest_weights_report']}) if details else out

def _native_rims(parts):
    from . import schema,fields13,rim_surface
    return rim_surface.native(parts,fields13.phys_rings(schema.params()))

def _state(portrait,record,stamp):
    from .schema import solver
    cached=getattr(portrait,'_native_preview_cache',None)
    if cached and cached[0]==stamp:return cached[1:]
    stage=record['stage'];f=stage['path']/'points.npz'
    if solver.sha(f)!=stage['report']['mesh_sha']:raise ValueError('实际网格缓存已改变。')
    with np.load(f,allow_pickle=False) as z:
        applied={n:z[n] for n in MESH_NAMES}
        for n in MESH_NAMES:
            if not np.array_equal(z['t_'+n],source()['meshes'][n]['triangles']):raise ValueError('实时预览拓扑与当前实际网格不符：'+n)
    native,scale=evaluate(record['ordinary']['native_preset'])
    native=_native_rims(native)
    portrait._native_preview_cache=(stamp,applied,native,scale)
    return applied,native,scale

def preview(portrait,stamp,native,values=None):
    from .lower_service import plain
    rec=portrait._live(stamp)
    plain(rec)
    old=rec['ordinary']['native_preset']
    st=ns.NativeState(old)
    if native:st.set_controls(native)
    preset=st.preset
    applied,old_native,old_scale=_state(portrait,rec,stamp)
    proposed,scale,chest=evaluate(preset,details=True)
    proposed=_native_rims(proposed)
    parts={}
    for n in MESH_NAMES:
        # Preserve validated current-stage corrections while changing original
        # native geometry. Scale existing face corrections by actual head scale.
        # Final Apply regenerates the correction basis for the new native shape.
        q=proposed[n]+(applied[n]-old_native[n])*(1 if n=='Body' else scale/old_scale)
        parts[n]=q
    if values is not None and values!=rec['stage']['recipe']['values']:
        cached=getattr(portrait,'_native_preview_attachments',None)
        if not cached or cached[0]!=stamp:
            old_raw=np.asarray(portrait.draft(stamp,rec['stage']['recipe']['values'],display=False)['xyz']).reshape(-1,3)
            q=applied['Face']
            bindings={}
            for n in ('PointedEars','Eye_L','Eye_R','Brows','Lashes','DarkCircle','Fangs'):
                a=applied[n];index=[];weights=[]
                for j in range(0,len(a),96):
                    d=np.sum((a[j:j+96,None,:]-q[None,:,:])**2,axis=-1)
                    ii=np.argpartition(d,2,axis=1)[:,:3]
                    dd=np.take_along_axis(d,ii,axis=1)
                    w=1/(dd+.05);w/=w.sum(axis=1,keepdims=True)
                    index.append(ii);weights.append(w)
                bindings[n]=(np.concatenate(index),np.concatenate(weights))
            cached=portrait._native_preview_attachments=(stamp,old_raw,bindings)
        _,old_raw,bindings=cached
        new_raw=np.asarray(portrait.draft(stamp,values,display=False)['xyz']).reshape(-1,3)
        offset=(new_raw-old_raw)*(scale/old_scale)
        parts['Face']+=offset
        # Approximate attached features using nearby real face points. This is
        # only interactive feedback; exact attachment, smoothing, and collision
        # checks run when applying. Keep the body entirely outside this edit.
        for n,(ii,w) in bindings.items():
            parts[n]+=(offset[ii]*w[:,:,None]).sum(axis=1)
    # Native and advanced residuals can each be convex yet sum to a local dent.
    from . import schema,fields13,rim_surface
    parts['Face']=rim_surface.project(parts['Face'],fields13.phys_rings(schema.params()))
    # Native and advanced residuals above are calculated on the immutable
    # canonical cage; only the final composed surface is refined (once).
    from native53.neck_retopo import refit_face
    parts['Face']=refit_face(parts['Face'])
    visible=[n for n in MESH_NAMES if n not in ('DarkCircle','Fangs') or preset['values']['CustomizeEyeDark' if n=='DarkCircle' else 'CustomizeYaeba']]
    return dict(stamp=stamp,mesh={n:{'v':np.round(x,4).ravel().tolist()} for n,x in parts.items()},
                visible=visible,preview_only=True,chestPose=chest,quality={'body':'native exact positions','face':'native exact + existing stage residual + neck surface v2; draft attachments approximate; final Apply validated'})
