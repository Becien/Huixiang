"""Application operations shared by the interactive panel and the unattended worker."""
import bpy, json, pathlib
from . import common, morph
VALUES_PROP="face53_studio_v9_values"
COMPAT_V8_PROP="face53_studio_v8_values"
LEGACY_PROPS=("face53_studio_v1_values","face53_studio_v2_values","face53_studio_v3_values","face53_studio_v4_values","face53_studio_v5_values","face53_studio_v6_values","face53_studio_v7_values")
def canonical(context):
    if context.scene.get("face53_template_id") != common.TEMPLATE:
        raise ValueError("请先打开随包的 assets/template.blend 或其副本（Human53 中性模板 v1）。")
def _current_document(context):
    canonical(context)
    raw=context.scene.get(VALUES_PROP)
    if raw:return json.loads(raw)
    raw=context.scene.get(COMPAT_V8_PROP)
    if raw:return common.migrate_prior_to_v9(json.loads(raw))
    return None
def read_state(context):
    doc=_current_document(context)
    if doc:return common.decode(doc)
    for key in LEGACY_PROPS:
        legacy=context.scene.get(key)
        if legacy and any(json.loads(legacy).get("values",{}).values()):
            raise ValueError("旧非中性存档不能自动迁移；请使用新中性模板和明确的A/B预设。明确迁移旧预设为新115轴初始数值并重新预览，既有A/B方式保持。")
    return common.zeros()
def read_nose_method(context):
    doc=_current_document(context)
    return common.decode_nose_method(doc) if doc else common.DEFAULT_NOSE_METHOD
def read_smooth_mode(context):
    doc=_current_document(context)
    return common.decode_smooth_mode(doc) if doc else common.DEFAULT_SMOOTH_MODE

def apply(context, values, replace=False, nose_height_method=None, smooth_mode=None):
    canonical(context)
    base=read_state(context);old_method=read_nose_method(context);old_smooth=read_smooth_mode(context)
    method=common.checked_nose_method(nose_height_method if nose_height_method is not None else (common.DEFAULT_NOSE_METHOD if replace else old_method))
    smooth=common.checked_smooth_mode(smooth_mode if smooth_mode is not None else (common.DEFAULT_SMOOTH_MODE if replace else old_smooth))
    nxt=common.zeros() if replace else dict(base)
    nxt.update(common.checked(values))
    # bind enforces geometry/rest compatibility and is idempotent.
    morph.bind(context)
    try:
        report=morph.apply_parameters(context,nxt,method,smooth)
    except Exception:
        morph.apply_parameters(context,base,old_method,old_smooth)
        raise
    context.scene[VALUES_PROP]=json.dumps(common.document(nxt,method,smooth),ensure_ascii=False)
    context.scene["face53_last_nose_mode_report"]=json.dumps(report.get("nose_method_report",{}),ensure_ascii=False)
    context.scene["face53_combined_bending_report"]=json.dumps(report.get("combined_bending_report",{}),ensure_ascii=False)
    context.scene["face53_skin_regularity_report"]=json.dumps(report.get("skin_regularity",{}),ensure_ascii=False)
    context.scene["face53_mentolabial_projection_report"]=json.dumps(report.get("mentolabial_projection_report",{}),ensure_ascii=False)
    if report.get('semantic_brush_report') is not None:
        from . import semantic_brush
        context.scene[semantic_brush.REPORT]=json.dumps(report['semantic_brush_report'],ensure_ascii=False)
    context.view_layer.update()
    return nxt, report
def write_preset(context,path):
    from . import semantic_brush
    common.atomic_json(path,semantic_brush.preset(context))
def load_preset(context,path):
    from . import semantic_brush
    doc=json.loads(pathlib.Path(path).read_text(encoding="utf8"))
    if semantic_brush.current(context) is not None or doc.get('schema')==semantic_brush.PRESET_SCHEMA or 'semantic_brush_v1' in doc:
        return semantic_brush.load_preset(context,doc)
    v=common.decode(doc)
    return apply(context,v,True,common.decode_nose_method(doc),common.decode_smooth_mode(doc))
def export_fbx(context,path):
    canonical(context)
    if context.scene.get('native53_native_baked'):
        raise ValueError('此独立原始模型有实际虹膜UV/色彩/身体烘焙和刚性附件契约。请使用完整编辑器 whole53_export 保存正确三份FBX+纹理；普通Blender FBX不能替代。')
    objects=[o for o in context.scene.objects if o.type in {'MESH','ARMATURE','EMPTY'} and not o.get("face53_helper")]
    if not objects: raise ValueError("No canonical mesh objects")
    selected=list(context.selected_objects);active=context.view_layer.objects.active
    try:
        bpy.ops.object.select_all(action="DESELECT")
        for o in objects:
            if o.name in context.view_layer.objects: o.select_set(True)
        result=bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,object_types={'MESH','ARMATURE','EMPTY'},add_leaf_bones=False,bake_anim=False,use_mesh_modifiers=False,apply_unit_scale=True,apply_scale_options="FBX_SCALE_NONE",axis_forward="-Z",axis_up="Y",path_mode="COPY",embed_textures=True,mesh_smooth_type="FACE",use_custom_props=False)
        if 'FINISHED' not in result or not pathlib.Path(path).is_file(): raise RuntimeError("FBX export did not finish")
    finally:
        bpy.ops.object.select_all(action="DESELECT")
        for o in selected:
            if o.name in context.view_layer.objects: o.select_set(True)
        if active and active.name in context.view_layer.objects: context.view_layer.objects.active=active
