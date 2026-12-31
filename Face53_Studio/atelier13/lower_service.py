"""The post-sculpt editor never edits the original anchor. Strict eyes are checked
after reading back Blender's output, not inferred from slider weights.
"""
import copy
import numpy as np
from . import lower_core as L, schema
from contour12.session import _newid

def applied_values(stage):
    return dict(stage['recipe'].get(L.GROUP,{}).get('values',{}))

def plain(rec):
    if applied_values(rec['stage']):
        raise ValueError('当前有保眼修形。请先保存配方，再在保眼页清空该层后调整底脸。')

def build(session,anchor,doc):
    session._check(anchor)
    basic,layer=L.separate(doc)
    h=anchor['report']['all_positions_sha']
    if basic!=anchor['recipe']or layer['anchor']!=h['Face']:
        raise ValueError('当前底脸与保护基准不符。')
    state=session._stage('detail',anchor['blend'],doc,h)
    session._check(anchor)
    audit=state['report'].get('lowerFace',{})
    if not audit.get('protected')or audit['anchor_face_sha']!=h['Face'] or audit['active']!=layer['values']:
        raise ValueError('未返回有效的保护复核。')
    for part in (*L.PROTECTED,'Body'):
        if state['report']['all_positions_sha'][part]!=h[part]:raise ValueError('锁定部件发生变化 '+part)
    ref,t=L.unpack(anchor)
    b=L.lower_guard.mask(ref,t,schema.params())
    if not np.array_equal(state['mesh']['Face'][b],ref['Face'][b]):raise ValueError('保护区逐点核验不符。')
    return state

def view(session,mesh=True):
    from .session import mesh_json
    with session.lock:
        s=session.status(mesh=mesh)
        s['detail_catalog']=L.catalog()
        if not s['ready']:return s
        rec=session._live(s['stamp'])
        basis=L.fit_field(rec)
        base=rec['anchor']
        if mesh:s['baseline']=mesh_json(base)
        s.update(measurements=L.measurements(rec['stage']['mesh']['Face'],basis.M),
            anchor_measurements=L.measurements(base['mesh']['Face'],basis.M),
            anchor_sha=base['report']['all_positions_sha']['Face'],
            width_range_mm=basis.width_range(),corner_limit=basis.corner_limit(applied_values(rec['stage'])),detail_values=applied_values(rec['stage']),
            preview_only=False,proof=copy.deepcopy(rec['stage']['report'].get('lowerFace')))
        return s

def edit(session,stamp,values=None,*,width_mm=None,replace=False,commit=False,mesh=False):
    if type(replace)is not bool or type(commit)is not bool or (values is not None and type(values)is not dict):
        raise ValueError('请使用 JSON 字典和布尔值。')
    with session.lock:
        rec=session._live(stamp);stage=rec['stage'];base=rec['anchor']
        if values is None:values={}
        opts={}if replace else applied_values(stage)
        patch=L.check(values)
        opts={k:v for k,v in opts.items()if k not in values}|patch
        field=L.fit_field(rec)
        if width_mm is not None:
            if 'lipWidth'in values:raise ValueError('请单独使用唇宽滑块或毫米目标。')
            low,high=field.width_range()
            if type(width_mm)in (int,float) and not low-1.e-5<=width_mm<=high+1.e-5:
                raise ValueError('本张脸按千分之一毫米输入时，可选 %.3f 至 %.3f 毫米。'%(np.ceil(low*1.e3)/1.e3,np.floor(high*1.e3)/1.e3))
            opts['lipWidth']=field.widen(width_mm)
            opts=L.check(opts)
        face,fangs=field.predict(opts)
        if not commit:
            result=dict(stamp=stamp,preview_only=True,detail_values=opts,measurements=L.measurements(face,field.M),
                anchor_measurements=L.measurements(field.q,field.M),
                anchor_sha=base['report']['all_positions_sha']['Face'],width_range_mm=field.width_range(),
                predicted_peak_mm=float(np.linalg.norm(field.q-face,axis=1).max()),
                protected_vertices=int(field.lock.sum()),corner_limit=field.corner_limit(opts),correction_applied=False)
            if mesh:
                from native53.neck_retopo import refit_face
                result.update(face=refit_face(face).round(5).ravel().tolist(),fangs=fangs.round(5).ravel().tolist())
            return result
        session._check(base);session._check(stage)
        ceiling=field.corner_limit(opts)
        if opts.get('cornerDepth',0.)>ceiling+0.0009999:
            raise ValueError('口宽与嘴角后绕的组合会过度拉长唇缘。请减小口宽，或把嘴角后绕降到 %.3f 以下。上次提交已保留。'%ceiling)
        if opts!=applied_values(stage):
            new=build(session,base,L.make(base,opts))if opts else base
            session._check(new)
            rec['stage']=new;session.generation=_newid()
        return view(session,mesh=mesh)
