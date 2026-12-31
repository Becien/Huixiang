"""Independent four-edge controls in a mirrored local eye chart.
Common values and signed image-side deviations are stored as normalized scalars."""
import numpy as np
from . import profile_core, rim_field

PRIMARY=tuple(rim_field.CATALOG)
if PRIMARY[0]!='rim4.form' or len(PRIMARY)!=13:
    raise ValueError('四段眶缘表不完整。')
SPLIT=tuple(x.replace('rim4.','rim4diff.') for x in PRIMARY[1:])
CATALOG=dict(rim_field.CATALOG)
for k,d in zip(PRIMARY[1:],SPLIT):
    title,_=rim_field.CATALOG[k]
    CATALOG[d]=(title+'左右差','正值增加画面右眼的'+title+'，减少画面左眼。两眼的最终强度各在 −1 到 1 之间。')

def paired(values):
    for k,d in zip(PRIMARY[1:],SPLIT):
        if abs(values.get(k,0.))+abs(values.get(d,0.))>1.0000001:
            raise ValueError('两眼中有一侧的'+CATALOG[k][0]+'越界，请减小强度或左右差。')

def extend(q,b,M,fields):
    w=np.ascontiguousarray(rim_field.weights(q,b,M,fields),dtype=float)
    if w.shape!=(len(q),3,len(PRIMARY))or not np.isfinite(w).all():
        raise ValueError('眼眶四段权重无效。')
    locked=M['used'][b['ear']|b['seam']]
    for ids in (locked,b['oral'],b['core']):
        if len(ids) and np.max(np.abs(w[ids]))>1.e-8:raise ValueError('眼眶权重越过口鼻、耳根或颈口。')
    # Each physical eye has its own four sides. A differential command plus
    # half a common command can target exactly one ring without moving the other.
    weight=np.clip(q[:,0]/6.,-1.,1.)
    if not(np.all(weight[b['rims'][0]]==-1.) and np.all(weight[b['rims'][1]]==1.)):
        raise ValueError('眼眶方向异常。')
    split=w[:,:,1:]*weight[:,None,None]
    b['rim4']=np.ascontiguousarray(np.concatenate((w,split),axis=2))

def evaluator(q,chart,b,fields):
    names,base=profile_core.evaluator(q,chart,b,fields)
    extra=list(CATALOG)
    if set(names)&set(extra):raise ValueError('四段眼眶字段重名。')
    w=np.ascontiguousarray(b['rim4'],dtype=float)
    if w.shape!=(len(q),3,len(extra)) or not np.isfinite(w).all():raise ValueError('四段眼眶数据无效。')
    def evaluate(x):
        tail=np.array(x[len(names):],dtype=float,copy=True)
        if tail.shape!=(len(extra),) or not np.isfinite(tail).all():raise ValueError('传入的参数不完整。')
        if np.any(np.abs(tail[1:13])+np.abs(tail[13:])>1.0000001):
            raise ValueError('眼眶两侧的最终强度必须在 −1 到 1 之间。')
        p,J=base(x[:len(names)])
        d=w
        if tail[0]<0:
            tail[0]*=.32
            d=w.copy();d[:,:,0]*=.32
        if np.any(tail):p+=np.einsum('ijk,k->ij',w,tail)
        return p,np.concatenate((J,d),axis=2)
    return names+extra,evaluate
