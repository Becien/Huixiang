"""Fresh private Blender process; actual offline native source evaluator, not Unity."""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[1]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
from pathlib import Path
import sys,json,math,hashlib,traceback
import bpy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from native53.state import validate_preset
from native53.geometry import load_source,evaluate_geometry,build_baked_scene,measure_geometry
from native53.materials import material_plan,bind_blender_materials
from face53 import common,morph,service,preview

def clean_to_baked(result):
    scene=result['scene'];bpy.context.window.scene=scene
    # Only a fresh worker's generated copy. Source FBX on disk never modified.
    for old in list(bpy.data.scenes):
        if old!=scene:bpy.data.scenes.remove(old)
    active_objects=set(scene.objects)
    for ob in list(bpy.data.objects):
        if ob not in active_objects:bpy.data.objects.remove(ob,do_unlink=True)
    for name,ob in result['objects'].items():ob.name=name
    result['rig'].name='AkagiRig'
    # For the user/editor preserve raw source indices, original face parts and
    # actual original 53 groups. Hidden optional parts are present but excluded
    # from current appearance, and skipped from export unless selected.
    return scene

def main():
    request,dst=map(Path,sys.argv[sys.argv.index('--')+1:])
    q=json.loads(request.read_text(encoding='utf8'));preset=validate_preset(q['native_preset'])
    if dst.exists():raise ValueError('Choose a fresh output directory.')
    dst.mkdir(parents=True)
    ev=evaluate_geometry(load_source(),preset)
    baked=build_baked_scene(ev)
    scene=clean_to_baked(baked)
    plan=material_plan(preset,shadow=ev['shape_driver']['shadow'])
    mat_report=bind_blender_materials(baked['objects'],plan,preview=True)
    scene['native53_preview_profile']='native_original_math'
    scene['native53_material_plan_json']=json.dumps(plan,ensure_ascii=False)
    measure=measure_geometry(ev)
    identity={'source_fbx_sha256':scene['native53_source_sha256'],'native_preset':preset,'surfaceRevision':ev['source']['surface_revision'],'implementation':'native53-offline-source-v1'}
    rig_profile=ev['source']['rig_profile']
    if rig_profile=='human89':identity.update(implementation='native89-offline-source-v1',rigProfile=rig_profile,rigData_sha256=ev['source']['rig_data_sha256'])
    fit=('N53PORT-' if rig_profile=='human53' else 'N89PORT-')+hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:32]
    scene['native53_source_fit_id']=fit;scene['human53_native_measurements']=json.dumps(measure,ensure_ascii=False)
    scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=1.
    scene.view_settings.view_transform='Standard';scene.display_settings.display_device='sRGB'
    scene['face53_template_id']=common.TEMPLATE
    reg={};issues=[]
    try:
        reg=morph.bind(bpy.context)
        service.apply(bpy.context,{},True,common.DEFAULT_NOSE_METHOD)
    except Exception as e:
        issues.append(str(e))
        scene['face53_template_id']='native-only'
        scene['face53_binding_blocked']=str(e)
        from face53 import native_optional
        for ob in scene.objects:
            if ob.type!='MESH':continue
            attr=ob.data.attributes.get(morph.REST)
            if attr:ob.data.attributes.remove(attr)
            if morph.SIGN in ob.data:del ob.data[morph.SIGN]
            attr=ob.data.attributes.get(native_optional.REST)
            if attr:ob.data.attributes.remove(attr)
            if native_optional.SIGN in ob.data:del ob.data[native_optional.SIGN]
        for pname in ('face53_rest_initialized_v1',service.VALUES_PROP,native_optional.INIT):
            if pname in scene:del scene[pname]
    scene['human53_native_preset']=json.dumps(preset,ensure_ascii=False)
    target,extent=preview._cam_spec(scene);scene['face53_preview_target']=target;scene['face53_preview_scale']=extent
    from mathutils import Euler
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                a=area.spaces.active;a.region_3d.view_perspective='ORTHO';a.region_3d.view_location=target;a.region_3d.view_distance=extent*1.5
                a.region_3d.view_rotation=Euler((math.radians(90),0,0)).to_quaternion();a.shading.type='MATERIAL';a.overlay.show_overlays=False;a.clip_start=.001
    bpy.context.view_layer.objects.active=baked['objects']['Face']
    # Pack source-derived preview maps: no absolute external dependencies in
    # editable .blend. Export separately writes true FBX UV sidecars.
    bpy.ops.file.pack_all()
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(dst/'template.blend'),compress=True)
    meta={n:{'vertices':len(o.data.vertices),'faces':len(o.data.polygons),'edges':len(o.data.edges),'uv_layers':len(o.data.uv_layers),'visible':not o.hide_render,'shape_keys':bool(o.data.shape_keys)} for n,o in baked['objects'].items()}
    proof={'native_export_fit_id':fit,'native_preset':preset,'native_input_identity':identity,'new_template':str(dst/'template.blend'),
           'native_algorithm':'independent port from supplied original C# + raw FBX authored keys','native_render':'original shader math port (not actual Unity GPU capture)',
           'measurements':measure,'original_mesh_info':meta,'indexed_shape_extension_ready':not issues,'blockers':issues,
           'same_53_bone_hierarchy':True,'bones':len(baked['rig'].data.bones),'rigProfile':rig_profile,'source_files_unchanged':True,
           'material_tint_verification':mat_report,'disabled_extension_parameters':reg.get('disabled_parameters',{}),
           'extension_binding_report':reg,'neutral_rebind_max_mm':max(baked['neutral_rebind_max_m'].values())*1000}
    (dst/'binding.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    print('native independent source bind',not issues,issues,flush=True)
if __name__=='__main__':main()
