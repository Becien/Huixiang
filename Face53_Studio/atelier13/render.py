"""A per-frame Cycles render from a committed shape, using its real native materials."""
import sys,runpy,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
runpy.run_path(str(ROOT/'runtime_source_bootstrap.py'))['install'](ROOT)
sys.path.insert(0,str(ROOT))
import bpy
from native53 import view_modes
from face53 import preview
from atelier13 import engine
def matte(scene,objects,data):
    # Isolated render override. Backfaces are dark inside the head.
    # No extra outline, cutout card, orbit texture or fake aperture is drawn.
    m=bpy.data.materials.new('Rim study')
    data.append((bpy.data.materials,m));m.use_nodes=True
    tree=m.node_tree;tree.nodes.clear()
    add=tree.nodes.new
    geom=add('ShaderNodeNewGeometry')
    tone=add('ShaderNodeVectorMath');tone.operation='DOT_PRODUCT';tone.inputs[1].default_value=(-.25,-.86,.41)
    light=add('ShaderNodeMapRange');light.inputs[1].default_value=-1;light.inputs[2].default_value=1
    light.inputs[3].default_value=.65;light.inputs[4].default_value=1.
    mix=add('ShaderNodeMixRGB');mix.inputs[1].default_value=(.91,.788,.695,1)
    # A ray can pass through both sockets. Keep the background darker
    # than skin but distinct from the inner head, so the far limb of
    # the aperture is legible at oblique angles. No outline is drawn.
    inner=(.029,.062,.099,1.)
    mix.inputs[2].default_value=inner
    strength=add('ShaderNodeMath');strength.operation='MAXIMUM'
    camera=[link.from_node for node in scene.world.node_tree.nodes
            if node.type=='MIX_SHADER' for link in node.inputs[2].links
            if link.from_node.type=='BACKGROUND']
    if len(camera)!=1:raise ValueError('无法取得眼眶观察背景。')
    camera[0].inputs['Color'].default_value=(.103,.145,.199,1.)
    em=add('ShaderNodeEmission')
    out=add('ShaderNodeOutputMaterial')
    for a,b in ((geom.outputs['Normal'],tone.inputs[0]),(tone.outputs['Value'],light.inputs[0]),
        (light.outputs[0],strength.inputs[0]),(geom.outputs['Backfacing'],strength.inputs[1]),
        (strength.outputs[0],em.inputs['Strength']),(geom.outputs['Backfacing'],mix.inputs[0]),
        (mix.outputs[0],em.inputs[0]),(em.outputs[0],out.inputs[0])):tree.links.new(a,b)
    # Leave ear and body materials untouched. The far ear can be seen
    # through an empty aperture at 35-60 degrees. Omit only the separate
    # ears in this diagnostic view, on scene copies after setting the camera.
    selected=0
    for ob in objects:
        if ob.type!='MESH':continue
        if ob.get('native53_role')=='PointedEars':
            ob.hide_render=True
            continue
        if ob.get('native53_role')!='Face':continue
        for slot in ob.material_slots:
            slot.link='OBJECT';slot.material=m
        selected+=1
    if selected!=1:raise ValueError('未找到唯一的实拍脸部副本。')
def main():
    path,yaw,size,clay,parts,*flags=sys.argv[sys.argv.index('--')+1:]
    frame=flags[1] if len(flags)>1 else 'face'
    if frame not in ('face','full','half','torso','hands','feet','wrist','elbow','knee'):raise ValueError('invalid preview frame')
    flags=flags[:1]
    guide=flags==['1'];socket=flags==['2']
    anchor='front'if frame in ('face','full')else {0:'front',40:'threeQuarter',90:'side'}[float(yaw)]
    scene=bpy.context.scene;stored=json.loads(scene['huixiang_positions'])
    items,_=engine.w.obtain()
    if engine.digest(items)!=stored:raise ValueError('提交位置与预览源不符。')
    extras={'setup_extras':matte}if socket else{}
    if guide:
        if clay=='1' or parts!='1':raise ValueError('试戴请使用带五官的着色模式。')
        from atelier13.trial_bridge import for_blender
        face=engine.w.world(items['Face'])
        if 'lowerFace'in json.loads(scene['huixiang_recipe']):
            from atelier13.lower_core import locked_guide
            face=locked_guide(scene)
        extras=dict(hide_parts=['Brows','Eyes','LashMain','UpperCrease','DarkCircle'],
                    setup_extras=for_blender(face,json.loads(scene['huixiang_recipe']).get('lashGuide')))
    from native53.neck_surface import materialize
    def display_surface(objs):
        from native53 import open_head
        materialize(objs['Face'])
        open_head.materialize(objs['Face'])
    old=preview.VIEWS['front']
    preview.VIEWS['front']=float(yaw)
    try:
        data=view_modes.render_native_preview(bpy.context,str(path),anchor,int(size),frame,'native_original_math',
                                  basis=False,clay=clay=='1',parts=parts=='1'and not socket,geometry_transform=display_surface,**extras)
    finally:preview.VIEWS['front']=old
    if abs(data['yaw_deg']-float(yaw))>1.e-6 or engine.digest(items)!=stored:raise ValueError('相机或几何校验未通过。')
    print('HUIXIANG_RENDER',data['yaw_deg'],data['ortho_scale'],flush=True)
if __name__=='__main__':main()
