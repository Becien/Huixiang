"""Optional small bilateral differences. Zero leaves the existing controls alone.
The right of the front image (+X) gains what the left loses, after reflection.
"""
import numpy as np
CODES=('center','level','front','span','opening','slant','recede','pitch','lean')
NAMES=tuple('balance.'+k for k in CODES)
AMPLITUDE=np.array([.75,.82,.66,.63,.55,.62,.57,.53,.53])
def frames(v):
    x=np.abs(v[:,0]);z=v[:,2]
    u=(x-.5*(x.max()+x.min()))*2./max(1.,np.ptp(x))
    a=(z-.5*(z.max()+z.min()))*2./max(1.,np.ptp(z))
    out=np.zeros((len(v),3,len(NAMES)))
    out[:,0,0]=1.;out[:,2,1]=1.;out[:,1,2]=-1.
    out[:,0,3]=u;out[:,2,4]=a;out[:,2,5]=u
    out[:,1,6]=u;out[:,1,7]=-a;out[:,0,8]=a
    return out*AMPLITUDE[None,None,:]
def build(q,anatomy,M,bind):
    used=M['used'];ref=q[used];ring=anatomy['rims']
    assert len(ring)==2 and ring.shape==(2,26)
    rest=np.zeros((len(q),3,len(NAMES)),dtype=float)
    positive=frames(q[ring[1]])
    rest[ring[1]]=positive
    rest[ring[0]]=positive*np.array([1.,-1.,-1.])[None,:,None]
    lock=anatomy['locked'].copy()
    lock|=np.abs(ref[:,0])<7.
    lock[M['eyes']]=True
    rest[used]=bind(ref,anatomy['t'],23.,lock)(rest[used])
    # Enforce anti-symmetric local offsets, keep centerline and protected
    # vertices fixed even under different native head scales.
    ids=used[M['pair']];op=used[M['mirror'][M['pair']]]
    rest[ids]=(rest[ids]+rest[op]*np.array([1.,-1.,-1.])[None,:,None])*.5
    rest[used[anatomy['locked']]]=0.
    rest[used[np.abs(ref[:,0])<7.]]=0.
    rest[anatomy['oral']]=0.
    rest[anatomy['core']]=0.
    if not np.isfinite(rest).all():raise ValueError('左右眼差异权重无效。')
    return rest

def extend(q,b,M,fields):
    add=build(q,b,M,fields.bound)
    b['add']=list(b['add'])+list(NAMES)
    b['new']=np.concatenate([b['new'],add],axis=2)

def evaluator(q,chart,b,fields):
    """Keep the legacy matrix, order, and zero-control outputs bit identical."""
    count=len(NAMES)
    if tuple(b['add'][-count:])!=NAMES:raise ValueError('微调字段与基座不匹配。')
    extra=np.ascontiguousarray(b['new'][:,:,-count:])
    base=dict(b,add=b['add'][:-count],new=b['new'][:,:,:-count])
    keys,original=fields.evaluator(q,chart,base,'D')
    def apply(x):
        active=np.asarray(x[len(keys):],dtype=float)
        if active.shape!=(count,)or not np.isfinite(active).all():raise ValueError('微调参数需要为有限数值。')
        p,J=original(x[:len(keys)])
        if np.any(active):p+=np.einsum('ijk,k->ij',extra,active)
        return p,np.concatenate((J,extra),axis=2)
    return keys+list(NAMES),apply
