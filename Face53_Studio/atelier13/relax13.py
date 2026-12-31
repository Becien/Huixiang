"""A generic constrained interpolator for weighted, full-head macro controls.
The target is the field's proposed geometry, never a reference identity. No role I/O.
"""
import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve
from numpy.linalg import norm
from functools import lru_cache
from .fields13 import surface_system
def symbasis(M,hard):
    ii=np.arange(len(hard));pair=M['pair'];op=M['mirror']
    valid=~hard;idx=np.flatnonzero(valid)
    rep=np.where(pair,np.minimum(op,ii),ii)
    _,codes=np.unique(rep[idx],return_inverse=True)
    col=(codes[:,None]*3+np.arange(3)).ravel()
    row=(idx[:,None]*3+np.arange(3)).ravel()
    sign=np.ones(len(row));sign[0::3]=np.where(rep[idx]==idx,1.,-1.)
    return sp.coo_matrix((sign,(row,col)),shape=(len(hard)*3,int(max(col))+1)).tocsr()
def matrix(p,t):
    a,b,c=p[t].transpose(1,0,2)
    dx=b-a;dy=c-a;l=norm(dx,axis=1);f=np.sum(dx*dy,axis=1)/l
    z=norm(np.cross(dx,dy),axis=1)/l
    h=np.zeros((len(t),2,3))
    h[:,0,0]=-1./l;h[:,0,1]=1./l;h[:,1,0]=(f/l-1.)/z;h[:,1,1]=-f/l/z;h[:,1,2]=1./z
    return h
def topology(t):
    e=np.sort(np.vstack([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),axis=1)
    ed,inv,count=np.unique(e,axis=0,return_inverse=True,return_counts=True)
    i=(np.cumsum(count)-count)[count==2];order=np.argsort(inv.ravel(),kind='stable')
    a,b=ed[count==2].T
    return ed,a,b,order[i]%len(t),order[i+1]%len(t)
def hinge(q,t,E,grad=False):
    ed,a,b,l,r=E
    tri=q[t]
    cross=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);d=norm(cross,axis=1)
    n=cross/np.maximum(d,1e-12)[:,None]
    e=q[b]-q[a];e/=norm(e,axis=1)[:,None]
    val=np.arctan2(np.sum(e*np.cross(n[l],n[r]),1),np.sum(n[l]*n[r],1))
    if not grad:return val
    planar=np.cross(n[:,None,:],np.roll(tri,-2,axis=1)-np.roll(tri,-1,axis=1))/np.maximum(1e-12,d)[:,None,None]
    def part(x):
        coef=-np.sum(e[:,None,:]*np.cross(n[x,None,:],planar[x]),axis=2)
        j=coef[:,:,None]*n[x,None]
        return sp.csr_matrix((j.ravel(),(3*t[x,:,None]+np.arange(3)).ravel(),np.arange(len(x)+1)*9),shape=(len(x),len(q)*3))
    return val,part(r)-part(l)
