"""Reproducible orthographic character-head preview, isolated from the editable scene.

Requires Blender. Both desktop and automation use this entry point.
All three cameras orbit the same fixed center of the source rig.  A rendered
preview never edits an object/material/world belonging to the input scene.
"""
import math,json
from pathlib import Path
import bpy
from mathutils import Vector
VIEWS = {"front": 0., "threeQuarter": 40., "side": 90.}

def _pick_face(scene):
    face = [o for o in scene.objects if o.type=="MESH" and "face" in o.name.lower()
            and not any(w in o.name.lower() for w in ("brow","lash","eyeball","facialpart","faceparts"))]
    if face:
        return max(face,key=lambda o:len(o.data.vertices))
    head = [o for o in scene.objects if o.type=="MESH" and "Head" in o.vertex_groups]
    if not head: raise ValueError("No registered face mesh found")
    return max(head,key=lambda o:sum(any(o.vertex_groups[g.group].name=="Head" and g.weight>.5 for g in v.groups) for v in o.data.vertices))

def _cam_spec(scene):
    # Bind preview to undeformed skin geometry (stored by the template), not
    # to live local bounds: moving the cheek must not secretly recenter or zoom.
    if "face53_preview_target" in scene and "face53_preview_scale" in scene:
        return tuple(float(v) for v in scene["face53_preview_target"]),float(scene["face53_preview_scale"])
    obj=_pick_face(scene)
    coords = obj.data.vertices
    # Check the property used by the binding implementation; a future host can
    # persist an explicit camera on scene via the two properties above.
    rest = next((attr for attr in obj.data.attributes if attr.data_type=="FLOAT_VECTOR" and attr.domain=="POINT" and
                 ("rest" in attr.name.lower() or "neutral" in attr.name.lower())),None)
    if rest:
        points=[obj.matrix_world @ v.vector for v in rest.data]
    else:
        points=[obj.matrix_world @ v.co for v in coords]
    z=sorted(p.z for p in points)
    x=sorted(p.x for p in points)
    y=sorted(p.y for p in points)
    z0,z1=z[int(len(z)*.004)],z[int(len(z)*.998)]
    width=x[-1]-x[0]; height=z1-z0
    # Off-center by a small fixed amount to show the neck attachment without
    # reducing the front-view eye size. Never alter scale per camera.
    return ((x[0]+x[-1])/2,(y[0]+y[-1])/2,z0+height*.51), max(height*1.21,width*1.23)

def full_spec(scene):
    coords=[o.matrix_world @ v.co for o in scene.objects if o.type=='MESH' and not o.hide_render for v in o.data.vertices]
    if not coords:raise ValueError('No actual body mesh')
    lo=[min(p[i] for p in coords) for i in range(3)];hi=[max(p[i] for p in coords) for i in range(3)]
    w=max(hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])
    return tuple((a+b)/2 for a,b in zip(lo,hi)),1.12*w

def camera_metadata(context,view,frame='face'):
    if view not in VIEWS: raise ValueError("view must be front, threeQuarter or side")
    if frame not in ("face","full"):raise ValueError("Unknown preview frame")
    target,extent=(_cam_spec(context.scene) if frame=="face" else full_spec(context.scene))
    theta=math.radians(VIEWS[view]);d=max(1.5,extent*6.)
    camera=(target[0]+d*math.sin(theta),target[1]-d*math.cos(theta),target[2])
    return {"projection":"orthographic","view":view,"frame":frame,"yaw_deg":VIEWS[view],
            "camera_xyz":list(camera),"target_xyz":list(target),"ortho_scale":extent,
            "source_materials":"original albedo, alpha, iris emission; non-destructive 3-band toon preview","display":"sRGB Standard",
            "renderer":"Cycles CPU","seed":11}

def _preview_transparent(src):
    """Only used for a material explicitly tagged on an isolated preview copy."""
    mat=bpy.data.materials.new('__F53_DIAGNOSTIC_HIDE_'+src.name);mat.use_nodes=True
    N=mat.node_tree.nodes;L=mat.node_tree.links;N.clear()
    tr=N.new('ShaderNodeBsdfTransparent');out=N.new('ShaderNodeOutputMaterial');L.new(tr.outputs[0],out.inputs['Surface'])
    return mat

