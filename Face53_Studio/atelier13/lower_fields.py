"""Additive lower-face controls compiled once from a committed, posed-neutral Face53.
Coordinates and displacements are world millimetres. X is lateral, -Y forward, +Z up.
"""
import numpy as np

CATALOG = {
    'lipWidth': ('唇缝宽度', '以起始口宽为基准，正向最多增加 27.5%，负向最多收窄 22%。口内衬和牙齿按同一比例跟随。'),
    'lipLift': ('唇缝高度', '正向整体抬高嘴部，缩短鼻尖至唇缝的垂直距离。'),
    'lipForward': ('嘴部前移', '正向让嘴部与邻近面颊一起向前，负向内收。'),
    'innerCheek': ('鼻侧前颊', '正向向前托起鼻翼外侧至嘴角上方的前颊。'),
    'outerCheek': ('外颊后收', '正向将两侧颊面向后收，观察斜侧转折。'),
    'nosePoint': ('鼻尖与鼻底', '正向略推鼻尖并收回鼻底，负向柔化侧面转折。'),
    'chinLength': ('下巴长度', '正向延长唇缝以下的下巴，负向缩短。'),
    'chinRound': ('颏前圆钝', '正向略抬颏底中部并向两侧填圆，负向变尖。'),
    'underChin': ('颏下斜度', '正向抬高颏后方的下颌底，加大侧面回升斜度。'),
    'cheekWidth': ('中下颊外展', '正向从口角上方至下颊两侧横向填宽，负向内收。'),
    'jawTurn': ('下颌转折位置', '正向放低下颌侧面并延长颏底，负向抬高转折。'),
    'chinReach': ('颏前伸缩', '正向让下巴和相邻颏下区域一起向前，负向向后收。'),
    'chinFold': ('唇颏沟回收', '正向加深下唇至颏前的过渡，口内下壁随动。'),
    'noseLift': ('鼻体高度', '正向向上提鼻体，负向拉长鼻体。唇缝与双眼保持原位。'),
    'noseBase': ('鼻底支撑', '正向整体托起鼻底至鼻尖的侧面，负向内收。'),
    'cornerDepth': ('嘴角后绕', '正向将嘴角向后带，同时轻推唇缝中心向前。负向趋平。保持正面口宽。口宽接近极值时须减小后绕。'),
}

_OPEN=.275
_NARROW=.22

def width_coefficient(v: float) -> float:
    """Fractional span change relative to the committed mouth, not the neutral Base."""
    if isinstance(v,(str,bytes,bool,np.bool_)) or not np.isscalar(v) or not -1.<=v<=1.:
        raise ValueError('口宽滑块应为 −1 到 1 的有限数值。')
    return float(v)*(_OPEN if v>=0. else _NARROW)

def coefficients(values: dict[str,float]) -> np.ndarray:
    """Normalized control multipliers for the columns from build()."""
    if not isinstance(values,dict) or set(values).difference(CATALOG):
        raise ValueError('包含未登记的下庭参数。')
    for key,v in values.items():
        if isinstance(v,(str,bytes,bool,np.bool_)) or not np.isscalar(v) or not -1.<=v<=1.:
            raise ValueError('下庭滑块应为 −1 到 1 的有限数值。')
    a=np.array([values.get(k,0.) for k in CATALOG],dtype=np.float64)
    j=tuple(CATALOG).index('lipWidth')
    a[j]=width_coefficient(a[j])/_OPEN
    if a[-1]<0.:
        a[-1]*=.35
    return a

def _ramp(a,b,x):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)

