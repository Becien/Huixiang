"""Indexed, absolute rest-surface sculpt in mm. Pure NumPy, including all local geometry gates."""
import numpy as np
from numpy.linalg import norm
from pathlib import Path
from functools import lru_cache
import hashlib, math
SCHEMA='human53-plus/contour12-1'
PATH=Path(__file__).with_name('response.npz')
MAX_POINTS=12
MAX_MM=2.
ZONES={'chin':'颏部','jaw':'下颌','cheek':'面颊','zygomatic':'颧侧','temple':'额角','forehead':'前额'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
@lru_cache(maxsize=1)
def fields():
    with np.load(PATH,allow_pickle=False) as f:return {k:f[k] for k in f.files}
def catalog():
    d=fields()
    return [dict(id=int(d['used'][j]),mirror=int(d['used'][d['mirror'][j]]),
                 zone=str(zone),region=ZONES[str(zone)]) for j,zone in zip(d['points'],d['zones'])]
def default():
    return dict(calibrate=False,radius=23,handles=[],bow=0.,span=0.)
def with_eyes(cfg):
    return bool(cfg.get('bow',0.) or cfg.get('span',0.))
def grid_id(cfg):
    return (4+round(cfg['bow']*10))*9+(4+round(cfg['span']*5))
def checked(data):
    if type(data)!=dict or not {'calibrate','radius','handles'}<=set(data)<=set(default()):
        raise ValueError('精修只接收 calibrate、radius、handles 与可选的 bow、span。')
    if type(data['calibrate']) is not bool or type(data['radius']) is not int or data['radius'] not in (12,23,36):
        raise ValueError('校准开关或影响范围无效。')
    if type(data['handles']) is not list or len(data['handles'])>MAX_POINTS:
        raise ValueError(f'一次最多固定 {MAX_POINTS} 对点。')
    allowed={item['id'] for item in catalog()};seen=set()
    answer=dict(calibrate=data['calibrate'],radius=data['radius'],handles=[])
    for name,factor in [('bow',10),('span',5)]:
        x=data.get(name,0.)
        if (type(x) not in (int,float) or not math.isfinite(x) or abs(x)>4/factor or abs(x*factor-round(x*factor))>1.e-8):
            raise ValueError('内角横弓为 ±0.4 mm，每格 0.1。竖向开度为 ±0.8 mm，每格 0.2。')
        answer[name]=int(round(x*factor))/factor
    for h in data['handles']:
        if type(h)!=dict or set(h)!={'id','x','y','z'} or type(h['id']) is not int or h['id'] not in allowed or h['id'] in seen:
            raise ValueError('点编号不存在、重复或格式不正确。')
        seen.add(h['id'])
        shift=[h[k] for k in 'xyz']
        if not all(type(v) in (int,float) and math.isfinite(v) and abs(v)<=MAX_MM for v in shift):
            raise ValueError('各方向必须为 −2 至 2 毫米的数值。')
        answer['handles'].append(dict(id=h['id'],**{k:float(h[k]) for k in 'xyz'}))
    answer['handles'].sort(key=lambda h:h['id'])
    return answer
def solve(base,settings,scale,*,extra_locks=()):
    """Resolve all pins together. X widens, Y moves forward, Z upwards. All offsets absolute."""
    cfg=checked(settings);d=fields()
    if base.shape!=(1351,3) or not np.isfinite(base).all() or not .3<float(scale)<2.2:
        raise ValueError('需要原始索引的 Face 和真实头部缩放。')
    u=d['used'];offset=np.zeros((len(u),3))
    if cfg['calibrate']:offset+=d['calibration']*(float(scale)/float(d['ref_scale']))
    native=offset.copy()
    if cfg['handles']:
        src=[int(x['id']) for x in catalog()]
        active=np.array([src.index(h['id']) for h in cfg['handles']],int)
        anchors=d['points'][active]
        influence=d['fields'][list(d['radii']).index(cfg['radius']),active].astype('d')
        for axis,key in enumerate('xyz'):
            goals=np.array([h[key] for h in cfg['handles']])*(-1 if axis==1 else 1)
            B=influence[:,min(axis,1)].T
            at=B[anchors]
            if np.linalg.cond(at)>5e4:
                raise ValueError('所选控制点过近，无法独立保持位置。请先移除一对点。')
            delta=B@np.linalg.solve(at,goals)
            if np.max(abs(delta[anchors]-goals))>1e-6:raise ValueError('控制点没有到达指定位置。')
            offset[:,axis]+=delta
    if len(extra_locks):
        blocked=np.isin(u,extra_locks)
        if cfg['handles'] and np.any(blocked[anchors]):
            raise ValueError('所选定位点属于当前耳根接缝。请移除该点。')
        offset[blocked]=0.
        native[blocked]=0.
    if np.any(offset[d['hard']]) or not np.isfinite(offset).all():
        raise ValueError('保护区坐标异常。')
    new=base.copy();new[u]+=offset
    return new,native
def _cross(a):
    b=np.roll(a,-1,axis=0)
    def rot(u,v):return u[...,0]*v[...,1]-u[...,1]*v[...,0]
    i,j=np.triu_indices(len(a),k=2)
    keep=(j-i)!=len(a)-1;i=i[keep];j=j[keep]
    r=b[i]-a[i];s=b[j]-a[j]
    return bool(np.any((rot(r,a[j]-a[i])*rot(r,b[j]-a[i])<-1e-10)&(rot(s,a[i]-a[j])*rot(s,b[i]-a[j])<-1.e-10)))
@lru_cache(maxsize=1)
def _dual():
    t=fields()['tri'];a=np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]])
    e,idx,c=np.unique(np.sort(a,1),axis=0,return_inverse=True,return_counts=True)
    order=np.argsort(idx.ravel(),kind='stable');i=(np.cumsum(c)-c)[c==2]
    return (*e[c==2].T,order[i]%len(t),order[i+1]%len(t))
