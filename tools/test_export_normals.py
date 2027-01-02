# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless, disposable Human89 export. Reopen the actual BLEND and FBXs in Blender."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT),str(ROOT/'Face53_Studio')]

def check(test,message):
    if not test:raise AssertionError(message)

def inspect(cage,folder):
    import bpy, numpy as np
    from native53 import neck_surface as ns, rig_profile
    from native53.neck_retopo import retile_face, AFFECTED_FACE_IDS, STRIP_START, STRIP_END
    def open_blend(path):
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
        scene=bpy.context.scene
        rig,=[o for o in scene.objects if o.type=='ARMATURE']
        check(rig_profile.identify(rig,scene)=='human89','wrong rig')
        face,=[o for o in scene.objects if o.type=='MESH' and o.get('native53_role')=='Face']
        check(face.data.has_custom_normals,'lost split normals')
        return face
    def vectors(face):
        n=ns._coords(face.data.corner_normals,'vector').astype(np.float64)
        n=n@np.linalg.inv(np.array(face.matrix_world)[:3,:3])
        lengths=np.linalg.norm(n,axis=1)
        check(np.all(np.isfinite(n)) and np.all(lengths>1e-6),'invalid normal')
        return n/lengths[:,None]
    def angles(x,y):
        return np.degrees(2*np.arcsin(np.minimum(1.,np.linalg.norm(x-y,axis=-1)/2)))
    src=open_blend(cage);m=src.data
    raw,_,owners=ns._triangles(m)
    old,ix,_=ns.cage_triangles(m);tri,take=retile_face(old)
    with np.load(ROOT/'Face53_Studio/assets/native_source/preview_geometry.npz',allow_pickle=False) as template:
        check(np.array_equal(old,template['Face__triangles']),'not the authored face topology')
    check(np.array_equal(np.array([l.vertex_index for l in m.loops])[ix],old),'invalid face corner owner')
    flips=np.where(np.any(raw!=old,axis=1))[0]
    check(all(STRIP_START<=i<STRIP_END and m.polygons[owners[i]].loop_total==4 for i in flips),
          'unexpected topology changes outside the collar quads')
    expected=ix.ravel()[take]
    affected=np.isin(old,AFFECTED_FACE_IDS).any(1)|np.isin(tri,AFFECTED_FACE_IDS).any(1)
    affected[STRIP_START:STRIP_END]=True
    near=np.unique(np.concatenate([old[affected].ravel(),tri[affected].ravel()]))
    stable=~np.isin(tri,near)
    check(stable.any() and not stable.all(),'empty comparison set')
    from native53.open_head import MAP,RETAIN,KEEP,validate
    stable=stable[RETAIN]
    tri=MAP[tri[RETAIN]]
    validate(tri)
    expected=expected[RETAIN]
    normals=vectors(src)[expected][stable]
    uv={layer.name:ns._coords(layer.data,'uv',2)[expected] for layer in m.uv_layers}
    old=ns._weights(src)
    weights=tuple(old[i] for i in KEEP);groups=[g.name for g in src.vertex_groups]
    # A real unknown layer must still abort the conversion on a disposable scene.
    m.attributes.new('unexpected_fixture','FLOAT','POINT')
    try:ns.materialize(src)
    except ValueError as exc:check('unexpected_fixture' in str(exc),'wrong attribute error '+str(exc))
    else:raise AssertionError('unregistered indexed data silently lost')
    check(src.data==m and m.attributes.get('unexpected_fixture') is not None,'source data changed')

    obj=open_blend(folder/'Human89_Character.blend');m=obj.data
    labels=json.loads((folder/'export.json').read_text('utf8'))
    check((labels['format'],labels['rig'])==('Human89 v3','Human89Rig'),'wrong public rig label')
    arm=obj.find_armature()
    check(arm.name==arm.data.name=='Human89Rig','wrong display names on exported rig')
    actual,loops,_=ns._triangles(m)
    check(np.array_equal(actual,tri),'derived triangle index mismatch')
    check(groups==[g.name for g in obj.vertex_groups] and ns._weights(obj)==weights,'skin weights changed')
    check(list(uv)==list(m.uv_layers.keys()),'UV inventory differs')
    for layer in m.uv_layers:
        check(np.array_equal(ns._coords(layer.data,'uv',2)[loops],uv[layer.name]),'UV changed '+layer.name)
    n=vectors(obj);angle=angles(n[loops][stable],normals)
    result=dict(blender=bpy.app.version_string,triangles=len(tri),stableCorners=int(stable.sum()),
                uv=list(uv),bones=89,unknownRefused=True,blendMaxDegrees=float(angle.max()))
    source_ids=[l.vertex_index for l in m.loops]
    print('Reopened BLEND',result,flush=True)
    check(angle.max()<0.1,'unaffected split normals changed on the derived head')
    for filename in ('Akagi_Base.fbx','Akagi_Combined.fbx'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=str(folder/filename),use_custom_normals=True)
        rig,=[o for o in bpy.context.scene.objects if o.type=='ARMATURE']
        check(rig_profile.identify(rig)=='human89','FBX rig changed')
        check(rig.name=='Human89Rig','FBX armature node retained a donor name: '+rig.name)
        face=bpy.context.scene.objects['Face']
        check(face.data.has_custom_normals,'FBX lost custom normals')
        check([l.vertex_index for l in face.data.loops]==source_ids,'FBX loop order differs')
        delta=angles(vectors(face),n)
        result[filename]=dict(corners=len(delta),maxDegrees=float(delta.max()))
        print('Reimported',filename,result[filename],flush=True)
        check(delta.max()<0.1,'FBX split normals changed')
    sys.path.insert(0,str(ROOT/'tools'))
    import test_body_lod
    result['bodyLOD']=test_body_lod.inspect(folder)
    return result

