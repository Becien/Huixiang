"""Native Human53 preview-only modes and studio camera crops.
Original geometry and 72-control state remain immutable. A mode preview is
rendered on isolated Blender scene copies, never committed or exportable as
the customized face/body. The original Unity shader is ported to Blender;
this is not a Unity GPU capture or the original drag/drop interactive UI.
"""
# R10b: direct source entry before any local product dependency import.
if __name__ == '__main__':
    from pathlib import Path as _Human53BootPath
    from runpy import run_path as _human53_boot_run_path
    _human53_boot_root = _Human53BootPath(__file__).resolve().parents[1]
    _human53_boot_run_path(str(_human53_boot_root / 'runtime_source_bootstrap.py'))['install'](_human53_boot_root)
    del _human53_boot_run_path, _Human53BootPath, _human53_boot_root
from pathlib import Path
import json,math,sys
import numpy as np
import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from native53.state import validate_preset
from native53 import geometry as G,materials as M
from face53 import preview
from whole.diagnostic_parts import checked_hide_parts,PARTS

FRAMES=('full','half','face','torso','hands','feet','wrist','elbow','knee')
VIEWS=('front','threeQuarter','side','studio')
FACE_PARTS=('Brows','Eye_L','Eye_R','Lashes','DarkCircle','Fangs')

def _mode(basis,clay,parts,hide_parts=None):
    if not all(type(v) is bool for v in (basis,clay,parts)):
        raise ValueError('Preview mode parameters must be booleans')
    h=checked_hide_parts([] if hide_parts is None else hide_parts)
    q={'basis':basis,'clay':clay,'parts':parts}
    if h:q['hide_parts']=h
    return q

def _diagnostic_visibility(objs,hide_parts):
    """Hide actual whole modules or material islands only on owned preview copies.

    The main eyelash and original upper-crease both occupy the single Lashes
    mesh. Validate the actual source triangle topology of the two crease
    islands before selecting a material slot. Never delete vertices or faces,
    relink original materials, or alter the current geometry/export.
    """
    hidden=set(hide_parts);report={'requested_hidden':list(hide_parts),'whole_modules_hidden':[],'lash_islands':{}}
    if not hidden:return report
    for key,names in {'Brows':('Brows',),'Eyes':('Eye_L','Eye_R'),'DarkCircle':('DarkCircle',),'Fangs':('Fangs',)}.items():
        if key in hidden:
            for name in names:
                if name in objs:objs[name].hide_render=True;report['whole_modules_hidden'].append(name)
    if not hidden.intersection(('LashMain','UpperCrease')):return report
    l=objs.get('Lashes')
    if l is None or l.type!='MESH': raise ValueError('Cannot isolate main lash/crease: actual native Lashes object missing')
    from face53.upper_crease_anchor import components
    me=l.data;me.calc_loop_triangles();tri=np.asarray([t.vertices[:] for t in me.loop_triangles],int)
    slots=[slot.material for slot in l.material_slots];names=[(mat.get('native53_source_name') or M.role_material_name('Lashes',mat.name)) if mat else '' for mat in slots]
    if sorted(names)!=['AK_Features','AK_Lashes'] or len(slots)!=2:
        raise ValueError('Unknown actual Lashes material roles; refuse misleading partial visibility')
    crease_i=names.index('AK_Features');main_i=names.index('AK_Lashes');indices=np.array([t.material_index for t in me.loop_triangles],int);labels=components(tri,len(me.vertices));crease_labels=[]
    for cc in np.unique(labels):
        m=labels[tri[:,0]]==cc
        if not m.any():continue
        if np.any(indices[m]==crease_i):
            if not np.all(indices[m]==crease_i) or int(m.sum())!=17 or int((labels==cc).sum())!=19:raise ValueError('Unexpected native upper crease islands: partial visibility rejected')
            crease_labels.append(int(cc))
    if len(crease_labels)!=2 or int((indices==crease_i).sum())!=34 or int((indices==main_i).sum())<=0:
        raise ValueError('Actual source crease topology must be two original 19-vertex/17-triangle islands')
    for role,j in [('LashMain',main_i),('UpperCrease',crease_i)]:
        slot=l.material_slots[j];n=int((indices==j).sum());report['lash_islands'][role]={'native_source_material':names[j],'triangle_count':n,'hidden_only_in_preview':role in hidden}
        if role in hidden:
            tmp=slots[j].copy();tmp['face53_preview_hidden']=True;slot.link='OBJECT';slot.material=tmp
    report['lash_islands']['actual_crease_components']=len(crease_labels)
    return report

