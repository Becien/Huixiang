"""Source-registered lower jaw rounding. No bone weighting or mesh rewrites.
Physical canonical raw Human53 Face 1351 points / 2618 oriented material triangles.
E equivalence uses calibrated previous geometry endpoint vectors; materially
different faces solve new displacement on current actual edge graph, using the
E artistic contour response as a normalized guide rather than vertex-offset copy.
Runtime only depends upon NumPy, protects original aperture/neck/lip topology.
"""
from pathlib import Path
from collections import defaultdict
import heapq
import hashlib
import numpy as np
RAW_SIGNATURE='f5c3bfd9bd9edf9ffc01a1f591048cef6ffa87092d79f208eeb564a8ecc37b50'
_BANK=None
def _bank():
    global _BANK
    if _BANK is None:
        with np.load(Path(__file__).with_name('jaw_radius_native_E_v1.npz'),allow_pickle=False) as b:_BANK={k:b[k] for k in b.files}
    return _BANK
def ease(x,a,b):
    s=np.clip((x-a)/(b-a),0,1);return s*s*s*(10+s*(-15+6*s))
def distances(graph,j):
    d=np.full(len(graph),np.inf);todo=[]
    for k in j:
        k=int(k);d[k]=0;heapq.heappush(todo,(0.,k))
    while todo:
        v,i=heapq.heappop(todo)
        if v>d[i]:continue
        for j,w in graph[i]:
            u=v+w
            if u<d[j]:d[j]=u;heapq.heappush(todo,(u,j))
    return d
def _near(q,p,threshold=.05):
    if len(p)==0:raise ValueError('下颏圆钝：标志点为空')
    d=np.linalg.norm(q[:,None,:]-p[None,:,:],axis=2)
    ix=np.argmin(d,axis=0)
    if np.max(d[ix,np.arange(len(ix))])>threshold:raise ValueError('下颏圆钝：实际边界未正确登记')
    return np.unique(ix)
def _graph(p,tri):
    e=np.unique(np.sort(np.vstack((tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]])),axis=1),axis=0);e=e[e[:,0]!=e[:,1]]
    lengths=np.linalg.norm(p[e[:,0]]-p[e[:,1]],axis=1);g=[[] for _ in p]
    for (i,j),w in zip(e,lengths):
        g[i].append((j,max(float(w),.0001)));g[j].append((i,max(float(w),.0001)))
    unchecked=set(range(len(p)));comps=[]
    while unchecked:
        j=next(iter(unchecked));done=set();todo=[j]
        while todo:
            i=todo.pop()
            if i in done:continue
            done.add(i);todo+= [k for k,w in g[i] if k not in done]
        unchecked-=done;comps.append(done)
    main=np.zeros(len(p),bool);main[list(max(comps,key=len))]=True
    return e,lengths,g,main
def _profile(q,edge,angle,hs):
    """Physical silhouette from actual projected indexed edge intersections."""
    rad=np.deg2rad(angle);u=q[:,0]*np.cos(rad)+q[:,1]*np.sin(rad);z=q[:,2]
    i,j=edge.T;d=u[j]-u[i];safe=np.where(abs(d)>1e-10,d,1.)
    t=(np.asarray(hs)[:,None]-u[i])/safe;mask=(t>=-1e-9)&(t<=1+1e-9)&(abs(d)>1e-10)
    zz=z[i]+t*(z[j]-z[i]);zz=np.where(mask,zz,np.inf)
    idx=np.argmin(zz,axis=1);r=np.arange(len(hs))
    return zz[r,idx],i[idx],j[idx],t[r,idx]
def _turn(q,e,angle,s):
    rad=np.deg2rad(angle);uu=q[:,0]*np.cos(rad)+q[:,1]*np.sin(rad)
    hs=np.linspace(uu[e].min(),uu[e].max(),800)
    z,*_=_profile(q,e,angle,hs);j=int(np.argmin(z));h=hs[j]
    vals,*_=_profile(q,e,angle,[h-10*s,h+10*s])
    if not np.isfinite(vals).all():return np.nan
    l=(z[j]-vals[0])/(10*s);r=(vals[1]-z[j])/(10*s)
    return float(np.degrees(np.arctan(r)-np.arctan(l)))