def build(points,tri,M,locked):
    """Return Face and Fangs displacement columns, in CATALOG insertion order."""
    p=np.asarray(points['Face'],dtype=np.float64)
    f=np.asarray(points['Fangs'],dtype=np.float64)
    mask=np.asarray(locked,dtype=bool)
    t=np.asarray(tri['Face'])
    if p.shape!=(1351,3) or mask.shape!=(len(p),) or not np.array_equal(t,M['full_tri']):
        raise ValueError('下庭需要已登记的面壳与逐点锁定范围。')
    groups=M['groups']
    oral=np.unique(t[groups<2])
    outer=np.unique(t[groups==10])
    lip=np.intersect1d(oral,outer)
    if len(lip)!=24 or np.any(mask[oral]):
        raise ValueError('口腔与锁定区域重叠或唇缘连接异常。')
    # A material boundary supplies the transformation centre, independent of pose scale.
    center=p[lip].mean(0)
    center[0]=.5*(p[lip,0].max()+p[lip,0].min())
    s=np.ptp(p[outer,0])/160.
    if not np.isfinite(s) or s<=0.:
        raise ValueError('面壳尺寸异常。')
    x,y,z=((p-center)/s).T
    a=abs(x)
    half=np.max(a[lip])
    R=_ramp
    def G(q,mu,sigma):
        return np.exp(-np.square((q-mu)/sigma))
    # Fade approaching the frozen junctions. Oral seeds are prescribed separately.
    guard=np.intersect1d(outer,np.flatnonzero(mask))
    fade=R(57.,26.,y)
    if len(guard):
        delta=p[outer,None,:]-p[guard][None,:,:]
        gap=np.sqrt(np.einsum('ijk,ijk->ij',delta,delta).min(1))/s
        fade[outer]*=R(0.,14.,gap)
    w=np.zeros((len(p),3,len(CATALOG)),dtype=np.float64)
    teeth=np.zeros((len(f),3,len(CATALOG)),dtype=np.float64)
    def fill(name,axis,values):
        j=tuple(CATALOG).index(name)
        w[outer,axis,j]=s*values[outer]*fade[outer]
        return j
    # Continuous X slope at the lip corner. Beyond it, first flatten X then taper
    # across the cheek instead of multiplying a broad cheek by the mouth ratio.
    width=_OPEN
    extended=np.minimum(a,half)+3.*np.tanh(np.maximum(a-half,0.)/3.)
    side=R(half+34.,half+2.,a)
    mouth=side*R(30.,3.,abs(z))*R(35.,10.,y)
    j=fill('lipWidth',0,width*np.sign(x)*extended*mouth)
    w[oral,0,j]=width*(p[oral,0]-center[0])
    teeth[:,0,j]=width*(f[:,0]-center[0])
    # The deep oral wall reaches the chin pad. Keep the outer surface in
    # step there so the chamber does not breach the skin when moving forward.
    lower=side*R(30.,3.,z)*R(-33.,-16.,z)*R(37.,14.,y)
    for name,axis,amount in [('lipLift',2,2.65),('lipForward',1,-2.45)]:
        j=fill(name,axis,amount*(lower if axis==1 else mouth))
        w[oral,axis,j]=teeth[:,axis,j]=amount*s
    # Local fields do not drive the oral assembly unless explicitly prescribed.
    near=R(1.,12.,np.hypot(np.maximum(a-half,0.),z))
    fill('innerCheek',1,-2.3*G(a,23.,15.)*G(z,14.,16.)*near)
    fill('outerCheek',1,2.7*G(a,52.,17.)*G(z,10.,24.)*near)
    noseZ=z[605]
    fill('nosePoint',1,(-1.95*G(z,noseZ,7.8)+.68*G(z,.47*noseZ,7.5))*G(a,0.,11.)*near)
    # Anchor the jaw on the same anatomical vertices used by face_review.
    cz=z[964];cy=y[964]
    chin=R(52.,12.,a)*R(49.,cy+6.,y)
    fill('chinLength',2,-3.8*R(-2.,cz,z)*chin)
    low=G(z,cz,10.5)*G(y,cy,14.)*near
    fill('chinRound',2,1.45*low*G(a,0.,10.))
    fill('chinRound',0,1.25*low*np.tanh(x/5.)*G(a,10.,13.))
    fill('underChin',2,1.95*R(cy+1.,cy+27.,y)*R(60.,42.,y)*R(cz+24.,cz+9.,z)*R(47.,10.,a))
    w[oral,:,3:]=0.
    # The visible jaw is not the back of the skull. Support the angular band
    # up to the actual protected root, tapering towards its inner transition.
    jaw=R(half+2.,40.,a)*G(z,1.,26.)*R(55.,33.,y)
    fill('cheekWidth',0,4.2*np.sign(x)*jaw)
    hinge=R(-3.,cz*.72,z)*R(60.,30.,a)*R(52.,cy+8.,y)
    fill('jawTurn',2,-1.85*hinge)
    hinge_floor=np.min(z[oral])-.4
    tip=R(hinge_floor,cz,z)*R(46.,cy+8.,y)*R(42.,15.,a)
    fill('chinReach',1,-1.93*tip)
    # Retain oral clearance while moving the deep lower chamber. All references
    # to the volume use a common origin at the lip line. The deep fold uses a shared shear about the lip centre.
    z0=z[101]*.5+z[130]*.5
    def fold_delta(dz):
        return -.106*(dz-z0)*R(cz+1.,cz*.52,dz)*R(16.,2.,dz)
    fold=fill('chinFold',1,fold_delta(z)*R(37.,half+1.,a)*R(34.,12.,y))
    for out,xyz,ids in ((w,p,oral),(teeth,f,np.arange(len(f)))):
        dz=(xyz[ids,2]-center[2])/s
        out[ids,1,fold]=-.106*s*(dz-z0)
    # Broad nasal controls let the vertical register and bridge projection
    # change separately from the short local tip accent.
    ridge=G(a,0.,14.)*R(2.,.77*noseZ,z)*R(noseZ+22.,noseZ+2.,z)
    fill('noseLift',2,2.85*ridge)
    fill('noseBase',1,-2.95*G(a,0.,15.7)*R(3.,.70*noseZ,z)*R(noseZ+24.,noseZ+1.,z))
    w[lip,:,tuple(CATALOG).index('noseLift'):]=0.
    # Bend around the lip centre. The first quadratic segment rounds out
    # the sagittal join. The exterior continues into the cheek before fading.
    origin=p[[101,130]].mean(0)
    width0=np.ptp(p[lip,0])*.5
    travel=min(.234*width0,3.0*s)
    def profile(pts):
        dx,dy,dz=(pts-origin).T
        ax=abs(dx)
        ratio=ax/width0
        tangent=ratio-.10*np.maximum(ratio-.86,0.)
        tangent+=.9*(5./width0*np.tanh(np.maximum(ax-width0,0.)/5.)-np.maximum(ratio-1.,0.))
        c=.42+np.minimum(abs(dz)/22.,1.)**2*.15
        curve=np.where(tangent<c,.5*tangent*tangent/c,tangent-.5*c)
        arc=curve/(.986-.5*c)
        return ax,dy,dz,travel*(arc-.52)
    def interior(pts):
        _,dy,_,advance=profile(pts)
        # Transition the lining and teeth to a common translation on the
        # back wall. A symmetric bend through the wall folds the centre seam.
        back=.58*travel
        return (advance-back)*R(13.,2.35,dy)+back
    k=tuple(CATALOG).index('cornerDepth')
    ax,dy,dz,advance=profile(p[outer])
    band=R(54.,width0+5.,ax)*R(44.8,3.,dz)*R(-37.2,-4.,dz)*R(52.,18.,dy)
    w[outer,1,k]=advance*band
    w[oral,1,k]=interior(p[oral])
    teeth[:,1,k]=interior(f)
    mid=oral[abs(p[oral,0]-origin[0])<.01]
    chamber=max(1.,np.max(p[mid,1]-origin[1],initial=0.))
    w[mid,1,k]=travel*((p[mid,1]-origin[1])*1.1/chamber-.52)
    inner=np.unique(t[groups==1])
    slope=travel*((p[inner,1]-origin[1])*1.1/chamber-.52)
    support=np.exp(-((p[inner,0]-origin[0])/(.60*width0))**2)
    w[inner,1,k]+=(slope-w[inner,1,k])*support
    _support_lining(p,t,groups,w[:,1,k])
    w[mask]=0.
    return {'Face':w,'Fangs':teeth}


