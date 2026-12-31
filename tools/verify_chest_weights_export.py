"""Actual exported 89 FBX/Blend weights at 0/50/150, binding and motion.
Run: blender -b -t 2 --python-exit-code 3 -P tools/verify_chest_weights_export.py -- FIXTURE_ROOT REPORT.json
"""
from pathlib import Path
import sys,json
import numpy as np
import bpy
from mathutils import Quaternion,Vector
ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio';sys.path.insert(0,str(ROOT))
from native53.geometry import load_source,coords,transform_points,evaluate_geometry
from native53.state import validate_preset
from native53.rig_profile import identify,contract,legacy_hosts
from native53.chest_weights import apply,BONES,multiplier
from native53 import shape_driver
root,out=map(Path,sys.argv[sys.argv.index('--')+1:]);root=root/'human89'/'export';N=contract('human89')['boneNames'];ids=[N.index(n) for n in BONES];host=N.index('Spine1')
s=load_source(rig_profile='human89');base=s['meshes']['Body'];V=len(base['rest'])

def dense(indices,weights,n):
    a=np.zeros((len(indices),n),float)
    for i in range(indices.shape[1]):np.add.at(a,(np.arange(len(indices)),indices[:,i]),weights[:,i])
    return a
basewt=dense(base['bone_indices'],base['bone_weights'],89);legacy=dense(base['legacy_bone_indices'],base['legacy_bone_weights'],53)
route=np.array([N.index(legacy_hosts().get(n,n)) for n in N]);assert (route<53).all()

def actual_wt(o):
    a=np.zeros((len(o.data.vertices),89),float)
    for v in o.data.vertices:
        for g in v.groups:
            if g.weight>0:a[v.index,N.index(o.vertex_groups[g.group].name)]=g.weight
    return a

def geom(o,scene=None):
    if scene is not None:o=o.evaluated_get(scene.view_layers[0].depsgraph)
    return transform_points(coords(o.data.vertices),np.asarray(o.matrix_world,float))

def file_state(path,cold):
    if cold:
        bpy.ops.wm.read_factory_settings(use_empty=True);assert 'FINISHED' in bpy.ops.import_scene.fbx(filepath=str(path),use_custom_normals=True)
    else:bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    scene=bpy.context.scene;rig=next(o for o in scene.objects if o.type=='ARMATURE');assert identify(rig)=='human89'
    body=next(o for o in scene.objects if o.get('native53_role',o.name)=='Body')
    xyz=geom(body);actual=actual_wt(body)
    assert len(xyz)==V and np.max(abs(actual.sum(1)-1))<2e-6 and np.count_nonzero(actual,axis=1).max()<=4
    assert np.min(actual)>=0 and np.max(actual)<=1
    fold=np.zeros((V,53))
    for i,j in enumerate(route):fold[:,j]+=actual[:,i]
    fold_error=float(np.max(abs(fold-legacy)));assert fold_error<2e-6
    neutral_error=float(np.max(np.linalg.norm(geom(body,scene)-xyz,axis=1))*1000);assert neutral_error<.008
    # Pose one real chest bone in Blender; at volume0 the skin must not move.
    b=rig.pose.bones['LeftInnerBreast'];b.rotation_mode='QUATERNION';b.rotation_quaternion=Quaternion((0,1,0),.15);scene.view_layers[0].update()
    moved=np.linalg.norm(geom(body,scene)-xyz,axis=1)*1000
    support=actual[:,ids[:2]].sum(1)>0
    outside=float(moved[~support].max())
    return actual,xyz,dict(fold_error=fold_error,neutral_mm=neutral_error,pose_max_mm=float(moved.max()),outside_posed_support_mm=outside,weight_rows=int(np.count_nonzero(actual[:,ids].sum(1)>0)),weight_mass=float(actual[:,ids].sum()))

# Precompute expected vectors before cold-reimport resets Blender scenes.
expect={}
for volume,folder in ((0,'Weight0'),(50,'Fixture'),(150,'Weight150')):
    p=validate_preset(json.loads((root/folder/'Portrait.hx.json').read_text())['ordinary']['native_preset']);assert p['values']['CustomizeBoobs']==volume
    actual=apply(s,volume);m=actual['meshes']['Body'];ev=evaluate_geometry(s,p)
    assert ev['shape_driver']['integrated']==volume
    if volume==150:assert ev['shape_driver']['weights']['Support_150']==100 and ev['shape_driver']['weights']['Breast_Big']==200
    expect[volume]={'weight':dense(m['bone_indices'],m['bone_weights'],89),'xyz':ev['meshes']['Body']['world'],'report':actual['chest_weights_report']}
report={'vertices':V,'tests':{}}
for volume,folder in ((0,'Weight0'),(50,'Fixture'),(150,'Weight150')):
    d=root/folder;ref=expect[volume];row={};export=json.loads((d/'export.json').read_text());assert export['chestWeights']['multiplier']==multiplier(volume) and export['chestWeights']['volume']==volume
    for file,cold in (('Native53_Character.blend',False),('Akagi_Base.fbx',True),('Akagi_Combined.fbx',True)):
        actual,xyz,diag=file_state(d/file,cold)
        werr=float(np.max(abs(actual-ref['weight'])));perr=float(np.max(np.linalg.norm(xyz-ref['xyz'],axis=1))*1000);diag.update(max_weight_error=werr,max_geometry_error_mm=perr)
        assert werr<2e-6 and perr<.006,(volume,file,werr,perr)
        assert diag['outside_posed_support_mm']<.008
        if volume==0:assert diag['weight_rows']==0 and diag['pose_max_mm']<.008
        else:assert diag['weight_rows']>0 and diag['pose_max_mm']>.1
        row[file]=diag
    row['curve']=ref['report'];report['tests'][str(volume)]=row
    print('PASS actual export at volume',volume,json.dumps(row,ensure_ascii=False),flush=True)
out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print('PASS: native 0/50/150 profiles actual FBX and Blender motion confirm weight curve',flush=True)
