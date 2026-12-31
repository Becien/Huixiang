"""Edit the lower face relative to one already-verified portrait.
The recipe only records the source recipe, its face identity and this small set
of control values. It contains no paths, coordinates or external target meshes.
"""
import hashlib
import numpy as np
from . import lower_guard,lower_fields,schema

VERSION='13.5'
GROUP='lowerFace'
PROTECTED=('Eye_R','Eye_L','Brows','Lashes','DarkCircle','PointedEars')
NAMES=tuple(lower_fields.CATALOG)

def identity():
    h=hashlib.sha256(schema.rim_identity().encode())
    for name in ('lower_core.py','lower_guard.py','lower_fields.py','lower_worker.py'):
        h.update((schema.DIR/name).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()

def check(values):
    return schema.checked(values,NAMES)

def make(anchor,settings):
    from copy import deepcopy
    x=check(settings);old=deepcopy(anchor['recipe'])
    if GROUP in old:raise ValueError('请在原始定型的基础上修改这一层。')
    if not x:return old
    old[GROUP]=dict(version=old['version'],weights=old['weights'],
                      anchor=anchor['report']['all_positions_sha']['Face'],values=x)
    old['weights']=identity();old['version']=VERSION
    return old

def separate(doc):
    if not isinstance(doc,dict)or GROUP not in doc:return doc,None
    original=dict(doc);layer=original.pop(GROUP)
    if (original.get('version')!=VERSION or original.get('weights')!=identity()or type(layer)is not dict
        or set(layer)!={'anchor','version','weights','values'} or layer.get('version')==VERSION):
        raise ValueError('下庭配方或控制版本不符，请使用同版绘相。')
    sha=layer['anchor']
    if type(sha)is not str or len(sha)!=64 or any(c not in '0123456789abcdef'for c in sha):
        raise ValueError('未识别的保护基准。')
    values=check(layer['values'])
    if not values or values!=layer['values']:raise ValueError('请先移除空值，再保存下庭设定。')
    original.update(weights=layer['weights'],version=layer['version'])
    return original,layer

def unpack(stage):
    mesh=stage['mesh']
    return ({k:a for k,a in mesh.items()if not k.startswith('t_')},
            {k[2:]:a for k,a in mesh.items()if k.startswith('t_')})

def lip(M):
    t=M['full_tri'];g=M['groups']
    return np.intersect1d(t[g<2],t[g==10])

def outer_angle(q,M,level,nose):
    # The bare socket edge supplies a consistent height in the editor.
    # This is not the same reference as an illustrated pupil centre.
    skin=q[M['full_tri'][M['groups']==10]]
    left=skin.reshape(-1,3);right=np.roll(skin,-1,axis=1).reshape(-1,3)
    def plane(z):
        mask=(left[:,2]>z)!=(right[:,2]>z)
        a,b=left[mask],right[mask]
        return a+(b-a)*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]
    w=float(np.ptp(plane(level)[:,0]))
    pts=plane(float(nose[2])+1.e-5)
    sections=[]
    for direction in (1.,-1.):
        out=direction*(pts[:,0]-nose[0])
        visible=(out>=.12*w)&(pts[:,1]<nose[1]+.43*w)
        if not np.any(visible):return None
        angle=np.degrees(np.arctan2(out[visible],pts[visible,1]-nose[1]))
        sections.append(float(np.max(angle)))
    return round(sum(sections)/2,4)

def measurements(q,M):
    seam=lip(M)
    mid=q[M['mouth']].mean(0)
    chin=q[964]
    nose=q[605]
    rings=np.asarray(M['used'])[M['eyes']]
    level=q[rings,2].mean()
    def f(x):return round(float(x),5)
    return dict(lip_width_mm=f(np.ptp(q[seam,0])),
        corner_depth_mm=f(q[[5,27],1].mean()-q[[101,130],1].mean()),
        nose_cheek_angle_deg=outer_angle(q,M,level,nose),
        nose_to_mouth_mm=f(nose[2]-mid[2]),lip_to_chin_mm=f(mid[2]-chin[2]),
        lip_setback_mm=f(mid[1]-nose[1]),chin_to_neck_rise_mm=f(q[953,2]-chin[2]),
        orbital_level_mm=f(level),chin_height_mm=f(chin[2]),nose_height_mm=f(nose[2]),
        support_x=f(mid[0]),support_y=f(mid[1]),support_z=f(mid[2]))

