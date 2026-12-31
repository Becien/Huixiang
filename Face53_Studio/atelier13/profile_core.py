"""Versioned additive controls. Keep 13.1 and 13.2 evaluation paths byte-stable."""
import numpy as np
from . import paired_field,profile_field
def extend(q,b,M,fields):
    w=np.asarray(profile_field.weights(q,b,M,fields),dtype=float)
    if w.shape!=(len(q),3,len(profile_field.CATALOG)) or not np.isfinite(w).all():
        raise ValueError('新增面部定型权重的形状或数值无效。')
    oral=b['oral'];protected=M['used'][b['ear']|b['seam']]
    if np.abs(w[protected]).max()>1e-9 or np.max(np.ptp(w[oral],axis=0))>1e-9:
        raise ValueError('侧面或眼缘控制影响了头颈、耳朵或口内的连接。')
    b['profile']=np.ascontiguousarray(w)
def evaluator(q,chart,b,fields):
    names,base=paired_field.evaluator(q,chart,b,fields)
    extra=list(profile_field.CATALOG)
    if not extra or set(names)&set(extra):raise ValueError('新增定型字段缺失或重名。')
    w=np.ascontiguousarray(b['profile'],dtype=float)
    if w.shape!=(len(q),3,len(extra))or not np.isfinite(w).all():raise ValueError('新增定型字段错位。')
    def evaluate(x):
        tail=np.asarray(x[len(names):],dtype=float)
        if tail.shape!=(len(extra),) or not np.isfinite(tail).all():raise ValueError('请传入完整的面部定型数值。')
        a,J=base(x[:len(names)])
        if np.any(tail):a+=np.einsum('ijk,k->ij',w,tail)
        return a,np.concatenate((J,w),axis=2)
    return names+extra,evaluate