def signed(a):return (a+np.pi)%(2*np.pi)-np.pi
class Smooth:
 def __init__(self,q,M,hard):
    self.q=q;self.M=M;self.u=M['used'];self.t=M['tri']
    t=self.t;ref=q[self.u];self.p=ref;self.B=symbasis(M,hard)
    self.T=topology(t);self.H=matrix(ref,t);ed=self.T[0];self.edge=norm(ref[ed[:,0]]-ref[ed[:,1]],axis=1)
    self.init=hinge(ref,t,self.T)
    mass,K=surface_system(ref,t)
    mass=np.clip(mass,1.2,45.)
    self.K=K
    # Give eye landmarks and anterior midline points a higher importance. Preserve
    # the edited appearance to sub-mm accuracy when this is possible.
    W=np.ones(len(ref));W[M['eyes']]=4.3
    W[np.isin(self.u,M['mouth'])]=10.
    C=sp.diags(W*mass/9.)+.14*K+.09*K.T@sp.diags(1./mass)@K
    B=self.B;self.fixed=B.T@sp.kron(C,sp.eye(3),format='csr')@B
    self.initial_count=int(len(self.init))
 def check(self,p):
    G=self.H@p[self.t]
    S=np.linalg.svd(G,compute_uv=False);ar=S[:,0]*S[:,1]
    ed=self.T[0];a,b=ed.T
    L=norm(p[b]-p[a],axis=1)/self.edge
    d=np.degrees(abs(signed(hinge(p,self.t,self.T)-self.init)))
    moved=norm(p-self.p,axis=1)[self.t].max(1)>1.e-6
    mask=moved[self.T[3]]|moved[self.T[4]]
    h95=float(np.percentile(d[mask],95)) if mask.any() else 0.
    cr=np.cross(G[:,0],G[:,1]);r=self.H@self.p[self.t]
    co=(np.cross(r[:,0],r[:,1])*cr).sum(1)/np.maximum(ar,1.e-10)
    return dict(hinge95=h95,hingeMax=float(max(d)),area=[float(min(ar)),float(max(ar))],singular=[float(S.min()),float(S.max())],
         edge=[float(L.min()),float(L.max())],cos_min=float(co.min()),
         clean=bool( min(ar)>=.60 and max(ar)<=1.55 and S.min()>=.70 and S.max()<=1.35 and min(L)>=.75 and max(L)<=1.30
                     and h95<=5. and d.max()<=14. and co.min()>0))
 def merit(self,p):
    ar=self.H@p[self.t]
    s=np.linalg.svd(ar,compute_uv=False);area=s[:,0]*s[:,1]
    ed=self.T[0];a,b=ed.T
    length=norm(p[b]-p[a],axis=1)/self.edge
    diff=abs(signed(hinge(p,self.t,self.T)-self.init))
    err=diff-np.radians(4.65)
    al=int(len(diff)*.035)
    err[np.argpartition(diff,-al)[-al:]]-=np.radians(8.55)
    def cost(v,lo,hi):return np.sum((v-v.clip(lo,hi))**2)
    return 28.*sum(np.maximum(err,0.)**2)+170.*cost(s,.715,1.335)+90.*cost(area,.62,1.53)+180.*cost(length,.762,1.287)
 def solve(self,target,max_steps=26,trace=False):
    ref=self.p;t=self.t;B=self.B;z=target[self.u];p=z.copy();S=self.fixed;hist=[]
    c=np.zeros(B.shape[1])
    init=self.check(p)
    if init['clean']:return target.copy(),dict(initial=init,stored=init,iterations=0,rms=0.,peak=0.)
    for i in range(max_steps):
        h= self.check(p)
        hist.append(h)
        if trace:print(i,h,round(float(max(norm(z-p,axis=1))),4))
        if h['clean']:break
        R=S;gradient=S@c
        terms=[]
        ed,a,b,l,r=self.T
        def append(J,res,w):
            if len(res):terms.append((J,res,w))
        aH,J=hinge(p,t,self.T,True);D=signed(aH-self.init)
        moved=norm(p-ref,axis=1)[t].max(1)>1e-6
        active=moved[l]|moved[r]
        size=max(1,int(sum(active)*.04))
        lim=np.full(len(D),4.65);lim[np.argpartition(abs(D),-size)[-size:]]=13.2
        degrees=np.radians(lim)
        excess=abs(D)-degrees
        peak=excess>0.
        gain=min(2.4**(i//2),10500.)
        append(J[peak],np.sign(D[peak])*excess[peak],22.*gain)
        # Additional quadratic barriers, all on the unchanged triangle array.
        tri=p[t];G=self.H@tri
        A,s,V=np.linalg.svd(G,full_matrices=False)
        ar=s[:,0]*s[:,1]
        coef=(np.swapaxes(A,1,2)@self.H)[:,:,:,None]*V[:,:,None,:]
        def rows(part,ix):
            return sp.csr_matrix((part.ravel(),(3*t[ix,:,None]+np.arange(3)).ravel(),np.arange(len(ix)+1)*9),shape=(len(ix),len(p)*3))
        ix,j=np.where((s<.715)|(s>1.335))
        append(rows(coef[ix,j],ix),s[ix,j]-np.clip(s[ix,j],.715,1.335),180.*gain)
        ix=np.flatnonzero((ar<.62)|(ar>1.53));part=coef[ix,0]*s[ix,1,None,None]+coef[ix,1]*s[ix,0,None,None]
        append(rows(part,ix),ar[ix]-np.clip(ar[ix],.62,1.53),85.*gain)
        a,b=ed.T
        dv=p[b]-p[a];length=norm(dv,axis=1);rel=length/self.edge
        ix=np.flatnonzero((rel<.762)|(rel>1.287))
        coef=dv[ix]/(length[ix]*self.edge[ix])[:,None]
        J=sp.csr_matrix((np.column_stack((-coef,coef)).ravel(),(ed[ix,:,None]*3+np.arange(3)).ravel(),np.arange(len(ix)+1)*6),shape=(len(ix),len(p)*3))
        append(J,rel[ix]-np.clip(rel[ix],.762,1.287),180.*gain)
        for J,err,w in terms:
            V=J@B
            R=R+w*V.T@V;gradient+=w*(V.T@err)
        diff=spsolve(R.tocsc(),-gradient)
        if not np.isfinite(diff).all():raise ValueError('形变求解不稳定。')
        # The active set changes at every step. Re-evaluate true nonlinear
        # strain and fold angles with a capped trust region before accepting.
        dq=(B@diff).reshape(-1,3)
        movement=max(norm(dq,axis=1))
        scale=min(.85,.36/max(movement,1e-10))
        oldcost=self.merit(p)
        for alpha in (1.,.5,.25,.125,.0625,.03125,.015625):
            test=p+dq*(alpha*scale)
            if self.merit(test)<oldcost:break
        else:
            if i>14:break
            continue
        c+=diff*(alpha*scale)
        p=z+(B@c).reshape(-1,3)
        if max(norm(p-z,axis=1))>2.9:break
    h=self.check(p)
    a=target.copy();a[self.u]=p
    return a,dict(initial=init,stored=h,iterations=len(hist),peak=float(max(norm(p-z,axis=1))),rms=float(np.sqrt(np.mean((p-z)**2))))