def _endpoint_quality(q,D,tri,anchors):
    if not np.isfinite(D).all():raise ValueError('下颏圆钝：控制场数值无效')
    if np.max(abs(D[anchors]))>1e-7:raise ValueError('下颏圆钝：保护边界出现位移')
    n=lambda Q:np.cross(Q[tri[:,1]]-Q[tri[:,0]],Q[tri[:,2]]-Q[tri[:,0]])
    N=n(q);M=n(q+D);a=np.linalg.norm(N,axis=1);b=np.linalg.norm(M,axis=1);ok=a>1e-5
    fac=b[ok]/a[ok];cos=np.sum(N[ok]*M[ok],axis=1)/np.maximum(a[ok]*b[ok],1e-20)
    if np.any(fac<.05) or np.any(cos<=0):raise ValueError('下颏圆钝：当前脸形求解产生翻转或过度压缩；未写入')
    return {'min_normal_cos':float(cos.min()),'min_area_ratio':float(fac.min()),'max_displacement_mm':float(np.max(np.linalg.norm(D,axis=1)))}
def _solve(q,lm,tri,ref):
    Q=ref['q']*1000.;C=float(lm['chin'])*1000.;CE=float(ref['chin'])*1000.
    W=float(lm['W'])*1000.;L=float(lm['lower'])*1000.;s=W/(float(ref['W'])*1000.)
    zscale=L/(float(ref['L'])*1000.)
    # In-plane design coordinates are derived from actual lower-face landmarks,
    # not a single face-width ratio: original native jaw sliders vary lower width.
    e,_,ge,main=_graph(q/s,tri);lengths=np.linalg.norm(q[e[:,0]]-q[e[:,1]],axis=1)/s
    fit=main&(Q[:,2]-CE<52)&(Q[:,2]-CE>3)&(Q[:,1]<-18)&(abs(Q[:,0])>12)&(abs(Q[:,0])<60)
    sx=float(np.median(np.abs(q[fit,0]/Q[fit,0])))
    xmed=float(np.median(q[fit,0]-Q[fit,0]*sx))
    fitY=main&(Q[:,2]-CE<55)&(Q[:,1]<-14)&(Q[:,1]>-62)&(abs(Q[:,0])<58)
    fy=Q[fitY,1];yy=q[fitY,1];sy=float(np.dot(fy-fy.mean(),yy-yy.mean())/np.maximum(np.dot(fy-fy.mean(),fy-fy.mean()),1e-20));oy=float(np.median(yy-sy*fy))
    if not (.45<sx<2 and .45<sy<2 and .45<zscale<2):raise ValueError('下颏圆钝：当前脸的局部坐标配准异常')
    X=(q[:,0]-xmed)/sx;Y=(q[:,1]-oy)/sy;Z=(q[:,2]-C)/zscale
    neck=_near(q,np.asarray(lm['neck'])*1000.)
    eyes=_near(q,np.concatenate([a['points'] for a in lm['eyes']])*1000.)
    # Register real closed-lip ring geometry: upper lip seam anchor plus an
    # anatomically local collar. Canonical reference topology supplies
    # identity, while geodesic distances are solved on current face.
    f=lm.get('p0_features',{})
    if 'lip_loops' in f:
        lip=np.unique(np.r_[_near(q,np.asarray(f['lip_loops'])*1000.),f.get('mouth_corners',[]),f.get('mouth_midline',[])]).astype(int)
    else:
        lip=np.flatnonzero(main&(abs(X)<16)&(abs(Q[:,2]-float(ref['mouth'])*1000.)<2.6)&(Q[:,1]<-53))
    if not len(lip):raise ValueError('下颏圆钝：真实唇缝保护点不足')
    nose=np.asarray([f[k] for k in ('nose_tip_idx','nose_root_idx') if k in f],int)
    if 'nose_graphic' in f:nose=np.unique(np.r_[nose,_near(q,np.asarray(f['nose_graphic'])*1000.)]).astype(int)
    if not len(nose):nose=np.flatnonzero(main&(abs(Q[:,0])<4)&(Q[:,2]>CE+55)&(Q[:,2]<CE+82)&(Q[:,1]<-58))
    dn=distances(ge,neck);de=distances(ge,eyes);dl=distances(ge,lip);dno=distances(ge,nose)
    anchors=np.unique(np.r_[neck,eyes,lip,nose])
    active=main&(Z<57)&(abs(X)<68)&(Y<5)&(dn>3)&(de>5)&(dl>2.3)&(dno>2.3)
    ae=np.flatnonzero(active);n=len(ae);rev=np.full(len(q),-1,int);rev[ae]=np.arange(n)
    if n<30:raise ValueError('下颏圆钝：颌部自由区域不足')
    # Same physically regularized graph energy as the artist-approved E solve.
    Lp=np.zeros((len(q),n))
    for i,adj in enumerate(ge):
        if not adj:continue
        weights=np.array([1/max(w,.35) for _,w in adj]);weights/=weights.sum()
        if active[i]:Lp[i,rev[i]]=1.
        for (j,_),w in zip(adj,weights):
            if active[j]:Lp[i,rev[j]]-=w
    R=np.zeros((len(e),n))
    for k,(i,j) in enumerate(e):
        w=1./max(lengths[k],.7)
        if active[i]:R[k,rev[i]]=w
        if active[j]:R[k,rev[j]]=-w
    s0=1-ease(dl,2,27);gn=1-ease(dn,3,19);gz=ease(Z,50,68);gr=ease(Y,-25,3)
    noseguard=1-ease(dno,2.3,15.)
    reg=19.*(Lp.T@Lp)+.84*(R.T@R)+np.diag((.012+.3*s0*s0+.75*gn*gn+.15*gz*gz+.35*gr*gr+.3*noseguard*noseguard)[ae])
    edge=e[main[e].all(axis=1)&(Y[e].max(1)<-15.5)&(Z[e].min(1)<60.5)]
    qrefedges=e[main[e].all(axis=1)&(Q[e,1].max(1)<-15.5)&(Q[e,2].min(1)<CE+60.5)]
    if len(edge)<50:raise ValueError('下颏圆钝：缺少完整颌轮廓')
    turns=[_turn(q,edge,a,s) for a in [0,40,90]]
    refturns=[_turn(Q,qrefedges,a,1.) for a in [0,40,90]]
    if not np.isfinite(turns).all() or not np.isfinite(refturns).all():raise ValueError('下颏圆钝：实际轮廓断开')
    # Already-round faces need a milder positive response so the current
    # shape does not become spherical. The sagittal response scales separately.
    gainF=float(np.clip((turns[0]-9)/max(10.,refturns[0]-9),.26,1.38))
    gainS=float(np.clip((turns[2]-33)/max(10.,refturns[2]-33),.38,1.20))
    gainN=float(np.clip((83-turns[0])/max(15.,83-refturns[0]),.40,1.35))
    xx=np.arange(-54.5,55,1.75);syy=np.arange(-56,-18,1.05)
    inputs=[(0,xx,xx*sx+xmed,7.),(90,syy,syy*sy+oy,9.)]
    def solve(sign):
        Dref=ref[sign]*1000.
        frontgain,sidegain=(gainF,gainS) if sign=='round' else (gainN,gainN)
        constraints=[]
        for ang,hs,acth,w in inputs:
            z0,*_=_profile(Q,qrefedges,ang,hs);z1,*_=_profile(Q+Dref,qrefedges,ang,hs)
            base,*_=_profile(q,edge,ang,acth);ok=np.isfinite(z0)&np.isfinite(z1)&np.isfinite(base)
            gain=frontgain if ang==0 else sidegain
            # Desired local change, not exact absolute E silhouette.
            constraints.append((ang,acth[ok],base[ok]+(z1[ok]-z0[ok])*zscale*gain,w))
        volume=(1.3*frontgain if sign=='round' else -.65*gainN)*s
        Dx=volume*np.sign(X)*np.sin(np.clip(abs(X)/65,0,1)*np.pi)**2*ease(Z,60,17)*ease(Y,2,-20)*ease(dl,2,25)*ease(dn,3,20)*main
        Dx[~active]=0.
        D=np.zeros_like(q);D[:,0]=Dx;cur=q+D
        for k in range(4):
            rows=[];targets=[]
            for ang,hs,target,w in constraints:
                zz,i,j,t=_profile(cur,edge,ang,hs)
                for z,a,b,r,tgt in zip(zz,i,j,t,target):
                    if not np.isfinite(z) or not(active[a] or active[b]):continue
                    row=np.zeros(n);rw=np.sqrt(w)
                    if active[a]:row[rev[a]]+=(1-r)*rw
                    if active[b]:row[rev[b]]+=r*rw
                    rows.append(row);targets.append((tgt-q[a,2]*(1-r)-q[b,2]*r)*rw)
            if len(rows)<30:raise ValueError('下颏圆钝：投影轮廓有效约束不足')
            A=np.asarray(rows);b=np.asarray(targets)
            dz=np.linalg.solve(reg+A.T@A,A.T@b)
            D[ae,2]=dz;cur=q+D
        return D
    pos=solve('round');neg=solve('sharp')
    quality={name:_endpoint_quality(q,dd,tri,anchors) for name,dd in [('round',pos),('sharp',neg)]}
    for dd in (pos,neg):
        for v in (.25,.5,.75):_endpoint_quality(q,dd*v,tri,anchors)
    quality['turns_before']=turns;quality['turns_positive']=[_turn(q+pos,edge,a,s) for a in [0,40,90]];quality['turns_negative']=[_turn(q+neg,edge,a,s) for a in [0,40,90]]
    quality.update(gains=[gainF,gainS,gainN],local_scales=[sx,sy,zscale],active_vertices=int(n))
    if not np.isfinite(quality['turns_positive']+quality['turns_negative']).all():raise ValueError('下颏圆钝：输出轮廓断开')
    if quality['turns_positive'][0]>=turns[0]-1 or quality['turns_negative'][0]<=turns[0]+1:raise ValueError('下颏圆钝：当前脸型未得到正确双向实际轮廓')
    return pos/1000.,neg/1000.,{'model':'native raw re-solved actual geodesic displacement/contour field','quality':quality}