def verify(blender,cage,folder,report):
    cmd=[str(blender),'--background','--factory-startup','--offline-mode','--disable-autoexec',
         '-t','2','--python-exit-code','4','-P',str(Path(__file__).resolve()),'--',
         str(cage),str(folder),str(report)]
    subprocess.run(cmd,check=True,timeout=180,stdin=subprocess.DEVNULL,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return json.loads(report.read_text('utf8'))

def main():
    import live
    with tempfile.TemporaryDirectory(prefix='hx-normal-check-') as temp:
        root=Path(temp).resolve()
        for k in ('CONFIG','SCRIPTS','EXTENSIONS','DATAFILES','RESOURCES'):
            os.environ['BLENDER_USER_'+k]=str(root/k)
        os.environ.update(HUIXIANG_EXPORT_ROOT=str(root/'exports'),TEMP=temp,TMP=temp)
        _,p,_=live.bootstrap(root/'engine',os.environ.get('BLENDER_BIN'))
        state=p.start('Base')
        if '--large-head' in sys.argv:
            # Exercise both the naturally flipped source diagonal and a sculpt edit.
            state=p.apply(state['stamp'],{},native={'CustomizeHead':63})
            state=p.apply(state['stamp'],{'cheek.lowerSweep':.06},native={'CustomizeHead':74,'CustomizeHeight':167})
        receipt=p.export(state['stamp'],'NormalsCheck')
        folder=Path(receipt['folder'])
        from atelier13.named_export.files import verify as verify_export
        verify_export(folder,strict_name=True)
        result=verify(p.blender,p.current['stage']['blend'],folder,root/'checked.json')
        body=result['bodyLOD']
        check(receipt['bodyLOD']==dict(file='BodyLOD.blend',triangles={
            k:row if k=='Hero' else row['triangles'] for k,row in body.items()}),'Body LOD receipt')
        print(result)

if __name__=='__main__':
    if '--' in sys.argv:
        cage,folder,report=map(Path,sys.argv[sys.argv.index('--')+1:])
        report.write_text(json.dumps(inspect(cage,folder)),encoding='utf8')
    else:main()
