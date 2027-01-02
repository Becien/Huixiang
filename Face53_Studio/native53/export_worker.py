"""Export actually edited isolated stage. Fresh Blender process only."""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[1]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
from pathlib import Path
import json,sys,hashlib
import bpy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from face53 import common,service
from native53.state import validate_preset
from native53.geometry import load_source,evaluate_geometry,MESH_NAMES
from native53.export import export_native


def main():
    req,dest=map(Path,sys.argv[sys.argv.index('--')+1:]);q=json.loads(req.read_text(encoding='utf8'))
    p=validate_preset(q['native_preset']);ext=common.decode(q['extension']);method=common.decode_nose_method(q['extension']);smooth=common.decode_smooth_mode(q['extension'])
    input_blend_sha256=hashlib.sha256(Path(bpy.data.filepath).read_bytes()).hexdigest()
    active=bpy.context.scene
    if 'huixiang_recipe'in active or 'huixiang'in q:
        from atelier13 import engine,schema
        doc=q.get('huixiang')
        ordinary,values=schema.unpack(doc)
        if q.get('huixiang_file_sha')!=input_blend_sha256 or ordinary['native_preset']!=p or ordinary['face53_v09']!=q['extension']:
            raise ValueError('定型基座与提交不符。')
        if json.loads(active.get('huixiang_recipe','null'))!=doc:raise ValueError('定型参数与存档不一致。')
        actual_positions=engine.digest(engine.w.obtain()[0])
        if actual_positions!=q.get('huixiang_positions') or actual_positions!=json.loads(active['huixiang_positions']):
            raise ValueError('定型网格或附件已改变。')
    if 'huixiang' not in q or 'huixiang_recipe' not in active:
        raise ValueError('请从绘相提交导出。')
    # Capture readiness is an optional sidecar; a diagnostic fingerprint
    # problem must not block the original actual FBX export.
    input_content_sha256=None;capture_content_error=None
    try:
        from game_npr.model_identity import actual
        input_content_sha256=actual(active)
    except Exception as exc:capture_content_error=str(exc)
    if not active.get('native53_native_baked') or json.loads(active['native53_native_preset_json'])!=p:
        raise ValueError('Current actual editable geometry does not identify this native parameter state.')
    if active.get('native53_source_fit_id')!=q['source_fitId']:
        raise ValueError('Current source geometry belongs to another native bake.')
    if active.get('face53_template_id')==common.TEMPLATE:
        if service.read_state(bpy.context)!=ext or service.read_nose_method(bpy.context)!=method or service.read_smooth_mode(bpy.context)!=smooth:raise ValueError('Actual committed extension state differs from requested export.')
    elif any(ext.values()) or method!=common.DEFAULT_NOSE_METHOD:
        raise ValueError('Extension was never bound; refusing false export.')
    from face53 import semantic_brush as sb
    if sb.current(bpy.context) is not None or set(q)!={'native_preset','extension','source_fitId','huixiang','huixiang_file_sha','huixiang_positions'}:
        raise ValueError('此导出只接受绘相的实际提交。')
    objs={o.get('native53_role'):o for o in active.objects if o.type=='MESH' and o.get('native53_role') in MESH_NAMES}
    if set(objs)!=set(MESH_NAMES):raise ValueError('Actual core/optional source role inventory changed.')
    rigs=[o for o in active.objects if o.type=='ARMATURE']
    if len(rigs)!=1:raise ValueError('Expected one supported adjusted body rig')
    from native53.rig_profile import identify
    rig_profile=identify(rigs[0],active)
    # This is a private worker copy. Normalize even when the template was cached
    # before the public armature label changed. Never rename the imported donor.
    from native53.rig_names import label_armature
    label_armature(rigs[0])
    # Recompute only source evaluator metadata/identity for validation and tape.
    # Actual world positions/UV/material properties are taken from the committed
    # edited Blender objects by exporter; no overwrite of current geometry.
    src=load_source(rig_profile=rig_profile);ev=evaluate_geometry(src,p)
    # Derive the final physical output only after every original cage/stage
    # certificate above has passed. Both paired FBXs and the final Blender
    # file must contain the same repaired collar as the interactive view.
    from native53.neck_surface import materialize
    neck=materialize(objs['Face'])
    from native53 import open_head
    from native53.geometry import measure_geometry
    from native53.export import _actual
    packet={'scene':active,'rig':rigs[0],'objects':objs,'evaluation':ev}
    packet['measurements']=measure_geometry(_actual(packet,ev,('Body','Face')))
    opening=open_head.materialize(objs['Face'])
    neck.update(proxyVertices=neck['vertices'],proxyTriangles=neck['triangles'],
                vertices=opening['vertices'],triangles=opening['triangles'])
    packet['openHead']=opening
    active['HX_OpenHead']=json.dumps(opening,separators=(',',':'))
    active['huixiang_work_cage_positions']=active['huixiang_positions']
    active['huixiang_positions']=json.dumps(engine.digest(objs),sort_keys=True)
    active['huixiang_final_surface']=json.dumps(neck,sort_keys=True)
    refined_content_sha256=None
    try:
        from game_npr.model_identity import actual
        refined_content_sha256=actual(active)
    except Exception as exc:neck['capture_content_fingerprint_error']=str(exc)
    result=export_native(packet,dest,
                         extension_state=common.document(ext,method,smooth))
    bpy.context.window.scene=active;old=src['scene'];prior=list(old.objects);bpy.data.scenes.remove(old)
    for o in prior:
        if o.name in bpy.data.objects and o not in active.objects[:]:bpy.data.objects.remove(o,do_unlink=True)
    bpy.ops.file.pack_all();bpy.context.preferences.filepaths.save_version=0
    editable=dest/'Human89_Character.blend'
    result['source_editable_blend_sha256']=input_blend_sha256
    if input_content_sha256:result['source_content_sha256']=input_content_sha256
    else:result['capture_content_fingerprint_error']=capture_content_error
    result['source_fitId']=q['source_fitId']
    result['neck_surface']=neck
    result['openHead']=opening
    if refined_content_sha256:result['surface_content_sha256']=refined_content_sha256
    bpy.ops.wm.save_as_mainfile(filepath=str(editable),copy=True,compress=True)
    result['editable_blend']=str(editable);result['editable_blend_sha256']=hashlib.sha256(editable.read_bytes()).hexdigest()
    result['implementation']='Independent original source algorithm + actual committed Face53 extension; no claim of Unity serializer or shader raster equivalence.'
    result['source_fitId']=q['source_fitId'];result['extension_mode']=method;result['combined_smooth_mode']=smooth
    # Keep the primary blend and three FBX payloads single-resolution.
    from native53 import body_lod
    result['bodyLOD']=body_lod.export(objs['Body'],rigs[0],dest,result)
    common.atomic_json(dest/'export.json',result)
if __name__=='__main__':main()
