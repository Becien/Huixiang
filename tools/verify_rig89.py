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
from native53.rig_profile import contract,identify,legacy_hosts,manifest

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

N=contract('human89')['boneNames'];old=N[:53];hosts=legacy_hosts()
seam=np.asarray(manifest()['neckSeamPairs'],int)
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
def neck_seam_poses(s53,r53,m53,s89,r89,m89):
    a=weights(m53['Body'],old)[seam[:,0]];b=weights(m53['Face'],old)[seam[:,1]]
    A=weights(m89['Body'],N)[seam[:,0]];B=weights(m89['Face'],N)[seam[:,1]]
    assert np.array_equal(A,B) and np.max(abs(a-b))<1e-6
    rows={}
    poses={'rest':{},'neckPitch':{'Neck':((1,0,0),25),'Head':((1,0,0),-10)},'neckTwist':{'Neck':((0,1,0),30),'Head':((0,0,1),15)}}
    for name,pose in poses.items():
        apply(r53,s53,pose);apply(r89,s89,pose)
        gap53=neck_gap(m53,s53);gap89=neck_gap(m89,s89)
        assert abs(gap89-gap53)<4e-6
        rows[name]={'gap53M':gap53,'gap89M':gap89}
    apply(r89,s89,{'Neck':((1,0,0),25),'Neck1':((0,0,1),20),'Head':((1,0,0),-10),'Spine2':((1,0,0),10)})
    gap=neck_gap(m89,s89)
    assert gap<max(rows['rest']['gap89M']*1.1,4e-6)
    rows['extraNeck1+Spine2']={'gap89M':gap}
    apply(r53,s53,{});apply(r89,s89,{})
    return rows
report={'asset':manifest()['rigData_sha256']}
# Engine shapes: original presets and min/max of native body proportions.
src53=load_source(rig_profile='human53');src89=load_source(rig_profile='human89')
p=default_preset();cases={'basis':(p,True),'base':(p,False)}
from native53.state import FIELDS
ids=[k for k in FIELDS if k.startswith('Bust.') or k in ('Limb.ArmLength','CustomizeHeight','CustomizeNeck','CustomizeHead','CustomizeShoulder','CustomizeLegInterval','CustomizeLowerLegLength','CustomizeThighsLength','CustomizeUpperBodyLength','CustomizeUpperBodyLength2','CustomizeUpperBody2')]
for v in ('min','max'):
    st=NativeState(p);st.set_controls({k:FIELDS[k][v] for k in ids});cases[v]=(st.preset,False)
engine={}
for k,(p,basis) in cases.items():
    a=evaluate_geometry(src53,p,basis=basis);b=evaluate_geometry(src89,p,basis=basis)
    diff={n:delta(a['meshes'][n]['world'],b['meshes'][n]['world']) for n in a['meshes']}
    assert max(diff.values())<1e-10
    assert maxmat(a['bone_matrices'],b['bone_matrices'][:53])<1e-10
    assert len(b['bone_matrices'])==89 and np.isfinite(b['bone_matrices']).all()
    old_built=build_baked_scene(a,scene_name='Legacy_'+k)
    built=build_baked_scene(b,scene_name='Test_'+k)
    assert identify(built['rig'],built['scene'])=='human89'
    engine[k]={'maxGeometryM':max(diff.values()),'legacyMatrixError':maxmat(a['bone_matrices'],b['bone_matrices'][:53]),'neutralM':max(built['neutral_rebind_max_m'].values()),
               'breastHeads':{n:b['bone_matrices'][N.index(n),:3,3].tolist() for n in N[53:57]},
               'neckSeam':neck_seam_poses(old_built['scene'],old_built['rig'],old_built['objects'],built['scene'],built['rig'],built['objects'])}
    print('engine',k,engine[k],flush=True)
report['engine']=engine
folders={p:fixtures/p/'export'/'Fixture' for p in ('human53','human89')}
assert json.loads((folders['human53']/'Portrait.hx.json').read_text('utf-8-sig'))==json.loads((folders['human89']/'Portrait.hx.json').read_text('utf-8-sig'))
s53,r53,m53=cold(folders['human53'],'human53');s89,r89,m89=cold(folders['human89'],'human89')
rest={}
for n in m53:
    a,b=m53[n],m89[n]
    assert len(a.data.vertices)==len(b.data.vertices) and [tuple(x.vertices) for x in a.data.polygons]==[tuple(x.vertices) for x in b.data.polygons]
    assert [x.name for x in a.data.uv_layers]==[x.name for x in b.data.uv_layers]
    for u,v in zip(a.data.uv_layers,b.data.uv_layers):assert np.array_equal(np.array([tuple(x.uv) for x in u.data]),np.array([tuple(x.uv) for x in v.data]))
    A=weights(a,old);B=weights(b,N)
    f=B[:,:53].copy()
    for c,h in hosts.items():f[:,old.index(h)]+=B[:,N.index(c)]
    err=float(np.max(np.abs(f-A)))
    for x in [A,B]:assert np.max(abs(x.sum(1)-1.))<2e-6 and (x>0).sum(1).min()>=1 and (x>0).sum(1).max()<=4
    d=delta(vertices(a,s53),vertices(b,s89));assert d<2e-6 and err<2e-6
    rest[n]={'vertices':len(A),'positionM':d,'foldWeightError':err,
             'maxInfluences53':int((A>0).sum(1).max()),'maxInfluences89':int((B>0).sum(1).max()),
             'maxWeightSumError89':float(abs(B.sum(1)-1).max()),
             'weightedNewVertices':int(np.any(B[:,53:]>0,axis=1).sum()),
             'newWeightedBones':{name:int(np.count_nonzero(B[:,N.index(name)]>0)) for name in N[53:] if np.any(B[:,N.index(name)]>0)}}