def _preset(scene):
    if not scene.get('native53_native_baked'):
        raise ValueError('Preview modes require an actual native Human53 committed scene')
    doc=scene.get('native53_native_preset_json')
    if not doc:raise ValueError('Committed native preset identity is missing')
    return validate_preset(json.loads(doc))

def studio_camera_metadata(context,view='front',frame='face'):
    """Stable frame specification shared by customized and basis previews.
    Full/face preserve existing Face53 fixed-camera behavior. Other original
    StudioView frame crops use current adjusted named bone joint centers and
    its source orthographic radii, ported for a square standalone viewport.
    view='studio' requests original default local crop orbit angle.
    """
    if view not in VIEWS or frame not in FRAMES:raise ValueError('Invalid preview view or frame')
    scene=context.scene;p=_preset(scene);scale=p['values']['CustomizeHeight']/160.
    # Existing full/face behavior comes from committed/rest reference scene.
    # Original frame buttons use an explicit reset; 'studio' for these two
    # retains the established front camera rather than silently changing an
    # already accepted comparison crop.
    if frame in ('face','full'):
        q=preview.camera_metadata(context,'front' if view=='studio' else view,frame)
        q={**q,'requested_view':view,'camera_frame_definition':'existing Face53 fixed comparison camera from committed native scene'}
        return q
    rigs=[o for o in scene.objects if o.type=='ARMATURE']
    if len(rigs)!=1:raise ValueError('Expected one actual supported body rig for Studio crop')
    rig=rigs[0]
    def joint(n):
        if n not in rig.data.bones:raise ValueError('Studio frame missing joint: '+n)
        return np.asarray(rig.matrix_world@rig.data.bones[n].head_local,dtype=float)
    head=joint('Head')
    yaw=0.;elev=0.
    # Source StudioView.Reframe uses Unity (X=-Blender X,Y=Blender Z,
    # Z=-Blender Y). Presets below reproduce its square viewport radii.
    if frame=='half':center=head+scale*np.array([0.,-.035,-.17]);radius=.495*scale
    elif frame=='torso':center=head+scale*np.array([0.,-.055,-.235]);radius=.32*scale
    elif frame=='hands':
        center=.28*joint('LeftHand')+.72*joint('LeftHandFinger03_02')
        radius=.087*scale;yaw=65.;elev=43.
    elif frame=='feet':
        foot=(joint('LeftFoot')+joint('RightFoot'))*.5
        toe=(joint('LeftToeBase')+joint('RightToeBase'))*.5
        center=.24*foot+.76*toe;radius=.143*scale;elev=65.
    elif frame=='wrist':center=joint('LeftHand');radius=.075*scale;yaw=-12.;elev=-59.
    elif frame=='elbow':center=joint('LeftForeArm');radius=.101*scale;elev=5.
    elif frame=='knee':center=(joint('LeftLeg')+joint('RightLeg'))*.5;radius=.155*scale
    if view!='studio':
        yaw={'front':0.,'threeQuarter':40.,'side':90.}[view];elev=0.
    a,b=map(math.radians,(yaw,elev))
    direction=np.array([math.sin(a)*math.cos(b),-math.cos(a)*math.cos(b),math.sin(b)])
    camera=center+max(1.5,12.*radius)*direction
    return {'projection':'orthographic','view':view,'requested_view':view,'frame':frame,
            'yaw_deg':yaw,'elevation_deg':elev,'camera_xyz':camera.tolist(),
            'target_xyz':center.tolist(),'ortho_scale':2.*radius,
            'camera_frame_definition':'original StudioView joint crop/orthographic radius; square offline viewport',
            'display':'sRGB Standard','renderer':'Cycles CPU','seed':11}

