"""Final geometric constraint on the actual 26-vertex Human89 eye opening.

The editable fields and their Jacobian are requests. In the local front plane
the registered loop starts medially and goes along the bottom first; a positive
turn at every vertex therefore enforces all four outward bows, including joins.
No reindexing, depth changes, resampling or replacement geometry.
"""
import numpy as np

# Deliberate margin for the Blender float32 metre round trip and UI rounding.
_MIN_TURN=np.deg2rad(.45)
_TARGET=np.deg2rad(.80)

def angles(p):
    d=np.roll(p,-1,axis=0)-p
    a=np.roll(d,1,axis=0)
    return np.arctan2(a[:,0]*d[:,1]-a[:,1]*d[:,0],(a*d).sum(axis=1))

def _minimum_shift(jac,error):
    """Project the origin onto the linearised turning half spaces (dual active set)."""
    gram=jac@jac.T
    selected=[]
    force=np.zeros(len(error))
    for _ in range(4*len(error)):
        slack=gram@force-error
        k=int(slack.argmin())
        if slack[k]>=-1.e-8:return jac.T@force
        if k in selected:break
        selected.append(k)
        while selected:
            trial=np.linalg.solve(gram[np.ix_(selected,selected)],error[selected])
            if trial.min()>0.:
                force[selected]=trial
                break
            old=force[selected]
            keep=trial<=0.
            ratios=old[keep]/np.maximum(1.e-15,old[keep]-trial[keep])
            index=np.flatnonzero(keep)[ratios.argmin()]
            force[selected]=old+ratios.min()*(trial-old)
            force[selected.pop(index)]=0.
    raise ValueError('眶缘转折过大，请减小相邻站位的差异。')

def convex(p):
    """Nearest feasible arc to first order. Solve all turns at once so fixing
    one bad span cannot move an opposite eye or reintroduce the next kink.
    """
    n=len(p)
    ids=np.arange(n)
    # The four shared end points have priority over individual intermediate
    # samples. Corrections may move them if a corner itself turns inward.
    mobility=np.ones(n)
    mobility[[25,16,4,10]]=.22
    for _ in range(10):
        turn=angles(p)
        d=np.roll(p,-1,axis=0)-p
        square=(d*d).sum(axis=1)
        if square.min()<.04 or abs(turn.sum()-2*np.pi)>.01:break
        if turn.min()>=_MIN_TURN:return p
        # d atan2(dz,dx) / d(dx,dz). Each constraint has three neighbours.
        grad=np.column_stack([-d[:,1],d[:,0]])/square[:,None]
        prev=np.roll(grad,1,axis=0)
        jac=np.zeros((n,n,2))
        jac[ids,ids-1]=prev
        jac[ids,ids]=-prev-grad
        jac[ids,(ids+1)%n]=grad
        jac*=mobility[None,:,None]
        move=_minimum_shift(jac.reshape(n,-1),_TARGET-turn)
        p=p+move.reshape(n,2)*mobility[:,None]
    raise ValueError('眼孔出现交叉或退化，请先减小开度、角点偏移或四边强度。')

def project(face,rings):
    q=face.copy()
    for ids,sign in zip(rings,(-1.,1.)):
        p=face[ids][:,[0,2]]*[sign,1.]
        arc=convex(p)
        if arc is p:continue
        q[ids,0]=sign*arc[:,0]
        q[ids,2]=arc[:,1]
    return q

def check(face,rings):
    for ids,sign in zip(rings,(-1.,1.)):
        turn=angles(face[ids][:,[0,2]]*[sign,1.])
        if turn.min()<=0 or abs(turn.sum()-2*np.pi)>.01:
            raise ValueError('存储后的眶缘出现反弯，请减小相邻站位差。')

def native(parts,rings):
    """Neutral native correction with exactly the same displacement at the
    eye patch boundary. Keep every other part and all draw topology intact.
    """
    face=parts['Face']
    fitted=project(face,rings)
    result=dict(parts,Face=fitted)
    result['Lashes']=parts['Lashes'].copy()
    for name,ids in zip(('Eye_R','Eye_L'),rings):
        eye=parts[name]
        gap=np.linalg.norm(face[ids,None]-eye,axis=2)
        border=gap.argmin(axis=1)
        if gap.min(axis=1).max()>.001 or len(np.unique(border))!=len(ids):
            raise ValueError('原生眼片缺少与眼孔重合的边界。')
        result[name]=eye.copy()
        result[name][border]=fitted[ids]
        # The original ink sits flush at rest. Give it a matching, sub-mm
        # clearance before the contact audit; preserve the original strokes.
        side=np.sign(face[ids,0].mean())
        mask=result['Lashes'][:,0]*side>0.
        excursion=np.linalg.norm(fitted[ids]-face[ids],axis=1).max()
        result['Lashes'][mask,1]-=1.35*excursion
    return result