def health(base,new,*,verified_orbit=None):
    """Check the true indexed triangles. Measured against the same current normal commit."""
    d=fields()
    if base.shape!=(1351,3) or new.shape!=base.shape or not np.isfinite(base).all() or not np.isfinite(new).all():
        raise ValueError('几何输入不完整。')
    base=np.asarray(base,dtype='d');new=np.asarray(new,dtype='d')
    u=d['used'];pre=base[u];post=new[u];t=d['tri'];i,j=d['edges'].T
    ei,ej,l,r=_dual()
    def terms(p):
        e=p[t[:,1]]-p[t[:,0]];f=p[t[:,2]]-p[t[:,0]]
        cr=np.cross(e,f);size=norm(cr,axis=1)
        if min(size)<=1.e-10:raise ValueError('存在退化面。')
        n=cr/size[:,None];edge=p[ej]-p[ei];edge/=norm(edge,axis=1)[:,None]
        a=n[l];b=n[r]
        hinge=np.arctan2((edge*np.cross(a,b)).sum(1),(a*b).sum(1))
        return e,f,size,n,hinge
    x,y,area,n,h=terms(pre);a,b,v,m,h2=terms(post)
    length=norm(x,axis=1);dot=(x*y).sum(1)/length
    xx=a/length[:,None];yy=(b-xx*dot[:,None])/(area/length)[:,None]
    q=(xx*xx).sum(1);s=(yy*yy).sum(1);c=(xx*yy).sum(1)
    discr=np.sqrt((q-s)**2+4*c*c)
    lo=float(np.sqrt(np.maximum(0,(q+s-discr)*.5)).min())
    hi=float(np.sqrt(np.maximum(0,(q+s+discr)*.5)).max())
    ratio=v/area
    e=norm(post[i]-post[j],axis=1)/norm(pre[i]-pre[j],axis=1)
    bend=abs(np.degrees((h2-h+np.pi)%(2*np.pi)-np.pi))
    delta=post-pre;mag=norm(delta,axis=1)
    moved=mag[t].max(1)>1e-6
    mask=moved[l]|moved[r]
    p95=float(np.percentile(bend[mask],95)) if np.any(mask) else 0.
    pair=d['pair'];mj=d['mirror']
    symmetry=norm(delta[pair]-delta[mj[pair]]*[-1,1,1],axis=1)
    locks=np.ones(len(base),bool);locks[u]=d['hard']
    # Manual edits must preserve the entire protected region of their exact
    # input, including the new analytically prescribed ring in the joint mode.
    lock_ref=base if verified_orbit is None else verified_orbit
    limit=float(norm((new-lock_ref)[locks],axis=1).max())
    r0=d['loops']
    def aperture(p,r):
        q=p[r][:,[0,2]];b=np.roll(q,-1,axis=0)
        return .5*abs(np.sum(q[:,0]*b[:,1]-b[:,0]*q[:,1]))
    va=[aperture(post,r)/aperture(pre,r) for r in r0]
    cross=any(_cross(post[r][:,[0,2]]) for r in r0)
    metrics=dict(peak_mm=float(mag.max()),touched=int(sum(mag>1e-4)),lock_mm=limit,
      eye_mm=float(norm((post-lock_ref[u])[d['eyes']],axis=1).max()),neck_mm=float(mag[d['collar']].max()),mirror_mm=float(symmetry.max()),
      area=[float(ratio.min()),float(ratio.max())],edge=[float(e.min()),float(e.max())],singular=[lo,hi],
      cos=float((n*m).sum(1).min()),hinge95=p95,hingeMax=float(bend.max()),eyeAperture=[float(min(va)),float(max(va))],crossing=bool(cross))
    tests={'保护点':limit<=1e-5,'眼缘':metrics['eye_mm']<=1e-5 and min(va)>=.88 and max(va)<=1.12 and not cross,
      '颈环':metrics['neck_mm']<=1.e-5,'镜像位移':max(symmetry)<=.06,'法线':metrics['cos']>0,
      '三角形面积':min(ratio)>=.60 and max(ratio)<=1.55,'边长':min(e)>=.75 and max(e)<=1.30,
      '面内伸缩':lo>=.70 and hi<=1.35,'折角P95':p95<=5.,'最大折角':max(bend)<=14.}
    metrics['failed']=[k for k,v in tests.items() if not v]
    metrics['pass']=not metrics['failed']
    return metrics