def _support(p,tri,ink):
    # Closest-point barycentrics in float64, with explicit edge projections.
    # The nose mark follows the same facial triangle through each adjustment.
    t=p[tri];a,b,c=t.transpose(1,0,2)
    edge=b-a;leg=c-a
    dot=lambda l,r:np.einsum('ij,ij->i',l,r)
    h=dot(edge,edge);g=dot(leg,leg);k=dot(edge,leg)
    den=np.maximum(h*g-k*k,1.e-12)
    corners=np.eye(3)
    found=[]
    for point in p[ink]:
        u=dot(edge,point-a);v=dot(leg,point-a)
        x=(u*g-v*k)/den;y=(v*h-u*k)/den
        w=np.column_stack((1-x-y,x,y))
        options=[w]
        for j in range(3):
            offset=t[:,(j+1)%3]-t[:,j]
            r=np.clip(dot(offset,point-t[:,j])/np.maximum(dot(offset,offset),1e-12),0,1)[:,None]
            options.append((1-r)*corners[j]+r*corners[(j+1)%3])
        W=np.stack(options)
        q=np.einsum('ijk,jkl->ijl',W,t)
        d=np.sum((q-point)**2,axis=2)
        d[0,np.any(w<0.,axis=1)]=np.inf
        i,j=np.unravel_index(d.argmin(),d.shape)
        found.append((tri[j],W[i,j]))
    return found

class Field:
    def __init__(self,points,t,M):
        self.M=M;self.p=points;self.lock=lower_guard.mask(points,t,M)
        self.q=q=points['Face'];self.ink=np.unique(t['Face'][M['groups']==2])
        self.oral=np.unique(t['Face'][M['groups']<2])
        self.cell=_support(q,t['Face'][M['groups']==10],self.ink)
        self.B=lower_fields.build(points,t,M,self.lock)
        for name in ('Face','Fangs'):
            w=self.B[name]
            if w.shape!=(*points[name].shape,len(NAMES))or not np.isfinite(w).all():
                raise ValueError('下庭权重无效。')
        if np.any(self.B['Face'][self.lock]):raise ValueError('保护带上存在非零权重。')
        self.width=float(np.ptp(q[lip(M),0]))
    def project(self,new):
        for j,(ids,bary)in zip(self.ink,self.cell):
            new[j]=self.q[j]+bary@(new[ids]-self.q[ids])
    def predict(self,values):
        coeff=lower_fields.coefficients(check(values))
        q=self.q+np.einsum('ijk,k->ij',self.B['Face'],coeff)
        f=self.p['Fangs']+np.einsum('ijk,k->ij',self.B['Fangs'],coeff)
        self.project(q)
        return q,f
    def widen(self,target):
        if type(target)not in (int,float)or not 0.<target<130.:
            raise ValueError('唇宽需要有效的毫米值。')
        lo,hi=self.width_range()
        if target<lo-1.e-5 or target>hi+1.e-5:
            raise ValueError('本张脸的预演范围为 %.3f 至 %.3f 毫米。'%(lo,hi))
        goal=target/self.width-1
        k=1. if goal>=0 else -1.
        return float(np.clip(round(goal/abs(lower_fields.width_coefficient(k)),8),-1,1))
    def corner_limit(self,values):
        # Necessary upper bound from fixed oral edges. It is NOT a promise
        # that the 3-D stretch, contact and storage checks will pass.
        value=dict(values);value.pop('cornerDepth',None)
        raw=self.q+np.einsum('ijk,k->ij',self.B['Face'],lower_fields.coefficients(value))
        slope=self.B['Face'][:,1,NAMES.index('cornerDepth')]
        M=self.M
        fixed=self.lock.copy();fixed[self.oral]=True
        pairs=M['used'][M['edges']]
        u,v=pairs[np.all(fixed[pairs],axis=1)].T
        d=raw[u]-raw[v];b=slope[u]-slope[v]
        budget=1.30**2*np.sum((self.q[u]-self.q[v])**2,axis=1)-d[:,0]**2-d[:,2]**2
        if np.any(budget<0):return 0.
        ok=np.abs(b)>1.e-10
        if not np.any(ok):return 1.
        ceiling=(np.sqrt(budget[ok])-d[ok,1]*np.sign(b[ok]))/np.abs(b[ok])
        upper=min(1.,max(0.,float(ceiling.min())))
        return float(np.floor(upper*1000.)/1000.)
    def width_range(self):
        return [self.width*(1.+lower_fields.width_coefficient(k)) for k in (-1.,1.)]
def fit_field(rec):
    anchor=rec['anchor']
    if 'detail_basis'not in rec:rec['detail_basis']=Field(*unpack(anchor),schema.params())
    return rec['detail_basis']

def catalog():
    return dict(version=VERSION,controls=[dict(id=k,name=n,description=d)for k,(n,d)in lower_fields.CATALOG.items()],
        range=[-1,1],unit='毫米',locks=['52 个眼眶开边点','眉、眼面和睫片','耳根与耳廓','20 个颈口点','身体'])

def verified_support(table,expected):
    points=np.ascontiguousarray(table,dtype='d')
    if points.shape!=(1351,3)or hashlib.sha256(points.tobytes()).hexdigest()!=expected:
        raise ValueError('试戴时的眼部基准不一致。')
    return points

def locked_guide(scene):
    import json
    return verified_support(json.loads(scene['hx_guide_anchor']),scene['hx_guide_sha'])