def _toon_copy(src):
    """Temporary material: original UV/images/alpha/emissive linked into a 3-band NPR response."""
    mat=src.copy();mat.name="__F53_TOON_"+src.name
    if not mat.use_nodes:return mat
    tree=mat.node_tree;N=tree.nodes;L=tree.links
    p=next((n for n in N if n.type=="BSDF_PRINCIPLED"),None);out=next((n for n in N if n.type=="OUTPUT_MATERIAL" and n.is_active_output),None)
    if p is None or out is None:return mat
    def feed(source,target):
        if source.is_linked:L.new(source.links[0].from_socket,target)
        else:target.default_value=source.default_value
    geom=N.new("ShaderNodeNewGeometry")
    v=N.new("ShaderNodeVectorMath");v.operation="DOT_PRODUCT";L.new(geom.outputs["Normal"],v.inputs[0])
    vv=Vector((-.42,-.70,.66)).normalized();v.inputs[1].default_value=vv
    ramp=N.new("ShaderNodeValToRGB");cr=ramp.color_ramp;cr.interpolation="EASE";L.new(v.outputs["Value"],ramp.inputs[0])
    # Smooth discrete transition, more gentle on ocular parts than face shell.
    ocular=("Iris" in src.name or "Brow" in src.name or "Lash" in src.name or "Features" in src.name)
    cols=((.84,.85,.90),(.94,.94,.98),(1.,1.,1.)) if ocular else ((.70,.66,.69),(.87,.85,.86),(1.,1.,1.))
    cr.elements[0].position=0.;cr.elements[0].color=(*cols[0],1.)
    cr.elements[1].position=1.;cr.elements[1].color=(*cols[2],1.)
    for loc,ix in ((.07,0),(.27,1),(.41,1),(.68,2)):
        e=cr.elements.new(loc);e.color=(*cols[ix],1.)
    mul=N.new("ShaderNodeMixRGB");mul.blend_type="MULTIPLY";mul.inputs[0].default_value=1.
    from .native_materials import tinted_albedo_for_preview
    source=tinted_albedo_for_preview(mat,p,tree)
    if source is None:feed(p.inputs["Base Color"],mul.inputs[1])
    else:L.new(source,mul.inputs[1])
    L.new(ramp.outputs["Color"],mul.inputs[2])
    col=mul.outputs[0]
    orig_em=p.inputs.get("Emission Color")
    if orig_em and orig_em.is_linked:
        add=N.new("ShaderNodeMixRGB");add.blend_type="ADD";add.inputs[0].default_value=float(p.inputs["Emission Strength"].default_value)
        L.new(col,add.inputs[1]);feed(orig_em,add.inputs[2]);col=add.outputs[0]
    em=N.new("ShaderNodeEmission");L.new(col,em.inputs["Color"]);shader=em.outputs[0]
    # FBX eyelashes sometimes carry a nearly-opaque alpha map; preserve it.
    alpha=p.inputs.get("Alpha")
    if alpha and (alpha.is_linked or alpha.default_value<.9999):
        mix=N.new("ShaderNodeMixShader");trans=N.new("ShaderNodeBsdfTransparent")
        feed(alpha,mix.inputs[0]);L.new(trans.outputs[0],mix.inputs[1]);L.new(shader,mix.inputs[2]);shader=mix.outputs[0]
    L.new(shader,out.inputs['Surface'])
    return mat

