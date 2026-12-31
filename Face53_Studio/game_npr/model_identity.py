"""Actual input-content identity common to preview and export Blender workers.
Raw .blend bytes contain process/serialization state and can differ on each real
rebuild; never assert equality of two files just from identical slider IDs.
This digest identifies the nine actual meshes and supported body rig rest/pose transforms,
polygon/UV/material assignments, skin weights and native material plan.
It is not an identity certificate for Unity's independently imported actor.
"""
import json,hashlib,struct
import numpy as np
from native53.geometry import MESH_NAMES

def actual(scene):
    h=hashlib.sha256(b'Face53-actual-capture-source/1\0')
    def msg(x):
        b=json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
        h.update(struct.pack('<Q',len(b)));h.update(b)
    def array(x,dtype='<f8'):
        a=np.ascontiguousarray(x,dtype=dtype)
        if not np.isfinite(a).all():raise ValueError('Nonfinite actual capture geometry')
        msg((str(a.dtype),list(a.shape)));h.update(a.tobytes())
    objs={o.get('native53_role'):o for o in scene.objects if o.type=='MESH' and o.get('native53_role') in MESH_NAMES}
    rigs=[o for o in scene.objects if o.type=='ARMATURE']
    if set(objs)!=set(MESH_NAMES) or len(rigs)!=1:
        raise ValueError('Unexpected actual capture mesh/rig inventory')
    from native53.rig_profile import identify
    profile=identify(rigs[0],scene)
    if profile=='human89':msg(('rigProfile',profile,scene['native53_rig_data_sha256']))
    for n in MESH_NAMES:
        o=objs[n];m=o.data;msg(n);msg(bool(o.hide_render));array(o.matrix_world)
        m.calc_loop_triangles();array([tuple(v.co)for v in m.vertices]);array([tuple(f.vertices)for f in m.loop_triangles],'<i8')
        msg([([int(v)for v in poly.vertices],int(poly.material_index),bool(poly.use_smooth))for poly in m.polygons])
        for lay in m.uv_layers:
            msg(lay.name);array([tuple(d.uv)for d in lay.data])
        msg([v.name for v in o.vertex_groups])
        msg([[(int(g.group),float(g.weight))for g in sorted(v.groups,key=lambda x:x.group)]for v in m.vertices])
        mats=[]
        for slot in o.material_slots:
            mat=slot.material
            label=(mat.get('native53_source_name') if mat else None) or slot.name.split('.')[0]
            mats.append(label)
        msg(mats)
    r=rigs[0];array(r.matrix_world)
    for b in sorted(r.data.bones,key=lambda x:x.name):
        msg([b.name,b.parent.name if b.parent else None]);array(b.matrix_local);array(r.pose.bones[b.name].matrix_basis)
    for k in ('native53_material_plan_json','native53_native_preset_json'):
        msg(k);msg(json.loads(scene[k])if k in scene else None)
    return h.hexdigest()
