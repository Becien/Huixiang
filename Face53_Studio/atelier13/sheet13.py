"""Metric-preserving placement of thin eye, brow and ink meshes. All distances are millimetres."""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from numpy.linalg import norm
from .relax13 import matrix
def valid(g):
    a,b=g['singular'];sm,lg=g['area']
    return a>=.70 and b<=1.35 and sm>=.60 and lg<=1.55 and g['cos']>0
def stretch(x,v,t):
    f=matrix(x,t);A=f@v[t]
    s=np.linalg.svd(A,compute_uv=False)
    a=s[:,0]*s[:,1]
    N0=f@x[t];N0=np.cross(N0[:,0],N0[:,1]);N1=np.cross(A[:,0],A[:,1])
    co=np.sum(N0*N1,axis=1)/np.maximum(a,1.e-12)
    return dict(cos=float(co.min()),area=[float(a.min()),float(a.max())],singular=[float(s.min()),float(s.max())])
def regularize(ref,target,t,lock=(),*,bend=.035,iterations=28,trace=False):
    """Project to the thin sheet's strain bounds while staying close to its real host.
    Preserve exact eye anchors. No new points or hidden masks. Solve on the original triangle chart.
    """
    if valid(stretch(ref,target,t)):return target.copy()
    active=np.unique(t);free=np.setdiff1d(active,lock)
    if not len(free):return target.copy()
    p=target.copy();H=matrix(ref,t)
    idx=(t[:,:,None]*3+np.arange(3)).reshape(-1,9)
    eff=(free[:,None]*3+np.arange(3)).ravel()
    n=target.size
    def rows(ix,coeff):
        return sp.csr_matrix((coeff.ravel(),idx[ix].ravel(),np.arange(len(ix)+1)*9),shape=(len(ix),n))[:,eff]
    # A modest differential term makes neighbouring ink vertices follow each other.
    N0=H@ref[t];N0=np.cross(N0[:,0],N0[:,1])
    G=sp.csr_matrix((H.ravel(),np.repeat(t,2,axis=0).ravel(),np.arange(2*len(t)+1)*3),shape=(2*len(t),len(ref)))
    G=G[:,free];reg=sp.kron(sp.eye(len(free))+bend*(G.T@G),sp.eye(3),format='csr')
    def measure(x):
        a=H@x[t];s=np.linalg.svd(a,compute_uv=False)
        area=s[:,0]*s[:,1]
        neg=np.sum(N0*np.cross(a[:,0],a[:,1]),1)
        return (np.sum((s-s.clip(.723,1.323))**2)+.45*np.sum((area-area.clip(.636,1.51))**2)
               +np.sum((neg-np.maximum(neg,.34))**2))
    for it in range(iterations):
        J=H@p[t];U,s,V=np.linalg.svd(J,full_matrices=False)
        area=s[:,0]*s[:,1];cr=np.cross(J[:,0],J[:,1])
        mag=np.sum(N0*cr,1)
        if trace: print(it,s.min(),s.max(),area.min(),area.max(),mag.min(),measure(p))
        if s.min()>=.706 and s.max()<=1.344 and area.min()>=.61 and area.max()<=1.54 and mag.min()>.08:break
        ds=(np.swapaxes(U,1,2)@H)[:,:,:,None]*V[:,:,None,:]
        S=reg;grad=reg@(p[free]-target[free]).ravel()
        def penalty(ix,coef,res,weight):
            nonlocal S,grad
            if not len(ix):return
            R=rows(ix,coef)
            w=min(6*2.25**it,1.e6)*weight
            S=S+w*(R.T@R);grad+=w*(R.T@res)
        i,j=np.where((s<.723)|(s>1.323))
        penalty(i,ds[i,j],s[i,j]-s[i,j].clip(.723,1.323),1.)
        i=np.flatnonzero((area<.636)|(area>1.51))
        penalty(i,ds[i,0]*s[i,1,None,None]+ds[i,1]*s[i,0,None,None],area[i]-area[i].clip(.636,1.51),.45)
        i=np.flatnonzero(mag<.34)
        if len(i):
            D=np.stack([np.cross(J[i,1],N0[i]),np.cross(N0[i],J[i,0])],axis=1)
            penalty(i,np.swapaxes(H[i],1,2)@D,mag[i]-.34,1.)
        dx=spsolve(S.tocsc(),-grad)
        if not np.isfinite(dx).all():raise ValueError('附件跟随不稳定')
        delta=np.zeros_like(p);delta[free]=dx.reshape(-1,3)
        prev=measure(p);mult=min(.94,.5/max(float(max(norm(delta,axis=1))),1.e-8))
        for f in (1.,.5,.25,.125,.0625,.03125):
            v=p+delta*(f*mult)
            if measure(v)<prev:break
        else:
            if it>17:break
            continue
        p=v
    return p
