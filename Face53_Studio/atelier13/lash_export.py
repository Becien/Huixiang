"""Editable studio source, verified after reopening in a factory Blender.

All input is generated from the stamped face. The character rig and native
export are deliberately kept separate. The two upper objects have one test
slider apiece; native Blender F-curves couple only that eye's study pieces.
"""
import json
from pathlib import Path
import tempfile

import bpy
import numpy as np

from . import lash_form, fields13, schema

ART='01 睫毛 · 主带与副睫'
REFERENCE='02 参考 · 可整组隐藏或删除'
TINT='Trial'
DRIVE='合睑预览'
SHUT=('合睑 25%', '半闭', '合睑 75%', '闭眼')
TIMES=(0.,.25,.5,.75,1.)
NOTE='睫毛独立源件，单位米，未绑骨。上睫对象的自定义属性“合睑预览”同时控制该眼睫片和示意睑，0 睁眼、0.5 半闭、1 闭眼。修形键可独立调整。'
REFNOTE='脸、眼面、眉、睑褶和合睑示意面只供对位，整组可移除。示意闭合不替代角色的表情绑定与实测。'
def check(ok,message):
    if not ok:raise ValueError(message)

def _packet(face,settings,t=0.):
    return lash_form.generate(face,fields13.phys_rings(schema.params()),settings,t,covers=True)

def packets(face,guide):
    base=_packet(face,guide)
    for item in base['pieces']+base['covers']:item['keys']={}
    for label,t in zip(SHUT,TIMES[1:]):
        result=_packet(face,guide,t)
        for part in ('pieces','covers'):
            for src,new in zip(base[part],result[part],strict=True):
                check(src['name']==new['name'] and src['polys']==new['polys'],'合睑时拓扑发生变化')
                src['keys'][label]=new['v']
    for label,axis,value in (('弧高增加','arch',.04),('弧高降低','arch',-.04),
                             ('覆盖增加','seat',.035),('覆盖减少','seat',-.015)):
        settings={**guide,'eyes':{k:{**v,axis:value} for k,v in guide['eyes'].items()}}
        result=_packet(face,settings)
        for src,new in zip(base['pieces'],result['pieces'],strict=True):
            check(src['polys']==new['polys'],'调内缘时拓扑发生变化')
            if np.max(abs(src['v']-new['v']))>1.e-5:src['keys'][label]=new['v']
    for name,key,target in (('细线','weight',-1.),('加厚','weight',1.),
                            ('提尾','angle',1.),('延长','length',1.),
                            ('开扇','fan',1.),('轻下睫','lower',-1.)):
        if guide[key]==target:continue
        result=_packet(face,{**guide,key:target})
        for src,new in zip(base['pieces'],result['pieces'],strict=True):
            check(src['polys']==new['polys'],'修形时拓扑发生变化')
            if np.max(abs(src['v']-new['v']))>1.e-5:src['keys'][name]=new['v']
    return base

def motion(block,controller,values):
    # Built-in interpolated keys only. No code, auto-run or Python driver.
    curve=block.driver_add('value')
    curve.driver.type='AVERAGE'
    var=curve.driver.variables.new()
    var.type='SINGLE_PROP';var.name='closure'
    var.targets[0].id=controller
    var.targets[0].data_path='["'+DRIVE+'"]'
    for modifier in list(curve.modifiers):curve.modifiers.remove(modifier)
    for x,y in zip(TIMES,values):
        key=curve.keyframe_points.insert(x,y)
        key.interpolation='LINEAR'
    curve.update()

def _texture(mesh,packet):
    # Per-component 0..1 rails for re-packing. Split the cyclic seam at
    # the bottom of a solid tuft, leaving no UV bridge across its back.
    layer=mesh.uv_layers.new(name='LashLocal')
    for face in mesh.polygons:
        ids=list(face.vertices)
        uv=packet['uv'][ids].copy()
        if '副睫' in packet['label'] and packet.get('section',2)>2:
            count=packet['section']
            coords=np.asarray(ids)%count
            if 0 in coords and count-1 in coords:coords[coords==0]=count
            uv[:,1]=coords/count
            if len(ids)==3:
                tip=ids.index(len(packet['v'])-1)
                uv[tip,1]=np.mean(np.delete(uv[:,1],tip))
        for loop,pair in zip(face.loop_indices,uv):layer.data[loop].uv=pair

