"""Generate native Body UV atlas from a private Blender raw FBX import.
Usage: blender -b -t 1 --python tools/build_body_viewport_uv.py -- output.json
The output is a new file, never overwrites the production atlas or model.
"""
import base64
import json
import struct
import sys
from pathlib import Path
import bpy

ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio'
sys.path.insert(0,str(ROOT))
from native53.materials import role_material_name

def encode(values,format):
    return base64.b64encode(struct.pack('<'+str(len(values))+format,*values)).decode('ascii')

def main(target):
    atlas=json.loads((ROOT/'atelier13/viewport_uv.json').read_text(encoding='utf8'))
    atlas.pop('Body',None)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(ROOT/'assets/native_source/Art/Akagi_Customizable.fbx'),use_custom_normals=True)
    for name in ['Face','PointedEars','Eye_L','Eye_R','Brows','Lashes','Fangs','DarkCircle','Body']:
        obj=bpy.data.objects[name];mesh=obj.data;mesh.calc_loop_triangles()
        indices=[v for tri in mesh.loop_triangles for v in tri.vertices]
        uv=[round(float(v),8) for tri in mesh.loop_triangles for loop in tri.loops for v in mesh.uv_layers.active.data[loop].uv]
        materials=[role_material_name(name,obj.material_slots[tri.material_index].material.name) for tri in mesh.loop_triangles]
        if name!='Body':
            assert indices==atlas[name]['indices'],name+' triangle order mismatch'
            assert len(uv)==len(atlas[name]['uv']) and max(abs(x-y) for x,y in zip(uv,atlas[name]['uv']))<1e-6,name+' UV mismatch'
            assert materials==atlas[name]['material'],name+' slot mismatch'
        else:
            assert len(mesh.vertices)==17497 and len(indices)==92838 and len(uv)==185676 and set(materials)=={'AK_BodySkin'}
            atlas['Body']=dict(encoding='le-u16-f32/base64',indices=encode(indices,'H'),uv=encode(uv,'f'),material='AK_BodySkin')
    with target.open('x',encoding='utf8') as out:
        json.dump(atlas,out,ensure_ascii=False,separators=(',',':'))
    print('PASS source UV + all face triangle/material records; body 17497 vertices, 30946 triangles')

if __name__=='__main__':main(Path(sys.argv[-1]))
