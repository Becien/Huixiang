"""Independent Blender rest/rebind check for actual MCP-exported chest pose.
Usage: blender -b --python-exit-code 3 -P tools/verify_chest_pose_export.py -- fixtures-root report.json
"""
from pathlib import Path
import sys,json
import numpy as np
import bpy
from mathutils import Matrix
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(ROOT))
from native53.rig_profile import identify,contract
from native53.chest_pose import BONES
from native53.geometry import coords,transform_points

root,out=map(Path,sys.argv[sys.argv.index('--')+1:]);root=root/'human89'/'export';N=contract('human89')['boneNames']

def geometry(o,scene=None):
    if scene is not None:o=o.evaluated_get(scene.view_layers[0].depsgraph)
    return transform_points(coords(o.data.vertices),np.asarray(o.matrix_world,float))
def wmat(r):
    w=np.asarray(r.matrix_world,float)
    return {n:w@np.asarray(r.data.bones[n].matrix_local,float) for n in N}
def wt(o):
    a=np.zeros((len(o.data.vertices),89))
    for v in o.data.vertices:
        for g in v.groups:
            if g.weight>0:a[v.index,N.index(o.vertex_groups[g.group].name)]=g.weight
    return a

def fetch(path,cold=False):
    if not cold:bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        assert 'FINISHED' in bpy.ops.import_scene.fbx(filepath=str(path),use_custom_normals=True)
    sc=bpy.context.scene;r=next(x for x in sc.objects if x.type=='ARMATURE');assert identify(r)== 'human89'
    obs={o.get('native53_role',o.name):o for o in sc.objects if o.type=='MESH'}
    return sc,r,obs

def snapshot(path,cold=False):
    s,r,m=fetch(path,cold)
    return {'bones':wmat(r),'points':{n:geometry(o) for n,o in m.items()},'weights':{n:wt(o) for n,o in m.items()},
            'pose_rest':{n:float(np.linalg.norm(geometry(o,s)-geometry(o),axis=1).max()) for n,o in m.items()}}

a=root/'Fixture';b=root/'PoseFixture';pa=snapshot(a/'Native53_Character.blend');pb=snapshot(b/'Native53_Character.blend')
report={'bone_delta_mm':{n:float(np.linalg.norm(pa['bones'][n][:3,3]-pb['bones'][n][:3,3])*1000) for n in N}}
for n in N:
    if n not in BONES:assert np.max(abs(pa['bones'][n]-pb['bones'][n]))<1e-7,(n,np.max(abs(pa['bones'][n]-pb['bones'][n])))
assert all(report['bone_delta_mm'][n]>.1 for n in BONES)
for n in pa['weights']:
    assert np.array_equal(pa['weights'][n],pb['weights'][n]),n
    if n!='Body':assert np.max(abs(pa['points'][n]-pb['points'][n]))<2e-7,n
# Real Blender armature evaluation: animate original baked mesh to the new
# exported bind pose, independent of the code that computed the edited mesh.
s,r,m=fetch(a/'Native53_Character.blend')
for n in BONES:
    r.pose.bones[n].matrix=r.matrix_world.inverted()@Matrix(pb['bones'][n].tolist())
    s.view_layers[0].update()
q=geometry(m['Body'],s);e=np.linalg.norm(q-pb['points']['Body'],axis=1)*1000
report['independent_blender_pose_max_mm']=float(e.max());assert e.max()<.006,report
# Cold reload both real FBX exports. No vertex movement at their neutral bind;
# no additional bones/weights, and same baked coordinates as actual .blend.
for label,folder,ref in [('neutral',a,pa),('adjusted',b,pb)]:
    report[label]={}
    for file in ('Akagi_Base.fbx','Akagi_Combined.fbx'):
        got=snapshot(folder/file,True)
        err=max(float(np.linalg.norm(got['points'][n]-ref['points'][n],axis=1).max()*1000) for n in got['points'])
        w=max(float(np.abs(got['weights'][n]-ref['weights'][n]).max()) for n in got['weights'])
        heads=max(float(np.linalg.norm(got['bones'][n][:3,3]-ref['bones'][n][:3,3])*1000) for n in N)
        rest=max(got['pose_rest'].values())*1000
        assert err<.006 and w<2e-6 and heads<.006 and rest<.008,(err,w,heads,rest)
        report[label][file]={'maxGeometryMm':err,'maxWeightError':w,'maxHeadMm':heads,'neutralRebindMm':rest}
    meta=json.loads((folder/'export.json').read_text());assert meta['bones']==89
    report[label]['chest_pose']=meta['chestPose']
    assert (meta['chestPose'].get('changedVertices',0)>0)==(label=='adjusted')
print('PASS actual Blender evaluated bone motion / exported rest / cold FBX',json.dumps(report,ensure_ascii=False),flush=True)
out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