def edit_addons(packets):
    for p in packets['pieces']+packets['covers']:
        label=p['name'];ob=bpy.data.objects[label]
        if p['label']=='上睫':
            ob[DRIVE]=0.
            ob.id_properties_ui(DRIVE).update(min=0.,max=1.,soft_min=0.,soft_max=1.,description='控制这一眼的上下睫、副睫和示意睑')
        if '示意' not in p['label']:_texture(ob.data,p)
        ob.shape_key_add(name='Basis',from_mix=False)
        for name,points in p['keys'].items():
            key=ob.shape_key_add(name=name,from_mix=False)
            key.value=0.
            key.data.foreach_set('co',(points*.001).astype('f').ravel())
    for p in packets['pieces']+packets['covers']:
        keys=bpy.data.objects[p['name']].data.shape_keys.key_blocks
        ctrl=bpy.data.objects['上睫'+p['name'][-2:]]
        for i,label in enumerate(SHUT,1):
            motion(keys[label],ctrl,[float(i==j) for j in range(len(TIMES))])

def _verify_motion(packets):
    scene=bpy.context.scene
    controls=[scene.objects['上睫.'+suffix] for suffix in ('R','L')]
    for first,second in [*zip(TIMES,TIMES[1:]+(0.,)),(0.,0.)]:
        for ob,t in zip(controls,(first,second)):ob[DRIVE]=t;ob.update_tag()
        bpy.context.view_layer.update()
        graph=bpy.context.evaluated_depsgraph_get()
        for p in packets['pieces']+packets['covers']:
            obj=scene.objects[p['name']]
            value=first if p['eye']=='left' else second
            want=(p['v'] if value==0 else p['keys'][SHUT[TIMES.index(value)-1]])*.001
            observed=np.empty(want.shape,dtype='f')
            obj.evaluated_get(graph).data.vertices.foreach_get('co',observed.ravel())
            check(np.allclose(observed,want,atol=2.e-7,rtol=0.),p['name']+' 合睑联动未匹配 '+str(value))
    check(not bpy.data.texts,'独立源件不携带脚本')

def verify(packets,meshes,guide,face_sha,rgba):
    scene=bpy.context.scene
    check(set(scene.objects.keys())=={m[1] for m in meshes} and
          set(scene.collection.children.keys())=={ART,REFERENCE} and scene['face_sha']==face_sha and
          json.loads(scene['lashGuide'])==guide and scene.unit_settings.scale_length==1.,
          '睫毛源件的集合、身份或单位不符')
    counts={};owners={p['name']:p for p in packets['pieces']+packets['covers']}
    for group,name,xyz,faces,colors,zones in meshes:
        obj=scene.objects[name];mesh=obj.data
        check(not obj.parent and not obj.modifiers and not obj.animation_data and
              list(obj.users_collection)==[scene.collection.children[group]],name+' 层级已变')
        co=np.array([v.co[:] for v in mesh.vertices])
        check(np.array_equal(co,(xyz*.001).astype('f')) and
              [tuple(p.vertices) for p in mesh.polygons]==[tuple(f) for f in faces],
              name+' 源件顶点或面序已变')
        attr=mesh.color_attributes[TINT]
        check(np.array_equal([v.color[:] for v in attr.data],rgba(colors)),name+' 点色已变')
        for zone,ids in zones.items():
            gi=obj.vertex_groups[zone].index
            actual=[x.index for x in mesh.vertices if any(m.group==gi for m in x.groups)]
            check(np.array_equal(np.unique(ids),actual),name+' 选区已变')
        if name not in owners:continue
        p=owners[name];keys=mesh.shape_keys.key_blocks
        check(list(keys.keys())==['Basis',*p['keys']],name+' 形态键不符')
        for label,v in p['keys'].items():
            data=np.empty(v.shape,dtype='f')
            keys[label].data.foreach_get('co',data.ravel())
            check(np.array_equal(data,(v*.001).astype('f')),name+' 修形键改变')
        if group!=ART:continue
        check(len(co)-len(mesh.edges)+len(faces)==1 and len(np.unique(co,axis=0))==len(co),
              name+' 孤点、重合或异常拓扑')
        check(mesh.uv_layers.active and mesh.uv_layers.active.name=='LashLocal',name+' 缺少局部UV')
        idx=np.asarray([tri.vertices[:] for tri in mesh.loop_triangles])
        a,b,c=co[idx].transpose(1,0,2)
        normal=np.cross(b-a,c-a)
        check(len(idx)==len(p['t']) and np.all(np.linalg.norm(normal,axis=1)>1.e-15),name+' 退化面')
        if p['label'] in ('上睫','下睫'):
            check(np.all(normal[:,1]<0.),name+' 主带折返')
        counts[name]=dict(vertices=len(co),quads=sum(len(f)==4 for f in faces),
                          triangles=sum(len(f)==3 for f in faces),triEquivalent=len(idx),keys=list(p['keys']))
    _verify_motion(packets)
    return counts