def _copy_current(src):
    """Reproduce actual committed visible/current meshes and rig on owned copies.
    No call to geometry evaluator or shape controls for customized mode.
    """
    scene=bpy.data.scenes.new('__Native53_ViewCurrent')
    mapping={}
    for o in src.objects:
        if o.type not in ('MESH','ARMATURE','EMPTY') or o.get('face53_helper'):continue
        oo=o.copy()
        if o.data:oo.data=o.data.copy()
        scene.collection.objects.link(oo);mapping[o]=oo
        oo.animation_data_clear()
    for old,o in mapping.items():
        mw=old.matrix_world.copy()
        o.parent=mapping.get(old.parent) if old.parent else None
        o.matrix_world=mw
        for mod in o.modifiers:
            if mod.type=='ARMATURE' and mod.object in mapping:mod.object=mapping[mod.object]
    scene['native53_native_baked']=True
    for key in ('native53_native_preset_json','native53_material_plan_json',
                'native53_preview_profile','face53_preview_target','face53_preview_scale'):
        if key in src:scene[key]=src[key]
    return scene,mapping

_DATA_STORES=('scenes','objects','meshes','armatures','materials','images','lights','cameras','worlds','collections')
def _snapshot():
    return {k:{a.as_pointer() for a in getattr(bpy.data,k)} for k in _DATA_STORES}
def _cleanup(before,owned_scenes):
    for s in reversed(owned_scenes):
        if s.name in bpy.data.scenes and s.as_pointer() not in before['scenes']:bpy.data.scenes.remove(s)
    # Only objects created by this preview; preserve all existing orphan IDs and
    # any pre-existing source links. More passes allow parent/child cleanup.
    for _ in range(4):
        for k in _DATA_STORES[1:]:
            collection=getattr(bpy.data,k)
            for obj in list(collection):
                if obj.as_pointer() not in before[k] and obj.users==0:collection.remove(obj)