M53=bones(r53,old);M89=bones(r89,N)
# Reimport may alter display axis/tail but must match old-vs-new bind and hierarchy.
report['coldRest']={'mesh':rest,'oldWorldMatrixError':maxmat(M53,M89[:53]),'oldLocalMatrixError':maxmat(local_bones(r53,old),local_bones(r89,old))}
print('cold rest',report['coldRest'],flush=True)
assert report['coldRest']['oldWorldMatrixError']<3e-5 and report['coldRest']['oldLocalMatrixError']<3e-5
# Deterministic previously available 53 pose motions. All added bones start
# unkeyed, then separately test only the two compatibility followers.
report['coldNeckSeam']=neck_seam_poses(s53,r53,m53,s89,r89,m89)
print('cold neck seam',report['coldNeckSeam'],flush=True)
def pose_test(pose):
    apply(r53,s53,pose);apply(r89,s89,pose)
    a=vertices(m53['Body'],s53,True);b=vertices(m89['Body'],s89,True)
    before=delta(a,b)
    # Their original Foot parenting differs from their historical fold host.
    # Set world target from the old toe deformation matrix; no other edits.
    for n,h in [('LeftToeBase0','LeftToeBase'),('RightToes0','RightToeBase')]:
        pb=r89.pose.bones[n];host=r89.pose.bones[h]
        pb.matrix=host.matrix@host.bone.matrix_local.inverted()@pb.bone.matrix_local
        s89.view_layers[0].update()
    corrected=delta(a,vertices(m89['Body'],s89,True))
    old_pose_error=maxmat(np.array([np.array(r53.pose.bones[n].matrix) for n in old]),np.array([np.array(r89.pose.bones[n].matrix) for n in old]))
    assert corrected<4e-5 and old_pose_error<3e-5
    return {'unkeyed89Vs53M':before,'toeLegacyFollowVs53M':corrected,'oldPoseMatrixError':old_pose_error}
report['oldPose']={
 'forearm':pose_test({'LeftArm':((0,0,1),-32),'LeftForeArm':((1,0,0),42),'LeftHand':((0,1,0),17),'RightForeArm':((0,0,1),-21)}),
 'stepToes':pose_test({'LeftUpLeg':((1,0,0),25),'LeftLeg':((1,0,0),-44),'LeftFoot':((1,0,0),19),'LeftToeBase':((1,0,0),27),'RightToeBase':((1,0,0),-12),'Spine1':((0,0,1),8),'Neck':((1,0,0),-7)}),
 'allDigits':pose_test({n:((1,0,0),15+8*int(n[-1])) for n in old if 'HandFinger' in n})
}
print('old poses',report['oldPose'],flush=True)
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
        a0=side+('ForeArm' if 'ForeArm' in n else 'Arm')
        a1=side+('Hand' if 'ForeArm' in n else 'ForeArm')
        axis_world=np.array(r89.data.bones[a1].head_local)-np.array(r89.data.bones[a0].head_local)
    axis_local=np.linalg.solve(basis,np.asarray(axis_world,float));axis_local/=np.linalg.norm(axis_local)
    apply(r89,s89,{n:(axis_local,deg)})
    moved=np.linalg.norm(vertices(m89['Body'],s89,True)-start,axis=1)
    children={n}|{c.name for c in r89.data.bones[n].children_recursive};support=W[:,[N.index(c) for c in children]].sum(1)>0
    assert np.max(moved[support])>1e-5 and np.max(moved[~support])<4e-6
    probes[n]={'supportVertices':int(support.sum()),'movingVertices':int((moved>1e-5).sum()),'maxDisplacementM':float(moved.max()),'outsideSupportMaxM':float(moved[~support].max())}
report['newProbes']=probes;print('new probes',probes,flush=True)
apply(r89,s89,{});apply(r53,s53,{})
out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print('PASS rig89 cold fixture + engine extremes',flush=True)