def validate_layers(base,goal,orbit=None):
    if orbit is None:return health(base,goal)
    check=health(base,goal,verified_orbit=orbit)
    manual=health(orbit,goal)
    check['manual']=manual
    check['failed'].extend(['精修层 · '+key for key in manual['failed']])
    check['pass']=check['pass'] and manual['pass']
    return check
def surface_value(q):
    """Physical measurement with the same definitions as CD19. Not an identity score."""
    d=fields();p=q[d['used']];tri=p[d['tri']];mouth=q[d['mouth']].mean(0)
    top=[];low=[]
    for loop in d['loops']:
        h=p[loop];i,j=sorted((int(np.argmin(abs(h[:,0]))),int(np.argmax(abs(h[:,0])))))
        a,b=h[i:j+1],np.r_[h[j:],h[:i+1]]
        low.append(a if a[:,2].mean()<b[:,2].mean() else b);top.append(h[:,2].max())
    gap=np.concatenate(low)[:,2].mean()-mouth[2];z=mouth[2]+.90*gap;back=mouth[1]+.90*gap
    pt=[]
    for row in tri[(tri[:,:,2].min(1)<=z)&(tri[:,:,2].max(1)>=z)]:
        on=[]
        for i,j in ((0,1),(1,2),(2,0)):
            a=row[i];b=row[j]
            if (a[2]-z)*(b[2]-z)>0:continue
            if abs(a[2]-b[2])<1.e-12:on.extend([a,b])
            else:on.append(a+(z-a[2])/(b[2]-a[2])*(b-a))
        for a,b in zip(on,on[1:]):
            if a[1]<=back:pt.append(a[0])
            if b[1]<=back:pt.append(b[0])
            if (a[1]-back)*(b[1]-back)<0:pt.append((a+(back-a[1])/(b[1]-a[1])*(b-a))[0])
    if not pt:raise ValueError('缺少有效脸宽截面。')
    W=max(pt)-min(pt);up=float(np.mean(top))
    A=tri[:,0];B=tri[:,1]-A;C=tri[:,2]-A;det=B[:,0]*C[:,2]-B[:,2]*C[:,0]
    inv=np.divide(1.,det,out=np.zeros_like(det),where=abs(det)>1e-12)
    x=mouth[0]+W*np.r_[0,-np.linspace(.34,.46,13),np.linspace(.34,.46,13)]
    rx=x[:,None]-A[:,0]
    samples=[];ctr=[]
    for h in (.06,.13,.20):
        rz=up+h*W-A[:,2]
        a=(rx*C[:,2]-rz*C[:,0])*inv;b=(B[:,0]*rz-B[:,2]*rx)*inv
        ys=np.where((a>=-1e-9)&(b>=-1e-9)&(a+b<=1+1e-9)&(inv!=0),A[:,1]+a*B[:,1]+b*C[:,1],np.inf).min(1)
        if not np.isfinite(ys).all():raise ValueError('侧额截面覆盖不足。')
        ctr.append(float(ys[0]));samples.extend((ys[1:]-ys[0]).tolist())
    raw=np.array(samples).reshape(6,13);lines=(raw[:,:-1]+raw[:,1:]).mean(1)*.5
    return dict(width_mm=float(W),levels_mm=lines.tolist(),center_y_mm=ctr,distance_mm=float(lines.mean()),at_E_width=float(lines.mean()*137.28077483229634/W),samples=samples)
