"""Audit actual derived Face mesh from the public editor's export pipeline.

Run:
  blender -b --factory-startup -t 2 --python tools/verify_neck_surface_export.py -- \
    STAGE/state.blend EXPORT_FOLDER REPORT.json

This reads only immutable files and independently cold-imports both FBXs.
"""
from pathlib import Path
import hashlib,json,sys
from collections import Counter
import numpy as np,bpy

ROOT=Path(__file__).resolve().parents[1]/'Face53_Studio'
sys.path.insert(0,str(ROOT))
from native53.neck_retopo import AFFECTED_FACE_IDS,refit_face,retile_face
from native53.rig_profile import manifest,identify
from native53.open_head import MAP,RETAIN,KEEP,validate
stage,folder,out=map(Path,sys.argv[sys.argv.index('--')+1:])
receipt=json.loads((folder/'export.json').read_text(encoding='utf8'))

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def xyz(o):
    m=np.asarray(o.matrix_world,float)
    p=np.asarray([tuple(v.co) for v in o.data.vertices],float)
    return (p@m[:3,:3].T+m[:3,3])*1e3
def surface(o):
    a=o.data;a.calc_loop_triangles()
    t=np.asarray([tuple(x.vertices) for x in a.loop_triangles],np.int32)
    l=np.asarray([tuple(x.loops) for x in a.loop_triangles],np.int32)
    uv={n.name:np.asarray([tuple(x.uv) for x in n.data])[l] for n in a.uv_layers}
    matnames=[s.material.get('native53_source_name',s.material.name.split('.')[0]) if s.material else None for s in o.material_slots]
    mats=tuple(matnames[x.material_index] for x in a.loop_triangles)
    weights=tuple(dict((o.vertex_groups[g.group].name,float(g.weight))for g in v.groups if g.weight>0.)for v in a.vertices)
    return dict(t=t,uv=uv,mat=mats,xyz=xyz(o),weights=weights,polys=len(a.polygons),shape_keys=bool(a.shape_keys))
def open_blend(path,expected_role=True):
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    s=bpy.context.scene;r=next(o for o in s.objects if o.type=='ARMATURE')
    o=next(o for o in s.objects if o.get('native53_role')=='Face')
    return s,r,o,surface(o)
def cold(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert 'FINISHED' in bpy.ops.import_scene.fbx(filepath=str(path),use_custom_normals=True)
    s=bpy.context.scene;r=next(o for o in s.objects if o.type=='ARMATURE')
    return s,r,s.objects['Face'],surface(s.objects['Face'])
def tri_keys(t):
    # Polygon triangulation order may differ between FBX import and original
    # Blender mesh. Canonicalize only triangle row order and cyclic rotation
    # (winding inversions never compare equal).
    offsets=np.argmin(t,axis=1)
    idx=(offsets[:,None]+np.arange(3)[None,:])%3
    return np.take_along_axis(t,idx,axis=1),idx
def tri_order(t):
    v,idx=tri_keys(t)
    i=np.lexsort(v.T[::-1])
    return v[i],i,idx
def check_surface(want,got,*,cold_import):
    assert len(want['xyz'])==len(got['xyz'])==1120
    xerr=float(np.max(np.linalg.norm(want['xyz']-got['xyz'],axis=1)))
    tol=.004 if cold_import else .001
    assert xerr<tol,xerr
    same_w=len(want['weights'])==len(got['weights'])
    assert same_w
    keys=set().union(*(set(x) for x in want['weights']))
    wt=lambda a:np.array([[v.get(j,0.) for j in sorted(keys)] for v in a['weights']])
    assert all(set(w)==set(g) for w,g in zip(want['weights'],got['weights']))
    a,b=wt(want),wt(got);werr=float(np.max(abs(a-b)));wsum=float(np.max(abs(b.sum(axis=1)-1)))
    assert werr<(1e-6 if cold_import else 1e-12) and wsum<2e-6
    ta,oa,ia=tri_order(want['t']);tb,ob,ib=tri_order(got['t'])
    assert np.array_equal(ta,tb),'triangle or winding mismatch'
    assert [want['mat'][j] for j in oa]==[got['mat'][j]for j in ob]
    uverr={}
    assert set(want['uv'])==set(got['uv'])
    for n,uv in want['uv'].items():
        a=uv[np.arange(len(uv))[:,None],ia][oa]
        test=got['uv'][n]
        b=test[np.arange(len(test))[:,None],ib][ob]
        err=float(np.max(abs(a-b)))
        assert err<=(1e-6 if cold_import else 0.),(n,err)
        uverr[n]=err
    assert not got['shape_keys']
    return dict(vertices=len(got['xyz']),polygons=got['polys'],triangles=len(got['t']),
                maxPositionDifferenceMm=xerr,maxWeightDifference=werr,maxWeightSumError=wsum,
                maxUVError=uverr,materialTriangleMappingExact=True,orientedTrianglesExact=True,shape_keys=False)

first=sha(stage)
assert receipt['source_editable_blend_sha256']==first
s,r,o,cage=open_blend(stage)
expected_rig=identify(r,s)
seam=np.asarray(manifest()['neckSeamPairs'],int)
old_body=xyz(s.objects['Body'])
t,take=retile_face(cage['t']);points=refit_face(cage['xyz'])
changed=np.flatnonzero(np.any(points!=cage['xyz'],axis=1))
assert set(changed)==set(AFFECTED_FACE_IDS) and not np.intersect1d(changed,seam[:,1]).size
expected={**cage,'xyz':points[KEEP],'t':MAP[t[RETAIN]],'uv':{k:v.reshape(-1,2)[take][RETAIN] for k,v in cage['uv'].items()},
          'mat':tuple(cage['mat'][i]for i in RETAIN),'weights':tuple(cage['weights'][i]for i in KEEP)}
validate(expected['t'])
mapped=MAP[seam[:,1]]
assert np.all(mapped>=0)
result=dict(rig=expected_rig,stageHashVerified=True,originalVertexCount=len(cage['xyz']),
            changedVertices=changed.tolist(),changedTriangles=np.flatnonzero(np.any(t!=cage['t'],axis=1)).tolist())
old_recipe=json.loads(s['huixiang_recipe'])
s,r,o,final=open_blend(folder/'Human89_Character.blend')
assert identify(r,s)==expected_rig
assert json.loads(s['huixiang_recipe'])==old_recipe
assert o.data.get('huixiang_derived_surface')=='hx.neck.surface/3'
assert json.loads(s['huixiang_final_surface'])['weights_unchanged']
assert np.array_equal(final['xyz'][mapped],cage['xyz'][seam[:,1]])
assert np.array_equal(xyz(s.objects['Body'])[seam[:,0]],old_body[seam[:,0]])
result['editableBlend']=check_surface(expected,final,cold_import=False)
for file in ('Akagi_Base.fbx','Akagi_Combined.fbx'):
    s,r,o,imported=cold(folder/file)
    assert identify(r)==expected_rig
    result[file]=check_surface(expected,imported,cold_import=True)
    gap=np.linalg.norm(xyz(s.objects['Body'])[seam[:,0]]-imported['xyz'][mapped],axis=1).max()
    wantgap=np.linalg.norm(old_body[seam[:,0]]-cage['xyz'][seam[:,1]],axis=1).max()
    assert abs(gap-wantgap)<.004
    result[file]['neckSeamGapMm']=float(gap)
assert sha(stage)==first
out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print('NECK_EXPORT_PASS',json.dumps(result,ensure_ascii=False),flush=True)