def _line_contacts(p,t,groups):
    """Signed Y separations at corners of the intersection of two XZ triangle projections.
    With X and Z fixed, separation is linear in the six point displacements.
    """
    internal=t[groups<2]
    A=p[internal]
    hi=A.max(1);lo=A.min(1)
    pairs=((lo[:,None,0]<=hi[None,:,0]) & (lo[:,None,2]<=hi[None,:,2]))
    pairs &= pairs.T.copy()
    a,b=np.where(np.triu(pairs,1))
    valid=~np.any(internal[a,:,None]==internal[b,None,:],axis=(1,2))
    a=a[valid];b=b[valid]
    i=internal[a];j=internal[b]
    u=A[a][:,:,[0,2]];v=A[b][:,:,[0,2]]
    rows=[]
    def cross(l,r):return l[...,0]*r[...,1]-l[...,1]*r[...,0]
    eps=1.e-9
    def inside(u,v,i,j):
        ad=v[:,1]-v[:,0];bd=v[:,2]-v[:,0]
        det=cross(ad,bd)
        for n in range(3):
            pd=u[:,n]-v[:,0]
            beta=cross(pd,bd)/np.where(abs(det)<eps,np.inf,det)
            gamma=cross(ad,pd)/np.where(abs(det)<eps,np.inf,det)
            alpha=1.-beta-gamma
            valid=(abs(det)>eps)&(alpha>=-eps)&(beta>=-eps)&(gamma>=-eps)
            rows.append((np.column_stack((i[valid,n],j[valid])),np.column_stack((np.ones(valid.sum()),-alpha[valid],-beta[valid],-gamma[valid]))))
    inside(u,v,i,j);inside(v,u,j,i)
    for a in range(3):
        x=u[:,a];dx=u[:,(a+1)%3]-x
        for b in range(3):
            y=v[:,b];dy=v[:,(b+1)%3]-y
            det=cross(dx,dy)
            l=cross(y-x,dy)/np.where(abs(det)<eps,np.inf,det)
            h=cross(y-x,dx)/np.where(abs(det)<eps,np.inf,det)
            valid=(abs(det)>eps)&(l>=-eps)&(h>=-eps)&(l<=1.+eps)&(h<=1.+eps)
            ids=np.column_stack((i[:,a],i[:,(a+1)%3],j[:,b],j[:,(b+1)%3]))
            rows.append((ids[valid],np.column_stack((1.-l,l,h-1.,-h))[valid]))
    ids,weights=map(np.vstack,zip(*rows))
    gap=np.abs(np.sum(p[ids,1]*weights,1))
    return ids,weights,gap