def render_view(context, output_path, view='front', size=768, frame='face', shader_profile=None,skin_overlay=None, *, setup_extras=None):
    if type(size) is not int or not 64<=size<=4096: raise ValueError("size must be an integer [64,4096]")
    output_path=Path(output_path).expanduser().resolve()
    if output_path.suffix.lower()!=".png": raise ValueError("preview output requires .png extension")
    spec=camera_metadata(context,view,frame); target=Vector(spec["target_xyz"]); size_world=spec["ortho_scale"]
    src=context.scene; shader_profile=shader_profile or ('native_original_math' if src.get('native53_native_baked') else 'legacy_texture_npr')
    if shader_profile not in ('legacy_texture_npr','native_original_math'): raise ValueError('Unknown preview shader profile')
    if skin_overlay:raise ValueError('仅支持原生材质预览。')
    so=None;skin_row=None
    scene=bpy.data.scenes.new("__F53_PREVIEW_TMP"); spawned=[]; datablocks=[]
    try:
        # Link the original IDs unchanged, including their deformation chain.
        # Lights/cameras/volumes do not enter the canonical comparison scene.
        toon={}; copied=[]
        for o in src.objects:
            if o.hide_render: continue
            if o.type in {"ARMATURE","EMPTY"}: scene.collection.objects.link(o)
            if o.type=="MESH":
                oo=o.copy();oo.name="__F53_SHOW_"+o.name;spawned.append(oo);scene.collection.objects.link(oo);copied.append((o,oo))
                for slot,original_slot in zip(oo.material_slots,o.material_slots):
                    orig=original_slot.material
                    if not orig:continue
                    if shader_profile=='azur_source_forward':continue
                    if orig not in toon:
                        if skin_row and shader_profile=='native_original_math' and orig.get('native53_source_name')=='AK_Complexion':
                            from native53.materials import create_preview_material,SOURCE_ROOT
                            row=json.loads(src['native53_material_plan_json'])['materials']['AK_Complexion'];row={**row,'skin_overlay':skin_row};toon[orig]=create_preview_material(row,SOURCE_ROOT);datablocks.append((bpy.data.materials,toon[orig]))
                        else:toon[orig]=_preview_transparent(orig) if orig.get('face53_preview_hidden') else (orig.copy() if shader_profile=='native_original_math' else _toon_copy(orig));datablocks.append((bpy.data.materials,toon[orig]))
                    slot.link='OBJECT';slot.material=toon[orig]
        cam=bpy.data.cameras.new("__F53_PREVIEW_CAMERA")
        datablocks.append((bpy.data.cameras,cam))
        co=bpy.data.objects.new(cam.name,cam);spawned.append(co);scene.collection.objects.link(co)
        co.location=spec["camera_xyz"];co.rotation_euler=(target-co.location).to_track_quat('-Z','Y').to_euler()
        cam.type="ORTHO";cam.ortho_scale=size_world;cam.clip_start=.005;cam.clip_end=max(size_world*20,12.);scene.camera=co
        if shader_profile=='native_original_math':spec['source_materials']='Original Human53 source material equations port; not Unity GPU render'
        spec['shader_profile']=shader_profile;spec['skin_overlay_state']=so;spec['skin_overlay_applied']=bool(skin_row)
        world=bpy.data.worlds.new("__F53_PREVIEW_WORLD");datablocks.append((bpy.data.worlds,world))
        world.use_nodes=True;scene.world=world
        nodes=world.node_tree.nodes; bg=nodes.get("Background")
        # Two independent world paths: ambient fill on the skin vs. sRGB gray backdrop.
        bg.inputs['Color'].default_value=(1.,.98,.96,1);bg.inputs['Strength'].default_value=.45
        lightpath=nodes.new('ShaderNodeLightPath'); cam_bg=nodes.new("ShaderNodeBackground")
        cam_bg.inputs['Color'].default_value=(.83,.86,.91,1.);cam_bg.inputs['Strength'].default_value=1.
        mix=nodes.new("ShaderNodeMixShader")
        for f,t in ((lightpath.outputs['Is Camera Ray'],mix.inputs[0]),(bg.outputs[0],mix.inputs[1]),(cam_bg.outputs[0],mix.inputs[2]),
                     (mix.outputs[0],nodes.get("World Output").inputs["Surface"])):
            world.node_tree.links.new(f,t)
        # Gentle, fixed, author-friendly lighting; no reorientation when the
        # camera moves. A shader that is already unlit is kept unlit.
        for amt,offset,radius in ((2.4,(-1.,-1.8,2.1),1.25),(.95,(1.4,-1.1,.7),1.15),(.8,(.5,1.,1.3),.9)):
            lamp=bpy.data.lights.new("__F53_PREVIEW_LIGHT","AREA");datablocks.append((bpy.data.lights,lamp))
            lo=bpy.data.objects.new(lamp.name,lamp);spawned.append(lo);scene.collection.objects.link(lo)
            lo.location=target+Vector(offset)*size_world*2.2
            lo.rotation_euler=(target-lo.location).to_track_quat('-Z','Y').to_euler()
            lamp.energy=amt*size_world**2*85.;lamp.shape='DISK';lamp.size=radius*size_world*2.2
        scene.frame_set(src.frame_current,subframe=src.frame_subframe)
        scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=7 if size<=512 else 12
        scene.cycles.seed=11;scene.cycles.use_denoising=False;scene.cycles.transparent_max_bounces=10
        scene.cycles.max_bounces=3;scene.cycles.diffuse_bounces=1;scene.render.film_transparent=False
        scene.view_settings.view_transform="Standard"
        scene.view_settings.look="None";scene.view_settings.exposure=0.;scene.view_settings.gamma=1.
        scene.render.resolution_x=size;scene.render.resolution_y=size;scene.render.resolution_percentage=100
        scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB';scene.render.image_settings.color_depth='8'
        output_path.parent.mkdir(parents=True,exist_ok=True);scene.render.filepath=str(output_path)
        # Optional accessories live exclusively in this disposable render scene.
        if setup_extras is not None:
            setup_extras(scene,spawned,datablocks)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        if not output_path.is_file() or output_path.stat().st_size<100: raise RuntimeError("No PNG was produced")
        return {**spec,"size_px":[size,size],"path":str(output_path)}
    finally:
        bpy.data.scenes.remove(scene)
        for obj in reversed(spawned):
            if obj.name in bpy.data.objects: bpy.data.objects.remove(obj,do_unlink=True)
        for group,data in reversed(datablocks):
            if data.name in group: group.remove(data)
