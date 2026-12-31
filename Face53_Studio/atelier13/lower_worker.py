"""An opt-in second pass. Every value is evaluated against the verified unlayered
anchor. Frozen modules never run the new-optics or feature-transfer stages.
"""
from pathlib import Path
import json,numpy as np
from . import lower_core as L, engine, relax13, fields13, wrap

def verify_parts(ref,after,b,M):
    for k in (*L.PROTECTED,'Body'):
        if not np.array_equal(ref[k],after[k]):raise ValueError('保护失败 '+k)
    p=ref['Face'];q=after['Face']
    if not np.array_equal(q[b.lock],p[b.lock]):raise ValueError('眼框、近邻、耳根或颈口发生变化。')
    rim=fields13.phys_rings(M)
    if not np.array_equal(q[rim],p[rim]):raise ValueError('眼眶没有保持。')
    return dict(eye_rim_vertices=int(rim.size),locked_face_vertices=int(b.lock.sum()),
                eye_rim_peak_mm=0.,eye_parts_peak_mm=0.,frozen=list(L.PROTECTED)+['Body'],
                protected=True)

def prepare(doc,positions,dest):
    import bpy
    basic,layer=L.separate(doc)
    scene=bpy.context.scene
    if not layer or json.loads(scene.get('huixiang_recipe','null'))!=basic:
        raise ValueError('请使用单层面部定型的实际提交。')
    engine.verify_source(basic['ordinary'])
    head=engine.Head()
    M=head.M;ref=head.v;t=head.t;face=ref['Face']
    if head.base_positions!=positions or layer['anchor']!=positions.get('Face'):
        raise ValueError('眉眼基准与实际提交不匹配。')
    b=L.Field(ref,t,M)
    target,teeth=b.predict(layer['values'])
    trial=dict(ref,Face=target,Fangs=teeth)
    verify_parts(ref,trial,b,M)
    lock=b.lock.copy();lock[b.oral]=True
    lock[M['used'][head.basis['ear']]]=True
    if np.any(target[lock&b.lock]!=face[lock&b.lock]):raise ValueError('保护带异常。')
    head.smooth=relax13.Smooth(face,M,lock[M['used']])
    q,meta=head.smooth.solve(target)
    if not meta['stored']['clean']:raise ValueError('组合使面部局部拉伸或折角过大，请缩小增量。')
    if not np.array_equal(q[lock],target[lock]):raise ValueError('面壳调整越过保护区。')
    b.project(q)
    # The entire oral assembly can be very close to itself in floating point.
    # Resolve a quantisation contact only with a tiny common Y/Z translation.
    # All candidates must still pass every geometry and attachment check.
    errors=[]
    for dy in (0.,.00005,-.00005,.00015,-.00015,.00040,-.0004,.001,-.001):
        shift=np.array([0.,dy,dy*.51])
        used=q.copy();used[b.oral]+=shift
        candidate=dict(ref,Face=used,Fangs=teeth+shift)
        try:
            report=head.evaluate_trial(candidate,{},'frozen-eyes')
            after=engine.coordinates(head.parts)
            details=verify_parts(ref,after,b,M)
            break
        except ValueError as e:
            errors.append(str(e))
            if '接触' not in str(e) and '自交' not in str(e):break
    if errors and 'details'not in locals():raise ValueError('本次改动未应用。'+errors[0])
    calc=L.measurements(target,M);real=L.measurements(after['Face'],M)
    if abs(calc['lip_width_mm']-real['lip_width_mm'])>.001:raise ValueError('唇宽与目标不符。')
    err=np.linalg.norm(after['Face']-target,axis=1)
    details.update(anchor_face_sha=positions['Face'],measurements=real,
                   anchor_measurements=L.measurements(face,M),predicted=calc,
                   draft_peak_mm=float(np.max(err)),draft_rms_mm=float(np.sqrt(np.mean(err**2))),
                   oral_shift_mm=shift.tolist(),active=layer['values'])
    report.update(optics={'amount':0.,'reason':'keep_committed_eye_parts'},relaxation=meta,
        source_positions=positions,lowerFace=details,all_positions_sha=engine.digest(head.parts),
        bones=len(head.rig.data.bones),vertices=len(q),triangles=len(t['Face']),axes=len(head.keys)+len(L.NAMES),
        seam_points=int(head.basis['seam'].sum()))
    # The temporary try-on and separated lash are deterministic functions of
    # the anchor, which is regenerated from ordinary slider values at load.
    scene['hx_guide_anchor']=json.dumps(face.tolist(),separators=(',',':'))
    scene['hx_guide_sha']=positions['Face']
    engine.save(head,doc,report,dest)
    current=engine.coordinates(engine.w.obtain()[0])
    verify_parts(ref,current,b,M)
    if engine.w.digest(L.locked_guide(bpy.context.scene))!=positions['Face']:
        raise ValueError('保护基准复开失败。')
    np.save(Path(dest)/'eye_support.npy',face,allow_pickle=False)