def _support_lining(p,t,groups,bend,neg=.35):
    """Reduce changes in depth ordering on the hidden lining, never the visible rim.
    Iterate conservative half-space projections on the two signs of this single
    control. The runtime must still test intersections and strain after storage.
    """
    ids,w,gap=_line_contacts(p,t,groups)
    cover=np.zeros(len(p),bool)
    cover[np.unique(t[groups==1])]=True
    inside=np.setdiff1d(np.unique(t[groups==0]),np.unique(t[groups==10]))
    free=cover[ids]*w+.16*np.isin(ids,inside)*w
    center=p[[101,130]].mean(0)
    mid=(np.abs(p[:,0]-center[0])<.01)
    free[mid[ids]]=0.
    gain=np.sum(free*w,axis=1)
    test=gain>1.e-5
    ids,w,gap,free,gain=ids[test],w[test],gap[test],free[test],gain[test]
    signed=np.sign(np.sum(p[ids,1]*w,1))
    w=w*signed[:,None]
    free=free*signed[:,None]
    for step in range(22):
        delta=np.sum(bend[ids]*w,axis=1)
        err=np.clip(delta,-.74*gap,.74*gap/neg)-delta
        idx=np.flatnonzero(abs(err)>1.e-7)
        if len(idx)==0:break
        for k in idx:
            v=np.dot(bend[ids[k]],w[k])
            e=max(-.74*gap[k],min(.74*gap[k]/neg,v))-v
            if abs(e)>1.e-7:
                bend[ids[k]]+=free[k]*(e/gain[k])
    return bend
