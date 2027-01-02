"""Run with Blender, -- <app-root> <shared-fixture-root> <report.json>.
Reads only the fixture. Actual FBX cold import proves hierarchy, skin and poses.
"""
from pathlib import Path
from runpy import run_path
import sys,json,hashlib
import numpy as np
import bpy
from mathutils import Quaternion,Vector,Matrix
root,fixtures,out=map(Path,sys.argv[sys.argv.index('--')+1:])
app=root/'Face53_Studio';sys.path.insert(0,str(app));run_path(str(app/'runtime_source_bootstrap.py'))['install'](app)
from native53.geometry import load_source,evaluate_geometry,build_baked_scene,coords,transform_points
from native53.state import default_preset,NativeState
from native53.rig_profile import contract,identify,manifest

def vertices(o,scene,evaluated=False):
    if evaluated:o=o.evaluated_get(scene.view_layers[0].depsgraph)
    return transform_points(coords(o.data.vertices),np.asarray(o.matrix_world,float))
def weights(o,names):
    mat=np.zeros((len(o.data.vertices),len(names)))
    for v in o.data.vertices:
        for g in v.groups:
            if g.weight>0:mat[v.index,names.index(o.vertex_groups[g.group].name)]=g.weight
    return mat
def bones(rig,names):
    M=np.array(rig.matrix_world)
    return np.array([M@np.array(rig.data.bones[n].matrix_local) for n in names])
def local_bones(rig,names):
    W=bones(rig,names);return np.array([W[i] if rig.data.bones[n].parent is None else np.linalg.solve(W[names.index(rig.data.bones[n].parent.name)],W[i]) for i,n in enumerate(names)])
def delta(a,b):return float(np.max(np.linalg.norm(a-b,axis=1)))
def maxmat(a,b):return float(np.abs(a-b).max())
def cold(folder,profile):
    scene=bpy.data.scenes.new(profile+'_Cold');bpy.context.window.scene=scene
    assert 'FINISHED' in bpy.ops.import_scene.fbx(filepath=str(folder/'Akagi_Base.fbx'),use_custom_normals=True)
    rig=next(o for o in scene.objects if o.type=='ARMATURE');assert identify(rig)==profile
    import re
    parts={re.sub(r'\.\d{3,}$','',o.name):o for o in scene.objects if o.type=='MESH'}
    assert set(parts)=={'Body','Face','PointedEars'}
    scene.view_layers[0].update()
    return scene,rig,parts

N=contract('human89')['boneNames']
seam=np.asarray(manifest()['neckSeamPairs'],int)
from native53.open_head import MAP
seam[:,1]=MAP[seam[:,1]]
assert np.min(seam)>=0
def apply(r,scene,pose):
    bpy.context.window.scene=scene
    for b in r.pose.bones:b.matrix_basis=Matrix.Identity(4)
    scene.view_layers[0].update()
    for n,(axis,degrees) in pose.items():
        b=r.pose.bones[n];b.rotation_mode='QUATERNION'
        b.rotation_quaternion=Quaternion(Vector(axis),np.deg2rad(degrees))
    scene.view_layers[0].update()
def neck_gap(parts,scene):
    return delta(vertices(parts['Body'],scene,True)[seam[:,0]],vertices(parts['Face'],scene,True)[seam[:,1]])
def seam_tests(scene,r,parts):
    assert np.allclose(weights(parts['Body'],N)[seam[:,0]],weights(parts['Face'],N)[seam[:,1]],atol=2e-6,rtol=0)
    rows={}
    for name,pose in {'rest':{},'pitch':{'Neck':((1,0,0),25),'Head':((1,0,0),-10)},'twist':{'UpperChestAssist':((1,0,0),10),'NeckAssist':((0,0,1),20),'Neck':((0,1,0),20)}}.items():
        apply(r,scene,pose);rows[name]=neck_gap(parts,scene)
    assert max(rows.values())<4e-6,rows
    apply(r,scene,{})
    return rows
report={'asset':manifest()['rigData_sha256']}
s89,r89,m89=cold(fixtures/'human89'/'export'/'Fixture','human89')
report['neckSeamM']=seam_tests(s89,r89,m89)
rest={}
for name,part in m89.items():
    B=weights(part,N);err=float(np.max(abs(B.sum(1)-1)));counts=np.count_nonzero(B>0,axis=1)
    assert err<2e-6 and counts.min()>=1 and counts.max()<=4 and np.min(B)>=0
    rest[name]=dict(vertices=len(B),maxInfluences=int(counts.max()),normalizationError=err)
report['coldRest']=rest
# New bones are individually driven on the cold-imported real Body.
W=weights(m89['Body'],N);start=vertices(m89['Body'],s89)
probes={}
# Exercise all restored deform bones independently, incl. the auxiliary
# branches; representative limb axes are chosen in the actual imported rig.
tests=[]
for n in N[53:]:
    if 'Arm' in n:axis,deg=None,25 if n.startswith('Left') else -25
    elif 'Breast' in n:axis,deg=(0,1,0),12
    elif 'Toe' in n or 'Toes' in n:axis,deg=(1,0,0),25
    else:axis,deg=(1,0,0),10
    tests.append((n,axis,deg))
for n,axis_world,deg in tests:
    apply(r89,s89,{})
    b=r89.pose.bones[n];basis=np.array(b.bone.matrix_local)[:3,:3]
    if axis_world is None:
        side='Left' if n.startswith('Left') else 'Right'
        a0=side+('LowerArm' if 'LowerArm' in n else 'UpperArm')
        a1=side+('Hand' if 'LowerArm' in n else 'LowerArm')
        axis_world=np.array(r89.data.bones[a1].head_local)-np.array(r89.data.bones[a0].head_local)
    axis_local=np.linalg.solve(basis,np.asarray(axis_world,float));axis_local/=np.linalg.norm(axis_local)
    apply(r89,s89,{n:(axis_local,deg)})
    moved=np.linalg.norm(vertices(m89['Body'],s89,True)-start,axis=1)
    children={n}|{c.name for c in r89.data.bones[n].children_recursive};support=W[:,[N.index(c) for c in children]].sum(1)>0
    assert np.max(moved[support])>1e-5 and np.max(moved[~support])<4e-6
    probes[n]={'supportVertices':int(support.sum()),'movingVertices':int((moved>1e-5).sum()),'maxDisplacementM':float(moved.max()),'outsideSupportMaxM':float(moved[~support].max())}
report['newProbes']=probes;print('new probes',probes,flush=True)
apply(r89,s89,{})
out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print('PASS rig89 cold fixture + engine extremes',flush=True)
