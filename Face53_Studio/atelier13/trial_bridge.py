"""Ephemeral fitting guides for judging the *actual* socket shape.
No input files, Blender state or persistent geometry are accepted from callers."""
import numpy as np
from . import fields13,schema
def fitting(v,lash=None,*,charts=None,closure=0.):
    from . import trial_parts
    v=np.array(v,float,copy=True).reshape(-1,3)
    if v.shape!=(1351,3)or not np.isfinite(v).all():raise ValueError('当前头部数据不符合绘相面部索引。')
    if type(closure) not in (int,float) or not 0.<=closure<=1.:
        raise ValueError('合睑预览必须在 0 到 1 之间。')
    guides=trial_parts.generate(v,fields13.phys_rings(schema.params()),lash=schema.lash_guide(lash),closure=closure)
    if charts is not None:charts.update(guides['Lashes'].get('charts',{}))
    if not guides:raise ValueError('未能生成试戴件。')
    out={}
    for name,g in guides.items():
        a=np.asarray(g['v'],dtype=float);t=np.asarray(g['t']);rgb=np.asarray(g['rgb'],dtype=float)
        if a.ndim!=2 or a.shape[1]!=3 or not np.isfinite(a).all() or rgb.shape!=a.shape or not np.isfinite(rgb).all():
            raise ValueError('试戴件坐标或颜色错误。')
        if t.dtype.kind not in 'iu' or t.ndim!=2 or t.shape[1]!=3 or not len(t) or t.min()<0 or t.max()>=len(a):
            raise ValueError('试戴件索引错误。')
        out['Study_'+name]=a,t,np.clip(rgb,0,255)
    return out
def for_web(session,request):
    # Use the same requested controls as the server preview. Never take arbitrary world coordinates.
    with session.lock:
        stamp=request['stamp'];c=session._live(stamp)
        if type(request.get('before',False))is not bool:raise ValueError('请传入布尔值。')
        if request.get('before'):points=c['seed']['mesh']['Face']
        elif 'values' in request:
            points=session.draft(stamp,request['values'])['xyz']
        else:points=c.get('anchor',c['stage'])['mesh']['Face']
        guide=(c['seed']['recipe'].get('lashGuide')if request.get('before') else request.get('lashes',c['stage']['recipe'].get('lashGuide')))
        if request.get('checkLashes'):
            style=schema.lash_guide(guide)
            if not style:raise ValueError('缺少可试配的睫型。')
            fitting(points,style)
            return dict(stamp=stamp,lashGuide=style)
        charts={}
        items=fitting(points,guide,charts=charts,closure=0. if request.get('before') else request.get('closure',0.))
        return dict(stamp=stamp,**({'lashChart':charts} if charts else {}),parts={name:dict(v=a.round(4).ravel().tolist(),t=t.ravel().tolist(),
                    color=np.rint(rgb).astype('u1').ravel().tolist())for name,(a,t,rgb)in items.items()})
def for_blender(points,lash=None):
    import bpy
    items=fitting(points,lash)
    def place(scene,objects,data):
        ink=bpy.data.materials.new('HX · Eye guide')
        data.append((bpy.data.materials,ink))
        ink.use_nodes=True
        tr=ink.node_tree;tr.nodes.clear()
        rgb=tr.nodes.new('ShaderNodeVertexColor');rgb.layer_name='Trial'
        tint=tr.nodes.new('ShaderNodeEmission')
        output=tr.nodes.new('ShaderNodeOutputMaterial')
        tr.links.new(rgb.outputs['Color'],tint.inputs['Color'])
        tr.links.new(tint.outputs['Emission'],output.inputs['Surface'])
        for name,(v,tri,c)in items.items():
            me=bpy.data.meshes.new(name);data.append((bpy.data.meshes,me))
            me.from_pydata((v*.001).tolist(),[],tri.tolist());me.update()
            attr=me.color_attributes.new(name='Trial',type='FLOAT_COLOR',domain='POINT')
            s=c/255.;linear=np.where(s<.04045,s/12.92,((s+.055)/1.055)**2.4)
            attr.data.foreach_set('color',np.column_stack((linear,np.ones(len(v)))).astype('f').ravel())
            me.materials.append(ink)
            ob=bpy.data.objects.new(name,me);objects.append(ob);scene.collection.objects.link(ob)
        scene.view_layers[0].update()
    return place