def bind_native(rest_xyz,topology_signature,lm):
    """For exact original native raw topology. Re-solve materially changed faces.
    Return endpoint displacements in world metres plus diagnostics. Zero is exact
    by construction, caller interpolates only one signed field. A rejection gates
    chinRadius only; never changes legacy native geometry.
    """
    if topology_signature!=RAW_SIGNATURE:raise ValueError('下颏圆钝：非原生登记拓扑，不能复制权重')
    ref=_bank();q=np.asarray(rest_xyz,dtype=np.float64);a=ref['q'];tri=ref['tri']
    if q.shape!=a.shape or not np.isfinite(q).all():raise ValueError('下颏圆钝：原生点序/坐标无效')
    origin=a.mean(0);tar=q.mean(0);aff=np.linalg.lstsq(a-origin,q-tar,rcond=None)[0]
    scales=np.linalg.norm(aff,axis=1);res=np.max(np.linalg.norm((a-origin)@aff+tar-q,axis=1))*1000.
    axes=aff/scales[:,None];safe=(np.linalg.det(aff)>0 and scales.min()>=.5 and scales.max()<=2 and np.max(abs(axes@axes.T-np.eye(3)))<.006 and res/scales.min()<.02)
    if safe:
        p=ref['round']@aff;n=ref['sharp']@aff
        anchors=np.unique(np.r_[_near(q*1000,np.asarray(lm['neck'])*1000),_near(q*1000,np.concatenate([a['points'] for a in lm['eyes']])*1000)]).astype(int)
        f=lm.get('p0_features',{})
        for key in ('lip_loops','nose_graphic'):
            if key in f:anchors=np.unique(np.r_[anchors,_near(q*1000,np.asarray(f[key])*1000.)]).astype(int)
        for key in ('mouth_corners','mouth_midline','nose_tip_idx','nose_root_idx'):
            if key in f:anchors=np.unique(np.r_[anchors,np.atleast_1d(f[key])]).astype(int)
        quality={name:_endpoint_quality(q*1000,d*1000,tri,anchors) for name,d in [('round',p),('sharp',n)]}
        return p,n,{'model':'native raw E-equivalent, directed original calibrated endpoints','rest_max_residual_mm':float(res),'quality':quality,'affine_scales':scales.tolist()}
    p,n,meta=_solve(q*1000,lm,tri,ref);meta['rest_max_residual_mm']=float(res)
    return p,n,meta