def render_native_preview(context,output_path,view='front',size=768,frame='face',shader_profile=None,
                          *,basis=False,clay=False,parts=True,hide_parts=None,skin_overlay=None,setup_extras=None,geometry_transform=None):
    """Render truthful native preview-only modes without committing model edits.
    The same camera (derived BEFORE switching scene) is used to compare basis
    against the current customized original+extension model.
    Returns renderer metadata + actual mode/geometry origin + selected shader.
    """
    modes=_mode(basis,clay,parts,hide_parts);original=context.scene;p=_preset(original)
    camera=studio_camera_metadata(context,view,frame)
    profile=shader_profile or original.get('native53_preview_profile') or 'native_original_math'
    if profile not in ('native_original_math','azur_source_forward','legacy_texture_npr'):
        raise ValueError('Unknown preview shader profile')
    requested=profile
    # Original gray/basis material semantics are defined by Human53 Studio.
    # An alternate game shader may ignore those flags; report this deliberate
    # preview-only switch rather than claim the chosen shader gave gray mode.
    if basis or clay:profile='native_original_math'
    before=_snapshot()
    win=context.window
    if not win:raise RuntimeError('Blender background preview requires an active scene-capable window')
    scenes=[];old_camera=preview.camera_metadata;render_scene=None
    # Material graph construction normally caches identical image paths.
    # Basis/clay/game materials in a preview must not pack/relabel a caller's
    # existing image datablock. Give this preview new image IDs only.
    old_graph_image=M._Graph.image
    preview_images={}
    def isolated_graph_image(graph,path,uv=None,*,linear_mask=False):
        key=(str(Path(path).resolve()),bool(linear_mask))
        img=preview_images.get(key)
        if img is None:
            img=bpy.data.images.load(key[0],check_existing=False)
            img.colorspace_settings.name='Non-Color' if linear_mask else 'sRGB'
            img.pack();preview_images[key]=img
        node=graph.node('ShaderNodeTexImage',Path(path).name)
        node.image=img;node.interpolation='Linear';node.extension='EXTEND'
        if uv is not None:graph.set(node.inputs['Vector'],uv)
        return node
    M._Graph.image=isolated_graph_image
    basis_proof=None
    try:
        if basis:
            # Original SetBasis(true) -> Bones.Restore(), Shapes.Clear(),
            # original iris, white tint, optional fangs/dark circle disabled.
            source=G.load_source(rig_profile=original.get('native53_rig_profile','human53'));scenes.append(source['scene'])
            ev=G.evaluate_geometry(source,p,basis=True);baked=G.build_baked_scene(ev,scene_name='__Native53_ViewBasis')
            basis_proof={'mode':'raw source native Basis restored',
                         'nonzero_native_keys':sum(abs(float(w))>1e-10 for d in ev['shape_driver']['mesh_weights'].values() for w in d.values()),
                         'original_rest_bones':len(ev['bone_names']),
                         'face53_extensions_applied':0,
                         'measured_height_cm':G.measure_geometry(ev)['height']}
            render_scene=baked['scene'];scenes.append(render_scene);objs=baked['objects']
            win.scene=render_scene
            plan=M.material_plan(p,basis=True,clay=clay)
            M.bind_blender_materials(objs,plan,preview=True)
            render_scene['native53_material_plan_json']=json.dumps(plan,ensure_ascii=False)
            origin='original source Basis: all 275 native keys zero, original bone rest, no Face53 extension'
        else:
            render_scene,mapping=_copy_current(original);scenes.append(render_scene)
            win.scene=render_scene
            objs={o.get('native53_role') or o.name.split('.')[0]:o for o in mapping.values() if o.type=='MESH'}
            if geometry_transform is not None:geometry_transform(objs)
            if clay:
                plan=M.material_plan(p,clay=True)
                M.bind_blender_materials(objs,plan,preview=True)
                render_scene['native53_material_plan_json']=json.dumps(plan,ensure_ascii=False)
            origin='actual committed edited native + Face53 geometry, isolated preview copy'
        if not parts:
            for n,o in objs.items():
                if n in FACE_PARTS:o.hide_render=True
        diagnostic=_diagnostic_visibility(objs,modes.get('hide_parts',[])) if parts else {'requested_hidden':modes.get('hide_parts',[]),'whole_modules_hidden':sorted(n for n in objs if n in FACE_PARTS),'lash_islands':{},'all_face_parts_hidden':True}
        render_scene['native53_preview_profile']=profile
        render_scene.view_layers[0].update()
        visible=sorted(n for n,o in objs.items() if not o.hide_render)
        # The shared renderer takes a frame name, but its camera callback is
        # replaced only for the duration of this isolated synchronous render.
        # This keeps all original shader/render isolation and comparison camera
        # support while supporting the source's additional joint crops.
        preview.camera_metadata=lambda *_args,**_kwargs:dict(camera)
        r=preview.render_view(bpy.context,str(output_path),'front',size,'face',profile,
                              skin_overlay=skin_overlay if not (basis or clay) else None,
                              **({'setup_extras':setup_extras} if setup_extras is not None else {}))
        return {**r,**camera,'preview_modes':modes,'visible_modules':visible,
                'geometry_origin':origin,'shader_profile_requested':requested,'shader_profile_actual':profile,'diagnostic_visibility':diagnostic,'visible_modules_are_object_flags_not_pixel_coverage':True,
                'source_materials':('original Studio math port; original raw textures and no reference iris' if basis else
                                    'original Studio clay math port (eye and brow/lash exceptions as source)' if clay else
                                    'committed source material plan and selected preview shader'),
                'basis_geometry_evidence':basis_proof,
                'committed_state_changed':False,'preview_only':True,'basis_export_supported':False}
    finally:
        preview.camera_metadata=old_camera
        M._Graph.image=old_graph_image
        win.scene=original
        _cleanup(before,scenes)

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    if len(args)!=6:
        raise ValueError('Usage: -- output.png view frame size shader_profile mode.json-string')
    path,view,frame,size,profile,mode=args
    opts=json.loads(mode)
    if not isinstance(opts,dict) or set(opts)-{'basis','clay','parts','hide_parts','skin_overlay','capture_identity'}:raise ValueError('Unexpected preview mode fields')
    # Compute actual input-content hash before cloning or changing materials.
    # The opt-in caller passes the existing rendering options unchanged.
    capture_identity=opts.pop('capture_identity',False)
    if type(capture_identity)is not bool:raise ValueError('capture_identity must be boolean')
    if capture_identity:
        from game_npr.model_identity import actual
        content=actual(bpy.context.scene)
    result=render_native_preview(bpy.context,path,view,int(size),frame,profile,**opts)
    if capture_identity:result['source_content_sha256']=content
    print('NATIVE53_VIEW_RESULT='+json.dumps(result,ensure_ascii=False,default=float),flush=True)
