"""Rebuild the render mesh atlas deterministically from the canonical source FBX.
blender -b -t 1 --python tools/build_body_viewport_uv.py -- NEW_output.json
"""
import base64,json,sys
from pathlib import Path
import numpy as np,bpy
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(ROOT))
from native53.materials import role_material_name
from native53.body_topology import plan
from native53.neck_retopo import retile_face
def encode(values,fmt):return base64.b64encode(np.asarray(values,dtype=fmt).tobytes()).decode('ascii')
def main(target,seed=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(ROOT/'assets/native_source/Art/Akagi_Customizable.fbx'),use_custom_normals=True)
    atlas=json.loads(Path(seed or ROOT/'atelier13/viewport_uv.json').read_text('utf8'))
    if not {'rings','anchors'}<=atlas.keys():raise ValueError('missing eyelid anchor metadata in the source atlas')
    for name in ['Face','PointedEars','Eye_L','Eye_R','Brows','Lashes','Fangs','DarkCircle','Body']:
        obj=bpy.data.objects[name];mesh=obj.data;mesh.calc_loop_triangles()
        inds=np.array([t.vertices[:] for t in mesh.loop_triangles],dtype=np.int32)
        uv=np.array([[mesh.uv_layers.active.data[i].uv[:] for i in t.loops] for t in mesh.loop_triangles]).reshape(-1,2)
        mats=[role_material_name(name,obj.material_slots[t.material_index].material.name) for t in mesh.loop_triangles]
        if name=='Body':
            p=plan(inds);assert set(mats)=={'AK_BodySkin'}
            atlas[name]={'encoding':'le-u16-f32/base64','indices':encode(p.tri,'<u2'),'uv':encode(p.corners(uv),'<f4'),'material':mats[0]}
        else:
            record=atlas[name]
            if name=='Face':
                inds,take=retile_face(inds);uv=uv[take].reshape(-1,2)
                record.update(indices=inds.ravel().tolist(),uv=np.round(uv,7).ravel().tolist(),material=mats)
            elif record['indices']!=inds.ravel().tolist() or record['material']!=mats or not np.allclose(np.asarray(record['uv']).reshape(-1,2),uv,rtol=0,atol=1e-6):
                raise ValueError(name+' canonical UV/slot mismatch')
    with Path(target).open('x',encoding='utf8') as out:json.dump(atlas,out,ensure_ascii=False,indent=2);out.write('\n')
    print('PASS migrated local Body/Face UV charts from FBX and checked other roles')
if __name__=='__main__':main(*sys.argv[sys.argv.index('--')+1:])
